"""Coin Metrics Community archives through fixed public CSV routes."""

import csv
import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import localcontext
from hashlib import sha256
from io import StringIO
from pathlib import Path
from threading import RLock
from time import monotonic

import httpx

from cryptorisk.onchain.contracts import (
    DAY,
    NATIVE,
    PERMISSION,
    STABLES,
    Asset,
    Chain,
    Finality,
    Metric,
    Observation,
    Receipt,
    Withdrawal,
    decimal,
    midnight,
    revision,
    utc,
)
from cryptorisk.providers import retry_wait
from cryptorisk.quota import ProviderQuota

BASE = "https://raw.githubusercontent.com/coinmetrics/data/master"
ATTRIBUTION = "https://github.com/coinmetrics/data"
PROVIDER = "coin-metrics-community-archive"
MAX_BYTES = 5_000_000
MAX_ROWS = 10_000
MAX_COLUMNS = 96
ARCHIVE_STALE = 3 * DAY
TTL = timedelta(hours=1)
PACE = timedelta(seconds=2)
DEADLINE = datetime(9999, 1, 1, tzinfo=UTC)
NETWORK_FIELDS = {
    "TxCnt": Metric.TRANSACTIONS,
    "TxTfrCnt": Metric.TRANSFERS,
    "AdrActCnt": Metric.ACTIVE,
    "AdrBalCnt": Metric.BALANCES,
    "FeeTotNtv": Metric.FEES,
    "BlkCnt": Metric.BLOCKS,
    "SplyCur": Metric.SUPPLY,
    "PriceUSD": Metric.PRICE,
}


@dataclass(frozen=True)
class Spec:
    code: str
    asset: Asset
    fields: tuple[tuple[str, Metric], ...]
    first: date
    archive_start: date | None = None

    @property
    def url(self) -> str:
        return f"{BASE}/csv/{self.code}.csv"

    @property
    def dataset(self) -> str:
        return f"{PROVIDER}:{self.code}:daily"

    @property
    def filename(self) -> str:
        return f"{self.code}.csv"


# First delivered archive day; this is neither an exchange listing nor a launch claim.
ADDITIONAL_NETWORKS = {
    "ltc": (Chain.LTC, date(2011, 10, 7)),
    "doge": (Chain.DOGE, date(2013, 12, 8)),
    "bch": (Chain.BCH, date(2017, 7, 28)),
    "xrp": (Chain.XRP, date(2013, 1, 1)),
    "ada": (Chain.ADA, date(2017, 9, 23)),
    "dash": (Chain.DASH, date(2014, 1, 19)),
    "etc": (Chain.ETC, date(2016, 7, 20)),
    "zec": (Chain.ZEC, date(2016, 10, 28)),
    "xlm": (Chain.XLM, date(2014, 8, 12)),
}

# Bound early reference quotes conservatively when they precede the admitted network.
REFERENCE_NETWORKS = {
    "bsv": (Chain.BSV, date(2018, 11, 15), date(2018, 11, 9)),
    "btg": (Chain.BTG, date(2017, 11, 12), date(2017, 10, 24)),
    "xmr": (Chain.XMR, date(2014, 4, 18), None),
    "dcr": (Chain.DCR, date(2016, 2, 8), None),
    "xem": (Chain.XEM, date(2015, 3, 31), None),
    "xtz": (Chain.XTZ, date(2018, 9, 17), date(2017, 6, 24)),
}


SPECS = {
    "btc": Spec(
        "btc",
        NATIVE[Chain.BTC],
        (
            *NETWORK_FIELDS.items(),
            ("IssTotNtv", Metric.SUBSIDY),
            ("HashRate", Metric.HASHRATE),
            ("CapMVRVCur", Metric.MVRV),
        ),
        date(2009, 1, 3),
    ),
    "eth": Spec("eth", NATIVE[Chain.ETH], tuple(NETWORK_FIELDS.items()), date(2015, 7, 30)),
    "sol": Spec("sol", NATIVE[Chain.SOL], (("ReferenceRateUSD", Metric.PRICE),), date(2020, 4, 11)),
    **{
        code: Spec(
            code,
            NATIVE[chain],
            tuple(
                (name, NETWORK_FIELDS[name])
                for name in (
                    "TxCnt",
                    "AdrActCnt",
                    "FeeTotNtv",
                    "SplyCur",
                    "PriceUSD",
                )
                if code != "dash" or name != "FeeTotNtv"
            ),
            first,
        )
        for code, (chain, first) in ADDITIONAL_NETWORKS.items()
    },
    **{
        code: Spec(
            code,
            NATIVE[chain],
            tuple((name, NETWORK_FIELDS[name]) for name in ("PriceUSD", "TxCnt", "AdrActCnt")),
            first,
            archive_start,
        )
        for code, (chain, first, archive_start) in REFERENCE_NETWORKS.items()
    },
    **{
        key: Spec(
            key,
            s.asset,
            (("SplyCur", Metric.SUPPLY), ("PriceUSD", Metric.PRICE)),
            s.first_metric_day,
            date(2018, 12, 20) if key == "dai" else None,
        )
        for key, s in STABLES.items()
    },
}


@dataclass(frozen=True)
class Archive:
    spec: Spec
    receipt: Receipt
    rows: tuple[Observation, ...]
    delivered: int
    first_date: date
    last_date: date
    columns: tuple[str, ...]
    partial: bool = False
    withdrawals: tuple[Withdrawal, ...] = ()
    blanks: frozenset[tuple[date, Metric]] = frozenset()

    def __post_init__(self):
        if self.spec != SPECS.get(self.spec.code) or not 1 <= self.delivered <= MAX_ROWS:
            raise ValueError("Archive identity or size is invalid")
        if self.receipt.source != self.spec.url or self.receipt.dataset != self.spec.dataset:
            raise ValueError("Receipt does not match the archive")
        if self.receipt.permission != PERMISSION or self.receipt.origin == "synthetic":
            raise ValueError("Archive restricts admission to official data within its local scope")
        fields = {metric for _, metric in self.spec.fields}
        if (
            type(self.partial) is not bool
            or not self.partial
            and self.first_date != (self.spec.archive_start or self.spec.first)
            or self.first_date > self.last_date
            or self.delivered > (self.last_date - self.first_date).days + 1
        ):
            raise ValueError("Archive coverage is invalid")
        if len(self.rows) + len(self.withdrawals) + len(self.blanks) > MAX_ROWS * len(
            self.spec.fields
        ) or any(
            row.receipt != self.receipt
            or row.asset != self.spec.asset
            or row.metric not in fields
            or row.end - row.start != DAY
            for row in self.rows
        ):
            raise ValueError("Observation does not match the archive contract")
        if any(
            item.receipt != self.receipt
            or item.prior.asset != self.spec.asset
            or item.prior.metric not in fields
            or item.prior.end - item.prior.start != DAY
            for item in self.withdrawals
        ):
            raise ValueError("Withdrawal does not match the archive contract")
        if any(
            metric not in fields
            or not self.first_date <= day <= self.last_date
            or midnight(day + DAY) > self.receipt.acquired
            for day, metric in self.blanks
        ):
            raise ValueError("Blank cell does not match the archive contract")

    def stale(self, now: datetime) -> bool:
        return utc(now) - midnight(self.last_date + DAY) > ARCHIVE_STALE


def read_archive(
    body: bytes,
    code: str,
    acquired: datetime,
    *,
    permitted: bool,
    filename: str | None = None,
    attested: bool = False,
    checksum: bytes | None = None,
    partial: bool = False,
    window: tuple[date, date] | None = None,
) -> Archive:
    """A named founder file uses the same financial parser as a direct acquisition."""
    if not permitted or code not in SPECS:
        raise ValueError("Dataset or local noncommercial use is unavailable")
    if not 0 < len(body) <= MAX_BYTES:
        raise ValueError("Archive exceeds its byte budget")
    spec = SPECS[code]
    acquired = utc(acquired)
    origin = "direct" if filename is None else "imported"
    if origin == "imported" and (filename != spec.filename or not attested):
        raise ValueError("Select the matching official CSV and confirm source attestation")
    digest = sha256(body).hexdigest()
    if checksum is not None:
        if len(checksum) > 256 or checksum.decode("ascii").split() != [digest, spec.filename]:
            raise ValueError("Supplied companion does not match the SHA-256 and filename")
    receipt = Receipt(
        spec.url, spec.dataset, digest, acquired, origin, PERMISSION, attested, checksum is not None
    )
    reader = csv.reader(StringIO(body.decode("utf-8-sig")), strict=True)
    header = next(reader, [])
    fields = dict(spec.fields)
    if (
        not 2 <= len(header) <= MAX_COLUMNS
        or header[0] != "time"
        or len(header) != len(set(header))
        or not any(field in header for field in fields)
        or any(not c or len(c) > 80 or not c.isascii() for c in header)
    ):
        raise ValueError("Unsupported Coin Metrics CSV schema")
    offsets = [(i, name, fields[name]) for i, name in enumerate(header) if name in fields]
    completion_column = (
        header.index("AssetEODCompletionTime") if "AssetEODCompletionTime" in header else None
    )
    dates = set()
    observations = []
    blanks = set()
    for data in reader:
        if len(dates) >= MAX_ROWS or len(data) != len(header) or any(len(x) > 128 for x in data):
            raise ValueError("Malformed or oversized CSV row")
        day = date.fromisoformat(data[0])
        start = midnight(day)
        end = start + DAY
        if data[0] != day.isoformat() or day in dates or day > acquired.date() or day.year < 2009:
            raise ValueError("Duplicate, future or noncanonical archive date")
        dates.add(day)
        if end > acquired or day < spec.first or window and not window[0] <= day <= window[1]:
            continue
        completion = None
        if completion_column is not None and (raw := data[completion_column]):
            if not raw.isascii() or not raw.isdecimal() or len(raw) > 10:
                raise ValueError("Invalid provider completion timestamp")
            completion = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=int(raw))
            if not start <= completion <= acquired:
                raise ValueError(
                    "Provider completion is outside the observation or acquisition clock"
                )
        for offset, column, metric in offsets:
            if not data[offset]:
                blanks.add((day, metric))
                continue
            value = decimal(data[offset])
            if metric == Metric.PRICE and not value:
                blanks.add((day, metric))
                continue
            method = f"Coin Metrics Community · {column}"
            if metric == Metric.HASHRATE:
                # Official BTC series is TH/s, the observation contract uses hash/s.
                with localcontext() as ctx:
                    ctx.prec = 96
                    value = value.scaleb(12)
                method += " · BTC TH/s normalized to hash/s"
            observations.append(
                Observation(
                    spec.asset,
                    metric,
                    value,
                    start,
                    end,
                    receipt,
                    revision(
                        "archive receipt v2",
                        receipt.dataset,
                        receipt.fingerprint,
                        acquired,
                        column,
                        day,
                    ),
                    method,
                    Finality.PROVIDER_ARCHIVE,
                    source_completion=completion,
                )
            )
    if not dates or not partial and min(dates) != (spec.archive_start or spec.first):
        raise ValueError("CSV start does not match the complete official asset archive identity")
    return Archive(
        spec,
        receipt,
        tuple(sorted(observations, key=lambda o: (o.start, o.metric))),
        len(dates),
        min(dates),
        max(dates),
        tuple(header),
        partial=partial,
        blanks=frozenset(blanks),
    )


@dataclass(frozen=True)
class Coverage:
    expected: int
    eligible: int
    missing: tuple[date, ...]
    first: date | None
    last: date | None


def coverage(rows, metric: Metric, first: date, last: date) -> Coverage:
    expected = (last - first).days + 1
    if not 1 <= expected <= MAX_ROWS:
        raise ValueError("Coverage time bounds are invalid")
    points = [r for r in rows if r.metric == metric and first <= r.start.date() <= last]
    days = {r.start.date() for r in points}
    if len(days) != len(points) or len({r.scope for r in points}) > 1:
        raise ValueError("Coverage requires one set of compatible dated observations")
    missing = tuple(first + i * DAY for i in range(expected) if first + i * DAY not in days)
    return Coverage(expected, len(days), missing, min(days, default=None), max(days, default=None))


@dataclass(frozen=True)
class MetricWindow:
    first: date
    last: date
    coverage: Coverage
    points: tuple[tuple[date, Observation | None], ...]
    latest: Observation | None
    freshness: str


def metric_window(rows, metric: Metric, first: date, last: date, now: datetime) -> MetricWindow:
    now = utc(now)
    if last >= now.date():
        raise ValueError("Calendar selection must end on a closed UTC day")
    eligible = tuple(r for r in rows if r.metric == metric and r.visible(now))
    result = coverage(eligible, metric, first, last)
    series = {r.start.date(): r for r in eligible if first <= r.start.date() <= last}
    latest = max(eligible, key=lambda r: r.end, default=None)
    freshness = "Unavailable"
    if latest is not None:
        age = (now.date() - latest.start.date()).days - 1
        freshness = (
            "Latest closed UTC day covered"
            if not age
            else "Historical · stale for current use"
            if now - latest.end > ARCHIVE_STALE
            else "Latest closed UTC day missing"
        )
    return MetricWindow(
        first,
        last,
        result,
        tuple((first + i * DAY, series.get(first + i * DAY)) for i in range(result.expected)),
        latest,
        freshness,
    )


class ArchiveService:
    """Provider pacing is shared. The bounded cache stores normalized rows in memory only."""

    def __init__(self, directory: Path, *, clock=lambda: datetime.now(UTC), transport=None):
        self.quota = ProviderQuota(directory)
        self.clock = clock
        self.transport = transport
        self.lock = RLock()
        self.cache: dict[str, Archive] = {}

    def get(self, code: str, *, permitted: bool) -> tuple[Archive | None, str | None]:
        if not permitted or code not in SPECS:
            return None, "Permission or dataset unavailable."
        key = SPECS[code]
        with self.lock:
            now = utc(self.clock())
            cached = self.cache.get(code)
            if cached is not None and timedelta() <= now - cached.receipt.acquired < TTL:
                return cached, None
            try:
                if self.quota.reserve_endpoint(PROVIDER, code, now, PACE, shared_spacing=PACE):
                    return cached, "Provider cooldown is active. Try again after the reservation."
                with httpx.Client(
                    timeout=httpx.Timeout(10.0), transport=self.transport, follow_redirects=False
                ) as client:
                    with client.stream(
                        "GET", key.url, headers={"Accept": "text/plain"}
                    ) as response:
                        if response.status_code in {429, 503}:
                            wait = min(
                                retry_wait(response.headers.get("Retry-After"), now, 4),
                                (DEADLINE - now).total_seconds(),
                            )
                            self.quota.extend(PROVIDER, now + timedelta(seconds=wait))
                            return (
                                cached,
                                f"HTTP {response.status_code}. Provider-wide cooldown applied.",
                            )
                        response.raise_for_status()
                        if response.headers.get("Retry-After"):
                            wait = min(
                                retry_wait(response.headers["Retry-After"], now, 1),
                                (DEADLINE - now).total_seconds(),
                            )
                            self.quota.extend(PROVIDER, now + timedelta(seconds=wait))
                        started = monotonic()
                        body = bytearray()
                        for chunk in response.iter_bytes(chunk_size=65_536):
                            if len(body) + len(chunk) > MAX_BYTES or monotonic() - started > 22:
                                raise ValueError("Archive transfer exceeded resource limits")
                            body.extend(chunk)
                archive = read_archive(body, code, self.clock(), permitted=True)
            except httpx.ProxyError:
                return cached, "Proxy connection denied or unavailable before an upstream response."
            except (httpx.RequestError, sqlite3.Error, OSError):
                return cached, "Connection or shared quota unavailable."
            except httpx.HTTPStatusError as stop:
                return (
                    cached,
                    f"Upstream HTTP {stop.response.status_code}. Archive acquisition failed.",
                )
            except (ValueError, UnicodeError, csv.Error) as stop:
                return cached, f"Archive rejected: {stop}."
            self.cache[code] = archive
            return archive, None
