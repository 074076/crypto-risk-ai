"""Bounded collectors for admitted original publishers. No external text is rendered."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from urllib.parse import urlsplit

import httpx

from cryptorisk.behaviour import sentiment
from cryptorisk.predictive import release_events
from cryptorisk.predictive.spot_archive import spot_address, spot_bars
from cryptorisk.providers import retry_wait
from cryptorisk.quota import ProviderQuota

from .store import ASSETS, Observation, Store

HOSTS = {
    "sentiment": "api.alternative.me",
    **{f"spot-{asset}": "data.binance.vision" for asset in ASSETS},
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
            if source == "solana-publications":
                return await self._releases(client, generation)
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

    async def _spot(self, client, source, generation):
        asset = source.removeprefix("spot-")
        now = self.clock()
        anchor = now.date() - timedelta(days=2)
        earliest = anchor - timedelta(days=91)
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
                if any(start + timedelta(days=n) not in known for n in range((edge - start).days)):
                    jobs.append((month, False))
                    break
                edge, month = month, (month - timedelta(days=1)).replace(day=1)
        first = anchor.replace(day=1)
        gaps = (
            first + timedelta(days=n)
            for n in range(max(0, (anchor - first).days - 1))
            if first + timedelta(days=n) not in known
        )
        gap = next(gaps, None)
        if gap is not None:
            jobs.append((gap, True))
        observations = []
        for day, daily in jobs:
            period = day.isoformat() if daily else day.strftime("%Y-%m")
            url, _ = spot_address(asset, period, daily=daily)
            try:
                body, checksum, received = await self._archived(client, source, generation, url)
            except SourceFailure as exc:
                if exc.status == "Publisher HTTP 404":
                    continue
                raise
            bars, missing = spot_bars(body, asset, period, received, checksum, daily=daily)
            if missing:
                raise ValueError("Spot archive is missing a declared daily candle")
            digest = sha256(body).hexdigest()
            for bar in bars:
                if bar.start.date() < earliest:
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
