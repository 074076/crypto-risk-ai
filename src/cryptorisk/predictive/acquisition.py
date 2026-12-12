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
from urllib.parse import urlsplit
from zipfile import BadZipFile

import httpx

from cryptorisk.onchain import sources as coin
from cryptorisk.participation import sources as binance
from cryptorisk.predictive.spot_archive import ZIP_LIMIT, spot_address, validate_spot
from cryptorisk.providers import ProviderError, retry_wait
from cryptorisk.quota import ProviderQuota

TERMS = {
    "coin-metrics": "https://github.com/coinmetrics/data/blob/master/LICENSE",
    "binance-vision": "https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md",
}
HOSTS = {"coin-metrics": "raw.githubusercontent.com", "binance-vision": "data.binance.vision"}
FEEDS = ("spot daily", "spot hourly", "funding", "futures daily", "positioning")
FILE_LIMIT = 120


@dataclass(frozen=True)
class Request:
    provider: str
    asset: str
    feed: str
    period: str
    url: str
    filename: str
    limit: int


def request(provider, asset, feed, period):
    if (
        provider == "coin-metrics"
        and asset in {"BTC", "ETH", "SOL"}
        and feed == "community"
        and period == "snapshot"
    ):
        spec = coin.SPECS[asset.lower()]
        return Request(provider, asset, feed, period, spec.url, spec.filename, coin.MAX_BYTES)
    if provider == "binance-vision" and feed in {"spot daily", "spot hourly"}:
        url, filename = spot_address(
            asset, period, interval="1h" if feed == "spot hourly" else "1d"
        )
        return Request(provider, asset, feed, period, url, filename, ZIP_LIMIT)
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
    if provider == "coin-metrics":
        if start or end:
            raise ValueError("Community downloads deliver a complete publisher snapshot")
        return (request(provider, asset, feed, "snapshot"),)
    if not start or not end or feed not in FEEDS:
        raise ValueError("Supply an inclusive first and last period")
    width = 10 if feed == "positioning" else 7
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
        for item in plan(provider, asset, feed, start, end)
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


class EndpointUnavailable(ValueError):
    pass


def fetch(client, url, host, limit, quota, provider, now, *, optional=False):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != host or parts.query or parts.fragment:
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


def validate(item, body, stamp, checksum):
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
    items, root, *, authorization, transport=None, clock=lambda: datetime.now(UTC), pace=sleep
):
    if (
        authorization not in TERMS
        or not items
        or len(items) > FILE_LIMIT
        or len(set(items)) != len(items)
    ):
        raise ValueError("Choose one source and explicitly authorize its local storage scope")
    for item in items:
        if item.provider != authorization or item != request(
            item.provider, item.asset, item.feed, item.period
        ):
            raise ValueError("Source authorization or immutable request identity mismatch")
    root = Path(root).expanduser().resolve()
    folders = [safe_directory(root, item) for item in items]
    root.mkdir(parents=True, exist_ok=True)
    quota = ProviderQuota(root)
    outcomes = []
    with httpx.Client(
        transport=transport,
        follow_redirects=False,
        timeout=httpx.Timeout(8, connect=5),
        headers={"Accept-Encoding": "identity", "User-Agent": "CryptoRiskAI/0.1"},
    ) as client:
        for item, folder in zip(items, folders, strict=True):
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / item.filename
            receipt = folder / (item.filename + ".manifest.json")
            companion = folder / (item.filename + ".CHECKSUM")
            try:
                if any(path.is_symlink() for path in (target, receipt, companion)):
                    raise ValueError("Refusing a linked payload or metadata file")
                if cached_download(item, target, receipt, companion):
                    outcomes.append((item.filename, "Verified existing file"))
                    continue
                provider_key = (
                    coin.PROVIDER if item.provider == "coin-metrics" else binance.PROVIDER
                )
                body = fetch(
                    client, item.url, HOSTS[item.provider], item.limit, quota, provider_key, clock
                )
                stamp = clock()
                pace(2.1)
                checksum = None
                if item.provider == "binance-vision":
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
                record = {
                    **asdict(item),
                    "dataset_identifier": f"{item.provider}:{item.asset}:{item.feed}",
                    "instrument": (
                        f"{item.asset} native network and USD reference scope"
                        if item.provider == "coin-metrics"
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
                atomic_write(target, body)
                if checksum:
                    atomic_write(companion, checksum)
                elif companion.exists():
                    companion.unlink()
                atomic_write(receipt, json.dumps(record, indent=2).encode("utf-8"))
                outcomes.append((item.filename, "Downloaded and validated"))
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
                detail = str(exc) if isinstance(exc, EndpointUnavailable) else type(exc).__name__
                outcomes.append((item.filename, f"Unavailable: {detail}"))
                if "cooldown" in detail.lower():
                    break
    outcomes.extend(
        (item.filename, "Unavailable: not attempted during provider cooldown")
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
        results = acquire(items, args.folder, authorization=args.authorize_local_storage)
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
