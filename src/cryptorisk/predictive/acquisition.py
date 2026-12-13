"""Local, explicitly authorized acquisition via a fixed official dataset registry."""

import argparse
import csv
import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from urllib.parse import urlencode, urlsplit
from zipfile import BadZipFile

import httpx

from cryptorisk.behaviour import sentiment
from cryptorisk.crisis.catalogue import API as TERRA_API
from cryptorisk.crisis.catalogue import RELEASES as TERRA_RELEASES
from cryptorisk.intelligence.venue import SpotPartition
from cryptorisk.macro import events as legislative
from cryptorisk.macro import sources as macro
from cryptorisk.macro.registry import SERIES as MACRO_SERIES
from cryptorisk.onchain import sources as coin
from cryptorisk.participation import book_depth
from cryptorisk.participation import sources as binance
from cryptorisk.predictive import release_events, terra_events
from cryptorisk.predictive.alfred import SERIES as VINTAGE_SERIES
from cryptorisk.predictive.alfred import AlfredError, download_vintages
from cryptorisk.predictive.source_permissions import POLICIES, Use, allows
from cryptorisk.predictive.spot_archive import ZIP_LIMIT, spot_address, spot_bars, validate_spot
from cryptorisk.providers import ProviderError, retry_wait
from cryptorisk.quota import ProviderQuota
from cryptorisk.technical.binance_vision import ENDPOINT as SPOT_API
from cryptorisk.technical.binance_vision import normalize_page

TERMS = {
    provider: policy.terms for provider, policy in POLICIES.items() if Use.ACQUIRE in policy.uses
}
HOSTS = {
    "terra-releases": "api.github.com",
    "solana-releases": "api.github.com",
    "coin-metrics": "raw.githubusercontent.com",
    "binance-vision": "data.binance.vision",
    "fred": "fred.stlouisfed.org",
    "gpo": "raw.githubusercontent.com",
    "alternative-me": "api.alternative.me",
}
PUBLIC_SNAPSHOT_FEEDS = {
    "terra-releases": "protocol interventions",
    "solana-releases": "releases",
    "coin-metrics": "community",
    "fred": "latest levels",
    "alternative-me": "sentiment",
    "gpo": "legislative",
}
FEEDS = (
    "spot daily",
    "spot hourly",
    "spot daily REST",
    "funding",
    "futures daily",
    "positioning",
    book_depth.FEED,
)
FILE_LIMIT = 120
SOL_SPOT_FIRST = date(2020, 8, 12)
SPOT_BACKFILL_START = {"BTC": date(2021, 1, 1), "ETH": date(2021, 1, 1), "SOL": SOL_SPOT_FIRST}
NETWORK_DENIAL = "Network proxy denied connection before a publisher response"


@dataclass(frozen=True)
class Request:
    provider: str
    asset: str
    feed: str
    period: str
    url: str
    filename: str
    limit: int


def rest_month(period):
    left = datetime.fromisoformat(period + "-01").replace(tzinfo=UTC)
    if left.strftime("%Y-%m") != period:
        raise ValueError("Invalid REST archive month")
    return left, (left + timedelta(days=32)).replace(day=1)


def _rest_window(period):
    if "/" not in period:
        return rest_month(period)
    first, stop = period.split("/", 1)
    left, right = (
        datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=UTC)
        for value in (first, stop)
    )
    if period != f"{left.date()}/{right.date()}" or not 0 < (right - left).days <= 366:
        raise ValueError("Invalid bounded REST history window")
    return left, right


def _rest_parameters(asset, period):
    left, right = _rest_window(period)
    return {
        "symbol": f"{asset}USDT",
        "interval": "1d",
        "startTime": int(left.timestamp()) * 1000,
        "endTime": int(right.timestamp()) * 1000 - 1,
        "limit": (right - left).days,
    }


def request(provider, asset, feed, period):
    if period == "snapshot" and PUBLIC_SNAPSHOT_FEEDS.get(provider) == feed:
        if provider == "terra-releases" and asset in TERRA_RELEASES:
            return Request(
                provider, asset, feed, period, TERRA_API + asset, f"{asset}-release.json", 65536
            )
        if provider == "solana-releases" and asset in release_events.REPOSITORIES:
            return Request(
                provider,
                asset,
                feed,
                period,
                release_events.endpoint(asset),
                f"{asset}-releases.json",
                release_events.MAX_BYTES,
            )
        if provider == "fred" and asset in VINTAGE_SERIES:
            return Request(
                provider,
                asset,
                feed,
                period,
                MACRO_SERIES[asset].source,
                f"{asset}.csv",
                macro.MAX_BYTES,
            )
        if provider == "alternative-me" and asset == "BTC":
            return Request(
                provider,
                asset,
                feed,
                period,
                sentiment.ENDPOINT + "?limit=0&format=json",
                "bitcoin-sentiment.json",
                sentiment.MAX_BYTES,
            )
        if provider == "gpo" and asset in legislative.BILLS:
            bill = legislative.BILLS[asset]
            return Request(provider, asset, feed, period, bill.url, bill.filename, macro.MAX_BYTES)
    if (
        provider == "alfred"
        and asset in VINTAGE_SERIES
        and feed == "vintages"
        and period == "snapshot"
    ):
        return Request(
            provider,
            asset,
            feed,
            period,
            macro.ALFRED_URL,
            f"{asset}-vintages.json",
            macro.MAX_BYTES,
        )
    if (
        provider == "coin-metrics"
        and asset == asset.upper()
        and asset.lower() in coin.SPECS
        and feed == "community"
        and period == "snapshot"
    ):
        spec = coin.SPECS[asset.lower()]
        return Request(provider, asset, feed, period, spec.url, spec.filename, coin.MAX_BYTES)
    if (
        provider == "binance-vision"
        and feed == "spot daily REST"
        and asset in {"BTC", "ETH", "SOL"}
    ):
        left, _ = _rest_window(period)
        if "/" in period and left.date() < SPOT_BACKFILL_START[asset]:
            raise ValueError("Window predates registered Spot backfill scope")
        url = SPOT_API + "?" + urlencode(_rest_parameters(asset, period))
        token = period.replace("/", "_")
        return Request(
            provider, asset, feed, period, url, f"{asset}USDT-1d-{token}.json", binance.MAX_FILE
        )
    if provider == "binance-vision" and feed in {"spot daily", "spot hourly"}:
        url, filename = spot_address(
            asset, period, interval="1h" if feed == "spot hourly" else "1d"
        )
        return Request(provider, asset, feed, period, url, filename, ZIP_LIMIT)
    if provider == "binance-vision" and feed == book_depth.FEED:
        url, stem = book_depth.address(asset, period)
        return Request(provider, asset, feed, period, url, stem + ".zip", binance.MAX_FILE)
    if provider == "binance-vision" and feed in FEEDS:
        url, member = binance.archive_url(asset, feed, period)
        return Request(
            provider,
            asset,
            feed,
            period,
            url,
            member.removesuffix(".csv") + ".zip",
            binance.MAX_FILE,
        )
    raise ValueError("Dataset is outside the approved acquisition registry")


def plan(provider, asset, feed, start=None, end=None, *, today=None):
    if provider in {*PUBLIC_SNAPSHOT_FEEDS, "alfred"}:
        if start or end:
            raise ValueError(
                "This source delivers a complete publisher snapshot without date clipping"
            )
        return (request(provider, asset, feed, "snapshot"),)
    if not start or not end or feed not in FEEDS:
        raise ValueError("Supply an inclusive first and last period")
    width = 10 if feed in {"positioning", book_depth.FEED} else 7
    if len(start) != width or len(end) != width:
        raise ValueError("Use YYYY-MM-DD for positioning and YYYY-MM for monthly archives")
    first, last = (
        date.fromisoformat(value if width == 10 else value + "-01") for value in (start, end)
    )
    today = today or datetime.now(UTC).date()
    if not first <= last < (today if width == 10 else today.replace(day=1)):
        raise ValueError("Only ordered, completed periods are allowed")
    items = []
    while first <= last:
        if len(items) == FILE_LIMIT:
            raise ValueError(f"Select at most {FILE_LIMIT} files per run")
        items.append(request(provider, asset, feed, first.isoformat()[:width]))
        first = (
            first + timedelta(days=1)
            if width == 10
            else (first + timedelta(days=32)).replace(day=1)
        )
    return tuple(items)


def batch_plan(provider, assets, feeds, start=None, end=None):
    if not assets or not feeds or len(set(assets)) != len(assets) or len(set(feeds)) != len(feeds):
        raise ValueError("Each batch asset and feed must be unique")
    items = tuple(
        item
        for asset in assets
        for feed in feeds
        for item in plan(
            provider,
            asset,
            feed,
            start[:7] if start and len(start) == 10 and feed != "positioning" else start,
            end[:7] if end and len(end) == 10 and feed != "positioning" else end,
        )
    )
    if len(items) > FILE_LIMIT:
        raise ValueError(f"Select at most {FILE_LIMIT} files per batch")
    return items


def safe_directory(root, items):
    root = Path(root).expanduser().resolve()
    checkout = next(
        (
            p
            for p in (root, *root.parents)
            if (p / ".git").is_file() or (p / ".git" / "HEAD").is_file()
        ),
        None,
    )
    if checkout is not None:
        raise ValueError("Choose a local data folder outside Git")
    folder = root
    for component in (items.provider, items.asset, items.feed.replace(" ", "-")):
        folder /= component
        if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
            raise ValueError("Dataset folders cannot be links")
    return folder


def atomic_write(path, body):
    if path.is_symlink():
        raise ValueError("Refusing to write through a linked destination")
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _retain_sentiment(folder, body, record):
    """Preserve complete publisher receipts before replacing the active snapshot."""
    versions = folder / "receipts"
    if versions.is_symlink() or getattr(versions, "is_junction", lambda: False)():
        raise ValueError("Receipt folders cannot be links")
    versions.mkdir(mode=0o700, exist_ok=True)
    digest = sha256(body).hexdigest()
    stamp = datetime.fromisoformat(record["downloaded"]).astimezone(UTC)
    key = stamp.strftime("%Y%m%dT%H%M%S%fZ") + "-" + digest
    payload = versions / (key + ".json")
    manifest = versions / (key + ".manifest.json")
    if not (payload.exists() and manifest.exists()):
        if (
            sum(path.stat().st_size for path in versions.iterdir() if path.is_file()) + len(body)
            > 96_000_000
        ):
            raise ValueError("Sentiment receipt storage budget exceeded")
        atomic_write(payload, body)
        atomic_write(manifest, json.dumps(record).encode("utf-8"))


class EndpointUnavailable(ValueError):
    pass


def fetch(client, url, host, limit, quota, provider, now, *, optional=False, public_query=False):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != host
        or (parts.query and not public_query)
        or parts.fragment
    ):
        raise ValueError("Endpoint outside the acquisition allowlist")
    wait = quota.reserve_endpoint(
        provider, "research-files", now(), timedelta(seconds=2), shared_spacing=timedelta(seconds=2)
    )
    if wait:
        raise EndpointUnavailable("Provider cooldown active. Rerun after the recorded cooldown.")
    deadline = monotonic() + 30
    with client.stream("GET", url) as response:
        if response.status_code == 404 and optional:
            return None
        if response.status_code in {418, 429, 503}:
            received = now()
            delay = retry_wait(response.headers.get("retry-after"), received, 1)
            limit_seconds = (datetime.max.replace(tzinfo=UTC) - received).total_seconds() - 86400
            quota.extend(provider, received + timedelta(seconds=min(max(5, delay), limit_seconds)))
            raise EndpointUnavailable(f"Provider cooldown recorded for HTTP {response.status_code}")
        if (
            response.status_code != 200
            or response.headers.get("content-encoding", "identity") != "identity"
        ):
            raise EndpointUnavailable(
                f"Official endpoint returned HTTP {response.status_code} or unsupported encoding"
            )
        length = response.headers.get("content-length")
        if length is not None and (not length.isdecimal() or int(length) > limit):
            raise ValueError("Invalid or oversized declared download")
        content = bytearray()
        for chunk in response.iter_raw(65536):
            if len(content) + len(chunk) > limit or monotonic() >= deadline:
                raise ValueError("Download exceeded its byte or time budget")
            content.extend(chunk)
        if length is not None and int(length) != len(content):
            raise ValueError("Incomplete download")
        return bytes(content)


def _spot_rest_bars(item, body, stamp):
    params = _rest_parameters(item.asset, item.period)
    rows, rejected = normalize_page(
        json.loads(body),
        params["startTime"],
        params["endTime"] + 1,
        86400000,
        sha256(body).hexdigest(),
        stamp,
    )
    if rejected or not rows:
        raise ValueError("Invalid or empty closed spot bar history")
    return rows


def validate(item, body, stamp, checksum):
    if item.feed == book_depth.FEED:
        depth = book_depth.parse(body, checksum, item.asset, item.period, stamp)
        return (
            depth.first.isoformat(),
            depth.last.isoformat(),
            depth.pairs,
            depth.sampled - depth.pairs,
        )
    if item.provider in {"fred", "alternative-me", "gpo", "solana-releases", "terra-releases"}:
        data = admit_payload(item, body, stamp, checksum)
        if item.provider in {"solana-releases", "terra-releases"}:
            dates = tuple(row.public.date() for row in data.events)
        elif item.provider == "gpo":
            dates = tuple(row.action_day for row in data.events)
        elif item.provider == "alternative-me":
            dates = tuple(row.day for row in data.readings)
        else:
            dates = tuple(row.day for row in data.rows)
        if not dates:
            raise ValueError("No admissible public observations")
        missing = [str(day) for day in data.missing] if hasattr(data, "missing") else None
        return str(min(dates)), str(max(dates)), len(dates), missing
    if item.feed == "spot daily REST":
        left, right = _rest_window(item.period)
        observed = {row.start for row in _spot_rest_bars(item, body, stamp)}
        missing = [
            day.date().isoformat()
            for n in range((right - left).days)
            if (day := left + timedelta(days=n)) not in observed
        ]
        return (
            min(observed).date().isoformat(),
            max(observed).date().isoformat(),
            len(observed),
            missing,
        )
    if item.provider == "alfred":
        data = admit_payload(item, body, stamp, checksum)
        dates = {row.day for row in data.rows}
        return str(min(dates)), str(max(dates)), len(data.rows), None
    if item.provider == "coin-metrics":
        data = coin.read_archive(body, item.asset.lower(), stamp, permitted=True)
        days = {row.start.date() for row in data.rows}
        missing = [
            str(data.first_date + timedelta(days=n))
            for n in range((data.last_date - data.first_date).days + 1)
            if data.first_date + timedelta(days=n) not in days
        ]
        return str(data.first_date), str(data.last_date), len(days), missing
    if item.feed in {"spot daily", "spot hourly"}:
        return validate_spot(
            body,
            item.asset,
            item.period,
            stamp,
            checksum,
            interval="1h" if item.feed == "spot hourly" else "1d",
        )
    data = binance.archive_sample(
        body, stamp, item.asset, item.feed, item.period, origin="direct", checksum=checksum
    )
    if item.feed == "futures daily":
        count = len(data.metric("last"))
    else:
        count = len({row.clock.observed for row in data.rows})
    return (
        data.start.isoformat(),
        data.end.isoformat(),
        count,
        (data.expected - count if data.expected is not None else None),
    )


def admit_payload(item, body, stamp, checksum):
    """Hand verified bytes to the registered production importer."""
    if item.feed == book_depth.FEED:
        return book_depth.parse(body, checksum, item.asset, item.period, stamp)
    if item.provider == "terra-releases":
        return terra_events.admit(body, item.asset, stamp)
    if item.provider == "solana-releases":
        return release_events.ReleaseBatch(
            item.asset,
            stamp,
            release_events.admit_releases(body, item.asset, stamp, permitted=True),
        )
    if item.provider == "fred":
        return macro.read_archive(body, item.asset, stamp, permitted=True)
    if item.provider == "alternative-me":
        return sentiment.decode_response(body, stamp)
    if item.provider == "gpo":
        return legislative.read_bill_snapshot(body, item.asset, stamp, permitted=True)
    if item.asset in {"BTC", "ETH"} and item.feed in {"spot daily REST", "spot daily"}:
        bars = (
            _spot_rest_bars(item, body, stamp)
            if item.feed == "spot daily REST"
            else spot_bars(body, item.asset, item.period, stamp, checksum)[0]
        )
        return SpotPartition(item.asset, item.url, sha256(body).hexdigest(), bars)
    if item.asset == "SOL" and item.feed in {"spot daily REST", "spot daily"}:
        from cryptorisk.predictive.venue import prices_from_bars

        if item.feed == "spot daily":
            bars, _ = spot_bars(body, item.asset, item.period, stamp, checksum)
            return prices_from_bars(bars, sha256(body).hexdigest(), stamp, source=item.url)
        return prices_from_bars(_spot_rest_bars(item, body, stamp), sha256(body).hexdigest(), stamp)
    if item.provider == "alfred":
        return macro.read_archive(
            body,
            item.asset,
            stamp,
            permitted=True,
            filename=item.filename,
            attested=True,
            vintages=True,
        )
    if item.provider == "coin-metrics":
        return coin.read_archive(body, item.asset.lower(), stamp, permitted=True)
    if item.feed in {"funding", "positioning", "futures daily"}:
        return binance.archive_sample(
            body, stamp, item.asset, item.feed, item.period, origin="direct", checksum=checksum
        )
    return None


def load_saved(root, item, *, authorization, partition=False):
    if (
        not allows(authorization, Use.RESEARCH, Use.DERIVE)
        or authorization != item.provider
        or item != request(item.provider, item.asset, item.feed, item.period)
    ):
        raise ValueError("Separate approval and matching dataset identity are required")
    folder = safe_directory(root, item)
    target = folder / item.filename
    receipt = folder / (item.filename + ".manifest.json")
    companion = folder / (item.filename + ".CHECKSUM")
    if any(path.is_symlink() for path in (target, receipt, companion)) or not cached_download(
        item, target, receipt, companion
    ):
        raise ValueError("Missing, modified or unverified download")
    record = json.loads(receipt.read_text(encoding="utf-8"))
    body = target.read_bytes()
    checksum = companion.read_bytes() if companion.is_file() else None
    if sha256(body).hexdigest() != record["sha256"]:
        raise ValueError("Download changed before admission")
    data = admit_payload(item, body, datetime.fromisoformat(record["downloaded"]), checksum)
    if partition and item.feed in {"funding", "futures daily", "positioning"}:
        if not checksum:
            raise ValueError("A publisher checksum is required for automatic archive admission")
        from cryptorisk.participation.archive_store import store

        data = store(root, item, data, body, checksum)
    if partition and item.provider == "coin-metrics":
        from cryptorisk.onchain.archive_store import store as store_coin

        data = store_coin(root, data, body)
    if partition and item.provider == "alternative-me":
        from cryptorisk.behaviour.archive import SentimentArchive

        _retain_sentiment(folder, body, record)
        data = SentimentArchive(folder / "receipts", data.retrieved_at, data.digest)
    return record, data


def _get_file(client, item, quota, provider, clock, pace, key, retries, opener):
    for attempt in range(retries + 1):
        try:
            if item.provider == "alfred":
                if quota.reserve_endpoint(
                    provider,
                    "research-files",
                    clock(),
                    timedelta(seconds=2),
                    shared_spacing=timedelta(seconds=2),
                ):
                    raise EndpointUnavailable(
                        "Provider cooldown active. Resume after the recorded cooldown."
                    )
                try:
                    body = download_vintages(item.asset, key, opener=opener)
                except AlfredError as exc:
                    if exc.status in {429, 503}:
                        received = clock()
                        delay = min(
                            max(5, retry_wait(exc.retry_after, received, 1)),
                            (datetime.max.replace(tzinfo=UTC) - received).total_seconds() - 86400,
                        )
                        quota.extend(provider, received + timedelta(seconds=delay))
                        raise EndpointUnavailable("ALFRED provider cooldown recorded") from None
                    raise EndpointUnavailable(str(exc)) from None
            else:
                rest = item.feed == "spot daily REST"
                host = urlsplit(SPOT_API).netloc if rest else HOSTS[item.provider]
                body = fetch(
                    client,
                    item.url,
                    host,
                    item.limit,
                    quota,
                    provider,
                    clock,
                    public_query=rest
                    or item.provider in {"fred", "alternative-me", "solana-releases"},
                )
            return body
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
            if attempt == retries:
                raise
            pace(2.1 * (2**attempt))
    raise RuntimeError("Unreachable download state")


def cached_download(item, target, receipt, companion):
    if not (
        target.is_file()
        and receipt.is_file()
        and receipt.stat().st_size <= 500_000
        and target.stat().st_size <= item.limit
    ):
        return False
    try:
        record = json.loads(receipt.read_text(encoding="utf-8"))
        body = target.read_bytes()
        if record["sha256"] != sha256(body).hexdigest() or record["url"] != item.url:
            return False
        checksum = (
            companion.read_bytes()
            if companion.is_file() and companion.stat().st_size <= 512
            else None
        )
        observed = checksum.decode("ascii").split()[0].lower() if checksum else None
        if record.get("publisher_checksum") != observed:
            return False
        validate(item, body, datetime.fromisoformat(record["downloaded"]), checksum)
    except (
        ValueError,
        OSError,
        csv.Error,
        KeyError,
        IndexError,
        TypeError,
        BadZipFile,
        ProviderError,
        RuntimeError,
    ):
        return False
    return True


def acquire(
    items,
    root,
    *,
    authorization,
    transport=None,
    clock=lambda: datetime.now(UTC),
    pace=sleep,
    progress=None,
    paused=None,
    retries=0,
    alfred_key=None,
    alfred_opener=None,
    refresh_after=None,
):
    if (
        not allows(authorization, Use.ACQUIRE, Use.STORE, Use.RETAIN)
        or not items
        or len(items) > FILE_LIMIT
        or len(set(items)) != len(items)
        or type(retries) is not int
        or not 0 <= retries <= 3
        or refresh_after is not None
        and (not isinstance(refresh_after, timedelta) or refresh_after < timedelta(hours=1))
    ):
        raise ValueError("Choose one source and explicitly authorize its local storage scope")
    for item in items:
        if item.provider != authorization or item != request(
            item.provider, item.asset, item.feed, item.period
        ):
            raise ValueError("Source authorization or immutable request identity mismatch")
    root = Path(root).expanduser().resolve()
    folders = [safe_directory(root, item) for item in items]
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    quota = ProviderQuota(root)
    outcomes = []
    with httpx.Client(
        transport=transport,
        follow_redirects=False,
        timeout=httpx.Timeout(8, connect=5),
        headers={"Accept-Encoding": "identity", "User-Agent": "CryptoRiskAI/0.1"},
    ) as client:
        for item, folder in zip(items, folders, strict=True):
            if paused is not None and paused():
                break
            if progress is not None:
                progress(item.filename, "Checking local files")
            target = folder / item.filename
            receipt = folder / (item.filename + ".manifest.json")
            companion = folder / (item.filename + ".CHECKSUM")
            host = urlsplit(item.url).netloc
            denial = "acquisition-proxy:" + host
            unauthorized = f"acquisition-http-401:{host}"
            forbidden = f"acquisition-http-403:{host}"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                if any(path.is_symlink() for path in (target, receipt, companion)):
                    raise ValueError("Refusing a linked payload or metadata file")
                cached = None
                if cached_download(item, target, receipt, companion):
                    cached = json.loads(receipt.read_text(encoding="utf-8"))
                    refresh = (
                        refresh_after is not None
                        and (item.period == "snapshot" or bool(cached["missing_periods"]))
                        and clock() - datetime.fromisoformat(cached["downloaded"]) >= refresh_after
                    )
                    if not refresh:
                        outcomes.append((item.filename, "Verified existing file"))
                        if progress is not None:
                            progress(*outcomes[-1])
                        continue
                if quota.deadline(denial, clock()):
                    raise EndpointUnavailable(NETWORK_DENIAL + " · retry deferred")
                for code, key in ((401, unauthorized), (403, forbidden)):
                    if quota.deadline(key, clock()):
                        raise EndpointUnavailable(f"Publisher HTTP {code} · retry deferred")
                provider_key = {
                    "coin-metrics": coin.PROVIDER,
                    "binance-vision": binance.PROVIDER,
                    "alfred": "alfred",
                    "fred": "FRED",
                    "gpo": legislative.GPO,
                    "solana-releases": "GitHub publisher release API",
                    "terra-releases": "GitHub publisher release API",
                    "alternative-me": sentiment.PROVIDER,
                }[item.provider]
                if progress is not None:
                    progress(item.filename, "Downloading and validating")
                body = _get_file(
                    client,
                    item,
                    quota,
                    provider_key,
                    clock,
                    pace,
                    alfred_key,
                    retries,
                    alfred_opener,
                )
                stamp = clock()
                pace(2.1)
                checksum = None
                if item.provider == "binance-vision" and item.feed != "spot daily REST":
                    checksum = fetch(
                        client,
                        item.url + ".CHECKSUM",
                        HOSTS[item.provider],
                        512,
                        quota,
                        provider_key,
                        clock,
                        optional=True,
                    )
                    pace(2.1)
                first, last, count, missing = validate(item, body, stamp, checksum)
                digest = sha256(body).hexdigest()
                if cached and digest == cached["sha256"]:
                    outcomes.append((item.filename, "Verified existing file"))
                    if progress is not None:
                        progress(*outcomes[-1])
                    continue
                if cached and (
                    last < cached["actual_last"]
                    or (item.provider != "solana-releases" and first > cached["actual_first"])
                ):
                    raise EndpointUnavailable("Response shrank verified historical date coverage")
                record = {
                    **asdict(item),
                    "dataset_identifier": f"{item.provider}:{item.asset}:{item.feed}",
                    "instrument": (
                        f"{item.asset} native network and USD reference scope"
                        if item.provider == "coin-metrics"
                        else item.asset
                        if item.provider not in {"binance-vision"}
                        else f"{item.asset}USDT {'Spot' if item.feed.startswith('spot ') else 'USD-M perpetual'}"
                    ),
                    "downloaded": stamp.isoformat(),
                    "bytes": len(body),
                    "sha256": digest,
                    "publisher_checksum": checksum.decode("ascii").split()[0].lower()
                    if checksum
                    else None,
                    "validation": "production parser passed",
                    "actual_first": first,
                    "actual_last": last,
                    "eligible_records": count,
                    "missing_periods": missing,
                    "source_terms": TERMS[item.provider],
                    "storage": "explicit private local noncommercial authorization",
                    "derived_analytics": "attributed local research",
                    "machine_learning": "separate experiment approval required",
                    "ai_processing": False,
                    "public_redistribution": False,
                }
                if (
                    cached
                    and item.feed in {"funding", "futures daily", "positioning"}
                    and companion.is_file()
                ):
                    load_saved(root, item, authorization=authorization, partition=True)
                if item.feed in {"funding", "futures daily", "positioning"} and checksum:
                    from cryptorisk.participation.archive_store import store

                    store(root, item, admit_payload(item, body, stamp, checksum), body, checksum)
                if item.provider == "coin-metrics":
                    if cached:
                        load_saved(root, item, authorization=authorization, partition=True)
                    from cryptorisk.onchain.archive_store import store as store_coin

                    store_coin(root, admit_payload(item, body, stamp, checksum), body)
                if item.provider == "alternative-me":
                    if cached:
                        _retain_sentiment(folder, target.read_bytes(), cached)
                    _retain_sentiment(folder, body, record)
                atomic_write(target, body)
                if checksum:
                    atomic_write(companion, checksum)
                elif companion.exists():
                    companion.unlink()
                atomic_write(receipt, json.dumps(record, indent=2).encode("utf-8"))
                outcomes.append((item.filename, "Downloaded and validated"))
                if progress is not None:
                    progress(*outcomes[-1])
            except (
                ValueError,
                OSError,
                httpx.HTTPError,
                BadZipFile,
                ProviderError,
                RuntimeError,
                csv.Error,
                KeyError,
                IndexError,
                TypeError,
            ) as exc:
                # The planned filename is public. Never log network exceptions with proxy details.
                if isinstance(exc, EndpointUnavailable):
                    detail = str(exc)
                elif isinstance(exc, httpx.ProxyError):
                    detail = NETWORK_DENIAL
                    quota.extend(denial, clock() + timedelta(days=7))
                else:
                    detail = type(exc).__name__
                if isinstance(exc, EndpointUnavailable) and "retry deferred" not in detail:
                    for code, key in ((401, unauthorized), (403, forbidden)):
                        if f"HTTP {code}" in detail:
                            quota.extend(key, clock() + timedelta(days=7))
                outcomes.append((item.filename, f"Unavailable: {detail}"))
                if progress is not None:
                    progress(*outcomes[-1])
                if "cooldown" in detail.lower():
                    break
                if (
                    isinstance(exc, (httpx.HTTPError, EndpointUnavailable))
                    and "retry deferred" not in detail
                ):
                    pace(2.1)
    outcomes.extend(
        (item.filename, "Unavailable: paused or not attempted during provider cooldown")
        for item in items[len(outcomes) :]
    )
    return outcomes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=TERMS)
    parser.add_argument("asset", help="BTC, ETH, SOL or a comma-separated list")
    parser.add_argument("feed", help="A feed or comma-separated compatible feeds (quote spaces)")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--folder", type=Path, default=Path.home() / "CryptoRisk-Data")
    parser.add_argument(
        "--authorize-local-storage",
        choices=TERMS,
        help="Download only after reviewing the source terms",
    )
    args = parser.parse_args(argv)
    try:
        items = batch_plan(
            args.source, args.asset.split(","), args.feed.split(","), args.start, args.end
        )
        print(f"{len(items)} files; maximum payload {sum(i.limit for i in items) / 1e6:.1f} MB")
        print(f"Source terms: {TERMS[args.source]}")
        for item in items:
            print(item.url)
        if not args.authorize_local_storage:
            print("Dry run. No network requests or files written.")
            return 0
        results = acquire(
            items,
            args.folder,
            authorization=args.authorize_local_storage,
            alfred_key=os.environ.get("FRED_API_KEY"),
        )
        for name, status in results:
            print(f"{name}: {status}")
        return (
            0
            if len(results) == len(items)
            and all(not s.startswith("Unavailable") for _, s in results)
            else 1
        )
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
