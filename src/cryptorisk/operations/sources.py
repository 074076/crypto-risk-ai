"""Bounded collectors for admitted original publishers. No external text is rendered."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from urllib.parse import urlencode, urlsplit

import httpx

from cryptorisk.behaviour import sentiment
from cryptorisk.predictive import release_events
from cryptorisk.predictive.spot_archive import spot_address, spot_bars
from cryptorisk.providers import ProviderError, retry_wait
from cryptorisk.quota import ProviderQuota
from cryptorisk.technical.binance_vision import ENDPOINT, normalize_page

from .publications import BLS_FEED, BOARD_FEED, RSS_LIMIT, metadata
from .store import ASSETS, Observation, Store

HOSTS = {
    "sentiment": "api.alternative.me",
    **{f"spot-{asset}": "data.binance.vision" for asset in ASSETS},
    **{f"live-spot-{asset}": "data-api.binance.vision" for asset in ASSETS},
    "fed-monetary": "www.federalreserve.gov",
    "bls-bulletin": "www.bls.gov",
    "solana-publications": "api.github.com",
}


class SourceFailure(Exception):
    def __init__(self, status, cooldown=0):
        self.status, self.cooldown = status, cooldown
        super().__init__(status)


class Collectors:
    def __init__(self, directory, *, transport=None, clock=lambda: datetime.now(UTC)):
        self.clock = clock
        self.transport = transport
        self.quota = ProviderQuota(directory)
        self.store = Store(directory)
        self._spot_pace = asyncio.Lock()

    async def _read(self, client, source, generation, url, limit):
        if generation is None or self.store.authorization(source) != generation:
            raise SourceFailure("Acquisition authorization was withdrawn")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != HOSTS[source] or parsed.fragment:
            raise ValueError("Unregistered collector host")
        try:
            async with asyncio.timeout(12), client.stream("GET", url) as response:
                if response.status_code != 200:
                    cooldown = 0
                    if response.status_code in {403, 429, 503}:
                        now = self.clock()
                        cooldown = retry_wait(response.headers.get("Retry-After"), now, 1)
                        reset = response.headers.get("X-RateLimit-Reset", "")
                        if reset.isascii() and reset.isdecimal() and len(reset) <= 12:
                            cooldown = max(cooldown, int(reset) - now.timestamp())
                    raise SourceFailure(f"Publisher HTTP {response.status_code}", cooldown)
                body = bytearray()
                async for block in response.aiter_bytes(chunk_size=8192):
                    if len(body) + len(block) > limit:
                        raise SourceFailure("Response exceeded byte budget")
                    body.extend(block)
                return bytes(body), self.clock()
        except httpx.ProxyError as exc:
            raise SourceFailure(
                "Proxy rejected connection before publisher response", 3600
            ) from exc
        except (TimeoutError, httpx.HTTPError) as exc:
            raise SourceFailure("HTTPS connection or response interrupted") from exc

    async def __call__(self, source):
        generation = self.store.authorization(source)
        async with httpx.AsyncClient(
            transport=self.transport,
            follow_redirects=False,
            timeout=8,
            headers={"User-Agent": "CryptoRisk-AI/local-research"},
        ) as client:
            if source == "sentiment":
                return await self._sentiment(client, generation)
            if source in {"fed-monetary", "bls-bulletin"}:
                url = BOARD_FEED if source == "fed-monetary" else BLS_FEED
                raw, received = await self._read(client, source, generation, url, RSS_LIMIT)
                return metadata(raw, received, source)
            if source == "solana-publications":
                return await self._releases(client, generation)
            if source in HOSTS and source.startswith("live-spot-"):
                return await self._minute(client, source, generation)
            if source in HOSTS and source.startswith("spot-"):
                return await self._spot(client, source, generation)
            raise ValueError("Unregistered continuous collector")

    async def _sentiment(self, client, generation):
        url = sentiment.ENDPOINT + "?limit=14&format=json"
        now = self.clock()
        until = self.quota.reserve("alternative-me", now, timedelta(seconds=3))
        if until:
            raise SourceFailure("Shared publisher cooldown", (until - now).total_seconds())
        raw, received = await self._read(client, "sentiment", generation, url, 32768)
        history = sentiment.decode_response(raw, received)
        if history.conflicts:
            raise ValueError("Conflicting publisher sentiment revisions")
        return tuple(
            Observation(
                str(row.day),
                "BTC-oriented market sentiment",
                "Fear and Greed",
                row.provider_at,
                row.published_at,
                row.precision,
                received,
                row.revision,
                history.digest,
                url,
                Decimal(row.value),
                row.classification,
            )
            for row in history.readings
        )

    async def _releases(self, client, generation):
        url = release_events.endpoint("agave")
        raw, received = await self._read(
            client, "solana-publications", generation, url, release_events.MAX_BYTES
        )
        return tuple(
            Observation(
                event.identity,
                "SOL",
                "Client software publication",
                event.public,
                event.public,
                event.precision,
                received,
                sha256(
                    f"{event.identity}|{event.public.isoformat()}|{event.source}".encode()
                ).hexdigest(),
                event.fingerprint,
                event.source,
                None,
                event.description,
            )
            for event in release_events.admit_releases(raw, "agave", received, permitted=True)
        )

    async def _archived(self, client, source, generation, url):
        payloads = []
        for address, limit in ((url, 131072), (url + ".CHECKSUM", 4096)):
            async with self._spot_pace:
                now = self.clock()
                until = self.quota.reserve_endpoint(
                    "binance-vision",
                    "completed-spot",
                    now,
                    timedelta(seconds=2),
                )
                if until:
                    delay = (until - now).total_seconds()
                    if delay > 3:
                        raise SourceFailure("Shared archive cooldown", delay)
                    await asyncio.sleep(max(delay, 0.01))
                    now = self.clock()
                    until = self.quota.reserve_endpoint(
                        "binance-vision",
                        "completed-spot",
                        now,
                        timedelta(seconds=2),
                    )
                    if until:
                        raise SourceFailure("Shared archive request pacing")
                try:
                    data, received = await self._read(client, source, generation, address, limit)
                except SourceFailure as exc:
                    if exc.cooldown:
                        self.quota.extend(
                            "binance-vision", self.clock() + timedelta(seconds=exc.cooldown)
                        )
                    raise
                payloads.append(data)
        return (*payloads, received)

    async def _minute(self, client, source, generation):
        """Collect shaped, completed one-minute Spot bars under the local scope."""
        now = self.clock()
        asset = source.removeprefix("live-spot-")
        end = int(now.timestamp() // 60) * 60000
        start = end - 96 * 60000
        until = self.quota.reserve_endpoint(
            "binance-live-rest", asset, now, timedelta(seconds=45), shared_spacing=timedelta(0)
        )
        if until:
            raise SourceFailure("Shared Spot REST cooldown", (until - now).total_seconds())
        query = urlencode(
            {
                "symbol": f"{asset}USDT",
                "interval": "1m",
                "startTime": start,
                "endTime": end - 1,
                "limit": 96,
            }
        )
        url = f"{ENDPOINT}?{query}"
        try:
            raw, received = await self._read(client, source, generation, url, 131072)
        except SourceFailure as exc:
            if exc.cooldown:
                self.quota.extend(
                    "binance-live-rest", self.clock() + timedelta(seconds=exc.cooldown)
                )
            raise
        digest = sha256(raw).hexdigest()
        try:
            bars, invalid = normalize_page(json.loads(raw), start, end, 60000, digest, received)
        except ProviderError as exc:
            raise ValueError("Invalid Spot REST bar schema") from exc
        if invalid or not bars or received - bars[-1].end > timedelta(minutes=3):
            raise SourceFailure("Spot REST data failed validity or freshness checks")
        rows = []
        for bar in bars:
            candle = bar.candle
            for field, kind, value in (
                ("open", "Intraday spot open", candle.open),
                ("high", "Intraday spot high", candle.high),
                ("low", "Intraday spot low", candle.low),
                ("close", "Completed intraday spot close", candle.close),
                ("volume", "Intraday base volume", candle.volume),
            ):
                identity = f"{asset}/USDT:1m:{bar.end.isoformat()}:{field}"
                revision = sha256(f"{identity}|{value}".encode()).hexdigest()
                rows.append(
                    Observation(
                        identity,
                        f"Binance Spot {asset}/USDT · 1m",
                        kind,
                        bar.end,
                        None,
                        "closed minute; publication instant unknown",
                        received,
                        revision,
                        digest,
                        url,
                        value,
                        "Binance Spot public REST · local research",
                    )
                )
        return rows

    async def _spot(self, client, source, generation):
        asset = source.removeprefix("spot-")
        now = self.clock()
        anchor = now.date() - timedelta(days=2)
        earliest = anchor - timedelta(days=91)
        unavailable = self.store.unavailable_partitions(source, generation, now)
        known = {
            datetime.fromtimestamp(row["measured"], UTC).date() - timedelta(days=1)
            for row in self.store.daily_closes(source, now)
        }
        # Always revisit the two recent eligible partitions to catch publisher corrections.
        jobs = [(anchor - timedelta(days=n), True) for n in (0, 1)]
        edge = anchor.replace(day=1)
        month = (edge - timedelta(days=1)).replace(day=1)
        if month >= earliest.replace(day=1):
            while month >= earliest.replace(day=1):
                start = max(earliest, month)
                if spot_address(asset, month.strftime("%Y-%m"))[0] not in unavailable and any(
                    start + timedelta(days=n) not in known for n in range((edge - start).days)
                ):
                    jobs.append((month, False))
                    break
                edge, month = month, (month - timedelta(days=1)).replace(day=1)
        first = anchor.replace(day=1)
        gaps = (
            first + timedelta(days=n)
            for n in range(max(0, (anchor - first).days - 1))
            if first + timedelta(days=n) not in known
            and spot_address(asset, (first + timedelta(days=n)).isoformat(), daily=True)[0]
            not in unavailable
        )
        gap = next(gaps, None)
        if gap is not None:
            jobs.append((gap, True))
        older = (
            mark.date() - timedelta(days=1)
            for mark in self.store.older_pending_marks(source, generation, now)
        )
        old_gap = next(
            (
                day
                for day in older
                if spot_address(asset, day.isoformat(), daily=True)[0] not in unavailable
            ),
            None,
        )
        if old_gap is not None:
            jobs.append((old_gap, True))
        observations = []
        for day, daily in jobs:
            period = day.isoformat() if daily else day.strftime("%Y-%m")
            url, _ = spot_address(asset, period, daily=daily)
            if url in unavailable:
                continue
            try:
                body, checksum, received = await self._archived(client, source, generation, url)
            except SourceFailure as exc:
                if exc.status == "Publisher HTTP 404":
                    self.store.record_missing_partition(source, generation, url, now)
                    continue
                raise
            bars, missing = spot_bars(body, asset, period, received, checksum, daily=daily)
            if missing:
                raise ValueError("Spot archive is missing a declared daily candle")
            digest = sha256(body).hexdigest()
            for bar in bars:
                if bar.start.date() < earliest and bar.start.date() != old_gap:
                    continue
                candle = bar.candle
                date_token = bar.start.date().isoformat()
                revision = sha256(
                    f"{asset}|{date_token}|{candle.open}|{candle.high}|{candle.low}|{candle.close}|{candle.volume}".encode()
                ).hexdigest()
                observations.append(
                    Observation(
                        f"{asset}/USDT:{date_token}",
                        f"Binance Spot {asset}/USDT",
                        "Completed spot close",
                        bar.end,
                        None,
                        "archive publication time unknown",
                        received,
                        revision,
                        digest,
                        url,
                        candle.close,
                        "Daily archive · USDT",
                    )
                )
        return tuple(sorted(observations, key=lambda item: item.measured))
