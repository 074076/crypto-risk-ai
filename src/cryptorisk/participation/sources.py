"""Fixed public Spot endpoints and bounded Binance Vision futures archive acquisition."""

import csv
import json
import re
import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from threading import RLock
from time import monotonic, sleep
from zipfile import BadZipFile, ZipFile

import httpx

from cryptorisk.models import ErrorCode
from cryptorisk.participation.activity import Trade
from cryptorisk.participation.contracts import (
    DAY,
    ZERO,
    Clock,
    Instrument,
    Kind,
    Observation,
    Receipt,
    number,
    positive,
)
from cryptorisk.providers import CandleProvider, ProviderError, retry_wait
from cryptorisk.quota import ProviderQuota
from cryptorisk.technical.binance_vision import PACE, PROVIDER, source_for

HOST = "https://data.binance.vision/data/futures/um"
SPOT = "https://data-api.binance.vision/api/v3"
PERMISSION = "Binance Vision CC BY-NC-SA 4.0 · local noncommercial evaluation"
LICENSE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
MAX_FILE = 4_000_000
MAX_ROWS = 2500
SYMBOLS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
INTERVAL_METRICS = timedelta(minutes=5)
ARCHIVE_CSV = {
    "funding": ("calc_time", "funding_interval_hours", "last_funding_rate"),
    "positioning": (
        "create_time",
        "symbol",
        "sum_open_interest",
        "sum_open_interest_value",
        "count_toptrader_long_short_ratio",
        "sum_toptrader_long_short_ratio",
        "count_long_short_ratio",
        "sum_taker_long_short_vol_ratio",
    ),
}


def instrument(asset: str, *, futures=False):
    if asset not in SYMBOLS:
        raise ValueError("Asset outside verified product scope")
    return Instrument(
        SYMBOLS[asset],
        PROVIDER,
        asset,
        "USDT",
        "USDT" if futures else asset,
        "USDT",
        Kind.LINEAR if futures else Kind.SPOT,
        None,
        "base",
    )


def archive_url(asset: str, feed: str, period: str):
    contract = instrument(asset, futures=True)
    symbol = contract.symbol
    if feed in {"funding", "futures daily"} and re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", period):
        if feed == "funding":
            group = f"monthly/fundingRate/{symbol}"
            stem = f"{symbol}-fundingRate-{period}"
        else:
            group = f"monthly/klines/{symbol}/1d"
            stem = f"{symbol}-1d-{period}"
    elif feed == "positioning" and re.fullmatch(r"20\d\d-\d\d-\d\d", period):
        date.fromisoformat(period)
        group = f"daily/metrics/{symbol}"
        stem = f"{symbol}-metrics-{period}"
    else:
        raise ValueError("Archive period or metric is outside scope")
    return f"{HOST}/{group}/{stem}.zip", f"{stem}.csv"


def epoch(raw, *, microseconds=False):
    if isinstance(raw, str) and raw.isascii() and raw.isdecimal():
        raw = int(raw) if len(raw) <= 16 else 0
    if type(raw) is not int or not 946684800000 <= raw <= 4_102_444_800_000_999:
        raise ValueError("Timestamp outside supported epoch range")
    if raw >= 10**14:
        if not microseconds:
            raise ValueError("Unexpected microsecond timestamp")
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=raw)
    if raw > 4_102_444_800_000:
        raise ValueError("Invalid millisecond timestamp")
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=raw)


def archive_time(raw):
    if not isinstance(raw, str):
        raise ValueError("Invalid archive timestamp")
    if raw.isascii() and raw.isdecimal():
        return epoch(raw)
    if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?", raw):
        raise ValueError("Unsupported archive timestamp precision")
    return datetime.fromisoformat(raw).replace(tzinfo=UTC)


def _clock(stamp, receipt, suffix, *, source_observed=None):
    ref = sha256(
        f"{receipt.fingerprint}|{stamp.isoformat()}|{suffix}|{source_observed}".encode()
    ).hexdigest()
    return Clock(stamp, receipt, ref, source_observed=source_observed)


@dataclass(frozen=True)
class Sample:
    feed: str
    instrument: Instrument
    source: str
    receipt: Receipt
    rows: tuple[Observation, ...] = ()
    trades: tuple[Trade, ...] = ()
    expected: int | None = None
    start: datetime | None = None
    end: datetime | None = None
    limitations: tuple[str, ...] = ()
    identity: str = "official endpoint"

    @property
    def releasable(self) -> bool:
        return self.identity != "filename and attestation only"

    def current(self, now: datetime) -> bool:
        if self.feed == "spot trades":
            return bool(
                self.end
                and timedelta() <= now - self.end <= timedelta(minutes=2)
                and timedelta() <= now - self.receipt.retrieved <= timedelta(minutes=2)
            )
        if self.feed == "spot daily":
            day = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            closes = self.metric("spot")
            return bool(
                closes
                and closes[-1].clock.observed == day
                and timedelta() <= now - self.receipt.retrieved <= timedelta(hours=1)
            )
        return False

    def metric(self, name):
        return tuple(row for row in self.rows if row.metric == name)


def _candles(payload, receipt, contract, *, archived=False):
    rows = []
    seen = set()
    for row in payload:
        if not isinstance(row, (list, tuple)) or len(row) != 12:
            raise ValueError("Unexpected candle schema")
        opened = epoch(row[0])
        closed = epoch(row[6])
        if opened.time().isoformat() != "00:00:00" or closed != opened + DAY - timedelta(
            milliseconds=1
        ):
            raise ValueError("Unexpected daily grid")
        if opened in seen:
            raise ValueError("Duplicate candle dates")
        seen.add(opened)
        end = opened + DAY
        if end > receipt.retrieved:
            if archived or opened > receipt.retrieved:
                raise ValueError("Future archive candle")
            continue
        opening, high, low, close = map(positive, row[1:5])
        if not low <= min(opening, close) <= max(opening, close) <= high:
            raise ValueError("Inconsistent candle prices")
        for total_idx, buy_idx, unit in ((5, 9, contract.asset), (7, 10, contract.quote)):
            total = number(row[total_idx], minimum=ZERO)
            buy = number(row[buy_idx], minimum=ZERO)
            if buy > total:
                raise ValueError("Taker buy exceeds eligible turnover")
            values = (
                ("base turnover" if total_idx == 5 else "turnover", total),
                ("taker buy", buy),
                ("taker sell", total - buy),
                ("signed taker volume", 2 * buy - total),
            )
            for name, value in values:
                rows.append(
                    Observation(
                        name,
                        contract,
                        _clock(end, receipt, f"{name}:{unit}", source_observed=closed),
                        value,
                        unit,
                        DAY,
                    )
                )
        name = "spot" if contract.kind == Kind.SPOT else "last"
        rows.append(
            Observation(
                name,
                contract,
                _clock(end, receipt, name, source_observed=closed),
                close,
                contract.quote,
                DAY,
            )
        )
    return tuple(sorted(rows, key=lambda row: row.clock.observed))


def parse_spot(
    body: bytes, received: datetime, asset: str, feed: str, *, origin="direct"
) -> Sample:
    endpoint = {"spot daily": "klines", "spot trades": "trades"}.get(feed)
    if not endpoint or not 0 < len(body) <= MAX_FILE or origin not in {"direct", "imported"}:
        raise ValueError("Unsupported Spot route")
    return spot_sample(
        json.loads(body, parse_float=Decimal),
        sha256(body).hexdigest(),
        received,
        asset,
        feed,
        origin,
    )


def spot_sample(payload, digest, received, asset, feed, origin):
    contract = instrument(asset)
    endpoint = "trades" if feed == "spot trades" else "klines"
    source = f"{SPOT}/{endpoint}"
    receipt = Receipt(source, origin, PERMISSION, received, digest)
    cap = 100 if feed == "spot trades" else 31
    if not isinstance(payload, list) or not 1 <= len(payload) <= cap:
        raise ValueError("Unexpected Spot response size")
    if feed == "spot trades":
        trades = []
        seen = set()
        for row in payload:
            if (
                not isinstance(row, dict)
                or not {"id", "price", "qty", "quoteQty", "time", "isBuyerMaker"} <= row.keys()
                or type(row["id"]) is not int
                or row["id"] < 0
                or type(row["isBuyerMaker"]) is not bool
                or row["id"] in seen
            ):
                raise ValueError("Invalid or duplicate individual trade")
            seen.add(row["id"])
            price, qty = positive(row["price"]), positive(row["qty"])
            quote = positive(row["quoteQty"])
            if abs(price * qty - quote) > Decimal("0.00000001"):
                raise ValueError("Trade quote quantity violates precision tolerance")
            stamp = epoch(row["time"])
            trade_id = str(row["id"])
            trades.append(
                Trade(
                    contract,
                    _clock(stamp, receipt, trade_id),
                    trade_id,
                    price,
                    qty,
                    "sell" if row["isBuyerMaker"] else "buy",
                )
            )
        trades.sort(key=lambda row: (row.clock.observed, int(row.event_id)))
        return Sample(
            feed,
            contract,
            source,
            receipt,
            trades=tuple(trades),
            start=trades[0].clock.observed,
            end=trades[-1].clock.observed,
            limitations=(
                "Recent individual executions in the returned sample. Completeness and beneficial owners are unknown.",
            ),
        )
    observations = _candles(payload, receipt, contract)
    right = received.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    left = right - 30 * DAY
    observations = tuple(row for row in observations if left < row.clock.observed <= right)
    return Sample(feed, contract, source, receipt, observations, expected=30, start=left, end=right)


def archive_sample(
    body: bytes,
    received: datetime,
    asset: str,
    feed: str,
    period: str,
    *,
    origin: str,
    checksum: bytes | None = None,
):
    source, filename = archive_url(asset, feed, period)
    if not 0 < len(body) <= MAX_FILE or origin not in {"direct", "imported"}:
        raise ValueError("Unsupported archive receipt")
    contract = instrument(asset, futures=True)
    digest = sha256(body).hexdigest()
    identity = (
        "official endpoint"
        if origin == "direct"
        else (
            "row-identified and user-attested"
            if feed == "positioning"
            else "filename and attestation only"
        )
    )
    if checksum is not None:
        expected_name = filename.removesuffix(".csv") + ".zip"
        if len(checksum) > 512:
            raise ValueError("Checksum exceeds its file limit")
        fields = checksum.decode("ascii").split()
        if (
            len(fields) != 2
            or fields[1].lstrip("*") != expected_name
            or fields[0].lower() != digest
        ):
            raise ValueError("Archive digest or identity does not match the checksum")
        identity = (
            "official checksum verified" if origin == "direct" else "user-attested checksum match"
        )
    receipt = Receipt(source, origin, PERMISSION, received, digest)
    try:
        with ZipFile(BytesIO(body)) as handle:
            members = handle.infolist()
            if (
                len(members) != 1
                or members[0].filename != filename
                or members[0].flag_bits & 1
                or not 0 < members[0].file_size <= MAX_FILE
            ):
                raise ValueError("Archive member is unsafe or unexpected")
            with handle.open(members[0]) as stream:
                data = stream.read(MAX_FILE + 1)
    except (BadZipFile, NotImplementedError, RuntimeError, OSError) as exc:
        raise ValueError("Invalid Binance Vision archive") from exc
    if not 0 < len(data) <= MAX_FILE:
        raise ValueError("Expanded archive outside limits")
    reader = csv.reader(StringIO(data.decode("utf-8-sig")), strict=True)
    values = []
    for row in reader:
        if len(values) == MAX_ROWS:
            raise ValueError("Archive row budget exceeded")
        values.append(row)
    if not values:
        raise ValueError("Archive has no rows")
    left = datetime.fromisoformat(period if feed == "positioning" else period + "-01").replace(
        tzinfo=UTC
    )
    right = left + DAY if feed == "positioning" else (left + 32 * DAY).replace(day=1)
    if right > received:
        raise ValueError("Archive period must be complete")
    if feed == "futures daily":
        if values[0] == [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time",
            "quote_volume",
            "count",
            "taker_buy_volume",
            "taker_buy_quote_volume",
            "ignore",
        ]:
            values.pop(0)
        rows = _candles(values, receipt, contract, archived=True)
        if not rows or any(not left < row.clock.observed <= right for row in rows):
            raise ValueError("Archive candles outside declared period")
        return Sample(
            feed,
            contract,
            source,
            receipt,
            rows,
            expected=(right - left).days,
            start=left,
            end=right,
            identity=identity,
        )
    if tuple(values[0]) != ARCHIVE_CSV[feed] or len(values) < 2:
        raise ValueError("Missing official archive fields")
    rows = []
    seen = set()
    for row in values[1:]:
        if len(row) != len(ARCHIVE_CSV[feed]):
            raise ValueError("Unexpected archive row width")
        source_observed = archive_time(row[0])
        stamp = source_observed.replace(microsecond=0) if feed == "funding" else source_observed
        if not left <= stamp < right or stamp in seen:
            raise ValueError("Archive timestamps are out of scope or duplicated")
        seen.add(stamp)
        if feed == "funding":
            hours = number(row[1])
            rate = number(row[2])
            if hours != hours.to_integral_value() or not 1 <= hours <= 24 or abs(rate) > 1:
                raise ValueError("Invalid funding rate or interval")
            interval = timedelta(hours=int(hours))
            if stamp.minute or stamp.second or stamp.microsecond:
                raise ValueError("Funding settlement is outside supported whole-hour grid")
            rows.append(
                Observation(
                    "settled funding",
                    contract,
                    _clock(stamp, receipt, "funding", source_observed=source_observed),
                    rate,
                    "fraction",
                    interval,
                )
            )
        else:
            if row[1] != contract.symbol or stamp.timestamp() % 300:
                raise ValueError("Positioning series identity or five-minute grid mismatch")
            metrics = (
                ("reported open interest quantity", row[2], contract.asset, None),
                ("reported open interest notional", row[3], contract.quote, None),
                ("top-trader account ratio", row[4], "ratio", "top-trader accounts"),
                ("top-trader position ratio", row[5], "ratio", "top-trader positions"),
                ("market account ratio", row[6], "ratio", "venue accounts"),
                ("reported taker ratio", row[7], "ratio", "venue taker volume"),
            )
            for name, raw, unit, population in metrics:
                if raw == "":
                    continue
                value = number(raw, minimum=ZERO)
                rows.append(
                    Observation(
                        name,
                        contract,
                        _clock(stamp, receipt, name, source_observed=source_observed),
                        value,
                        unit,
                        INTERVAL_METRICS,
                        population,
                    )
                )
    rows.sort(key=lambda row: row.clock.observed)
    intervals = {row.interval for row in rows}
    expected = 288 if feed == "positioning" else None
    if feed == "funding" and len(intervals) == 1:
        step = next(iter(intervals))
        if DAY % step == timedelta() and all(
            (row.clock.observed - left) % step == timedelta() for row in rows
        ):
            expected = (right - left) // step
    return Sample(
        feed,
        contract,
        source,
        receipt,
        tuple(rows),
        expected=expected,
        start=left,
        end=right,
        identity=identity,
        limitations=(
            "Archive timestamps are observations. Exact historic publication receipts are unavailable.",
        )
        + (
            (
                "Funding normalizes subsecond settlement jitter within the first nominal grid second and retains the original time.",
            )
            if feed == "funding"
            else ()
        ),
    )


class VisionResearch:
    """Shared provider quota, fixed download targets and bounded in-memory snapshots."""

    def __init__(self, directory: Path, *, clock=lambda: datetime.now(UTC), transport=None):
        self.quota = ProviderQuota(directory)
        self.clock = clock
        self.transport = transport
        self.lock = RLock()
        self.cache = {}

    def read(self, asset, feed, period="", *, permitted=False):
        if not permitted:
            return None, ErrorCode.UNAPPROVED
        key = asset, feed, period
        with self.lock:
            now = self.clock()
            old = self.cache.get(key)
            ttl = timedelta(minutes=2) if feed == "spot trades" else timedelta(hours=1)
            if old is not None and now - old.receipt.retrieved < ttl:
                return old, None
            try:
                if feed in {"spot daily", "spot trades"}:
                    source = source_for(asset, "1h")
                    if feed == "spot trades":
                        source = replace(source, endpoint=f"{SPOT}/trades")
                else:
                    target, _ = archive_url(asset, feed, period)
                if self.quota.reserve_endpoint(
                    PROVIDER, "participant-research", now, PACE, shared_spacing=PACE
                ):
                    return old, ErrorCode.COOLDOWN
                if feed in {"spot daily", "spot trades"}:
                    params = {
                        "symbol": SYMBOLS[asset],
                        "limit": 100 if feed == "spot trades" else 31,
                    }
                    if feed == "spot daily":
                        params["interval"] = "1d"
                    fetch = CandleProvider(source, clock=self.clock, transport=self.transport)
                    payload, digest, received = fetch.fetch_payload(
                        params, lambda t: self.quota.extend(PROVIDER, t)
                    )
                    result = spot_sample(payload, digest, received, asset, feed, "direct")
                else:
                    body = self._archive(target)
                    sleep(PACE.total_seconds())
                    checksum = None
                    if not self.quota.reserve_endpoint(
                        PROVIDER,
                        "participant-research",
                        self.clock(),
                        PACE,
                        shared_spacing=PACE,
                    ):
                        checksum = self._archive(target + ".CHECKSUM", missing_ok=True, limit=512)
                    result = archive_sample(
                        body,
                        self.clock(),
                        asset,
                        feed,
                        period,
                        origin="direct",
                        checksum=checksum,
                    )
            except ProviderError as exc:
                return old, exc.code
            except (ValueError, UnicodeError, csv.Error, RecursionError, OverflowError):
                return old, ErrorCode.SCHEMA
            except httpx.TimeoutException:
                return old, ErrorCode.TIMEOUT
            except (httpx.ProxyError, httpx.NetworkError):
                return old, ErrorCode.NETWORK
            except httpx.RequestError:
                return old, ErrorCode.RESPONSE
            except (sqlite3.Error, OSError):
                return old, ErrorCode.STORAGE
            if key not in self.cache and len(self.cache) >= 12:
                del self.cache[next(iter(self.cache))]
            self.cache[key] = result
            return result, None

    def _archive(self, url, *, missing_ok=False, limit=MAX_FILE):
        budget = monotonic() + 12
        with httpx.Client(
            transport=self.transport,
            follow_redirects=False,
            timeout=httpx.Timeout(6, connect=4),
            headers={"Accept-Encoding": "identity", "User-Agent": "CryptoRiskAI/0.1"},
        ) as client:
            with client.stream("GET", url) as response:
                status = response.status_code
                if status == 404 and missing_ok:
                    return None
                if status in {418, 429, 503}:
                    now = self.clock()
                    delay = retry_wait(response.headers.get("retry-after"), now, 1)
                    self.quota.extend(
                        PROVIDER,
                        now
                        + timedelta(
                            seconds=min(
                                max(delay, 5),
                                (datetime.max.replace(tzinfo=UTC) - now).total_seconds() - 86400,
                            )
                        ),
                    )
                    raise ProviderError(ErrorCode.RATE_LIMIT if status != 503 else ErrorCode.OUTAGE)
                if (
                    status != 200
                    or response.headers.get("content-encoding", "identity") != "identity"
                ):
                    raise ProviderError(ErrorCode.RESPONSE)
                body = bytearray()
                for item in response.iter_raw(65536):
                    if monotonic() >= budget:
                        raise ProviderError(ErrorCode.TIMEOUT)
                    if len(body) + len(item) > limit:
                        raise ProviderError(ErrorCode.RESPONSE)
                    body.extend(item)
        return bytes(body)
