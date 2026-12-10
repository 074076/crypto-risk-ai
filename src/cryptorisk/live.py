"""CoinLore's attributed reference prices and short-lived daily evaluation cache."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import RLock
from typing import Annotated

import duckdb
from pydantic import Field, ValidationError

from cryptorisk.market import _record, daily_window
from cryptorisk.models import (
    DAY,
    Asset,
    Dataset,
    ErrorCode,
    FrozenModel,
    Instrument,
    Origin,
    Price,
    Volume,
)
from cryptorisk.providers import (
    Batch,
    CandleProvider,
    Provider,
    ProviderError,
    normalize_batch_rows,
)
from cryptorisk.quota import ProviderQuota
from cryptorisk.store import MarketSnapshot, MarketStore, StoreConflict, utc_now

BASE = "https://api.coinlore.net/api/v2/"
TICKER = BASE + "ticker/"
OHLCV = BASE + "coin/ohlcv/"
ATTRIBUTION = "https://www.coinlore.com/"
POLL_SECONDS = 180
QUOTE_STALE = timedelta(minutes=10)
QUOTE_LIFETIME = timedelta(hours=1)
HISTORY_LIFETIME = timedelta(hours=24)
KNOWN_ASSETS = {
    "90": ("BTC", "bitcoin"),
    "80": ("ETH", "ethereum"),
    "48543": ("SOL", "solana"),
    "2710": ("BNB", "bnb"),
    "58": ("XRP", "xrp"),
}
HISTORY_IDS = ("90", "80")
PERCENT = Annotated[Decimal, Field(max_digits=38, decimal_places=18, allow_inf_nan=False)]


def reference_dataset(asset_id: str) -> Dataset:
    if asset_id not in HISTORY_IDS:
        raise ValueError("Unsupported CoinLore history instrument")
    symbol, canonical = KNOWN_ASSETS[asset_id]
    return Dataset(
        dataset_id=f"coinlore:{symbol}-USD:daily",
        provider="coinlore",
        instrument=Instrument(
            instrument_id=f"coinlore:{symbol}-USD:reference",
            venue="coinlore",
            provider_symbol=asset_id,
            base=Asset(asset_id=canonical, symbol=symbol, kind="crypto"),
            quote=Asset(asset_id="usd", symbol="USD", kind="fiat"),
            market="reference",
        ),
        interval_seconds=DAY,
    )


class Quote(FrozenModel):
    asset_id: str
    symbol: str
    instrument: str
    price: Price
    change_24h: PERCENT | None = None
    volume_usd_24h: Volume | None = None
    market_cap_usd: Volume | None = None


@dataclass(frozen=True)
class Quotes:
    rows: tuple[Quote, ...]
    sourced_at: datetime
    retrieved_at: datetime
    digest: str

    def stale(self, now: datetime) -> bool:
        return now - self.sourced_at > QUOTE_STALE


def utc_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Provider timestamp must be ISO text")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("Provider timestamp must be UTC")
    return parsed.astimezone(UTC)


def number(value: object) -> Decimal | int | str:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        raise ValueError("Expected a JSON number or decimal string")
    return value


def optional_number(row: dict, key: str):
    value = row.get(key)
    return None if value is None else number(value)


def envelope(payload: object, maximum: int) -> tuple[dict, list]:
    if not isinstance(payload, dict):
        raise ProviderError(ErrorCode.SCHEMA)
    data, meta = payload.get("data"), payload.get("meta")
    if not isinstance(meta, dict) or not isinstance(data, list) or len(data) > maximum:
        raise ProviderError(ErrorCode.SCHEMA)
    return meta, data


def parse_quotes(payload: object, digest: str, retrieved: datetime) -> Quotes:
    meta, data = envelope(payload, len(KNOWN_ASSETS))
    seen = set()
    quotes = []
    try:
        timestamp = utc_timestamp(meta["synced_at"])
        if meta["currency"] != "USD" or timestamp > retrieved + timedelta(seconds=5):
            raise ValueError("Unexpected currency or future provider timestamp")
        for row in data:
            if not isinstance(row, dict):
                raise ValueError("Expected quote object")
            identifier = row["id"]
            symbol, asset = KNOWN_ASSETS[identifier]
            if identifier in seen or row["symbol"] != symbol:
                raise ValueError("Conflicting quote identity")
            seen.add(identifier)
            quotes.append(
                Quote(
                    asset_id=asset,
                    symbol=symbol,
                    instrument=f"coinlore:{symbol}-USD:reference",
                    price=number(row["price_usd"]),
                    change_24h=optional_number(row, "percent_change_24h"),
                    volume_usd_24h=optional_number(row, "volume_24h_usd"),
                    market_cap_usd=optional_number(row, "market_cap_usd"),
                )
            )
    except (ValueError, KeyError, TypeError, OverflowError, ValidationError) as exc:
        raise ProviderError(ErrorCode.SCHEMA) from exc
    if not quotes:
        raise ProviderError(ErrorCode.NO_DATA)
    return Quotes(tuple(quotes), timestamp, retrieved, digest)


def parse_history(payload: object, asset_id: str, digest: str, retrieved: datetime) -> Batch:
    meta, rows = envelope(payload, 365)
    if meta.get("coin_id") != asset_id or meta.get("interval") != "1d":
        raise ProviderError(ErrorCode.SCHEMA)
    normalized = []
    try:
        for item in rows:
            if not isinstance(item, dict):
                raise ValueError("Expected candle object")
            start = utc_timestamp(item["time"])
            if start.microsecond:
                raise ValueError("Expected whole UTC day")
            # Shared candle validation can quarantine individual malformed OHLCV values.
            normalized.append(
                [
                    int(start.timestamp()),
                    *(item.get(k) for k in ("low", "high", "open", "close", "volume")),
                ]
            )
    except (KeyError, ValueError, OverflowError) as exc:
        raise ProviderError(ErrorCode.SCHEMA) from exc
    candles, quarantined, conflicts = normalize_batch_rows(
        [normalized], daily_window(retrieved, 365), retrieved, "coinbase"
    )
    return Batch(candles, quarantined, (digest,), retrieved, conflicts)


@dataclass(frozen=True)
class QuoteView:
    batch: Quotes | None
    error: ErrorCode | None
    next_request_at: datetime | None


class CoinLoreEvaluation:
    """Process-shared cache for local inspection; no provider data persisted to disk."""

    def __init__(self, directory: Path, *, clock=utc_now, transport=None, spacing_seconds=2):
        if not 2 <= spacing_seconds <= 60:
            raise ValueError("CoinLore request spacing must be 2–60 seconds")
        self.spacing = timedelta(seconds=spacing_seconds)
        self.quota = ProviderQuota(directory)
        self.clock = clock
        self.transport = transport
        self.lock = RLock()
        self.quotes: Quotes | None = None
        self.quote_error: ErrorCode | None = None
        self.history: dict[str, tuple[datetime, MarketStore]] = {}
        self.history_errors: dict[str, ErrorCode] = {}

    def _fetch(self, endpoint: str, params: dict, asset_id="90"):
        if endpoint not in (TICKER, OHLCV):
            raise ValueError("Unregistered CoinLore endpoint")
        client = CandleProvider(
            Provider(reference_dataset(asset_id), endpoint, "CoinLore"),
            transport=self.transport,
            clock=self.clock,
        )
        return client.fetch_payload(params, lambda when: self.quota.extend("coinlore", when))

    def current_quotes(self) -> QuoteView:
        with self.lock:
            now = self.clock()
            if self.quotes and now - self.quotes.retrieved_at >= QUOTE_LIFETIME:
                self.quotes = None
            try:
                deadline = self.quota.reserve_endpoint(
                    "coinlore",
                    "ticker",
                    now,
                    timedelta(seconds=POLL_SECONDS),
                    shared_spacing=self.spacing,
                )
                if deadline:
                    return QuoteView(self.quotes, self.quote_error, deadline)
                batch = parse_quotes(
                    *self._fetch(
                        TICKER,
                        {
                            "id": ",".join(KNOWN_ASSETS),
                            "currency": "usd",
                        },
                    )
                )
                if self.quotes and (
                    batch.sourced_at < self.quotes.sourced_at
                    or (
                        batch.sourced_at == self.quotes.sourced_at
                        and batch.rows != self.quotes.rows
                    )
                ):
                    raise ProviderError(ErrorCode.SCHEMA)
                self.quotes = batch
                self.quote_error = None
            except ProviderError as exc:
                self.quote_error = exc.code
            except (sqlite3.Error, OSError):
                self.quote_error = ErrorCode.STORAGE
            return QuoteView(self.quotes, self.quote_error, None)

    def history_snapshot(
        self, asset_id: str, days: int
    ) -> tuple[MarketSnapshot | None, ErrorCode | None]:
        dataset = reference_dataset(asset_id)
        with self.lock:
            now = self.clock()
            for key, (opened_at, db) in list(self.history.items()):
                if now - opened_at >= HISTORY_LIFETIME:
                    db.close()
                    del self.history[key]
            try:
                deadline = (
                    now
                    if asset_id in self.history
                    else self.quota.reserve_endpoint(
                        "coinlore",
                        f"daily-{asset_id}",
                        now,
                        timedelta(minutes=5),
                        previous_cooldown=HISTORY_LIFETIME,
                        shared_spacing=self.spacing,
                    )
                )
                if not deadline:
                    payload, digest, retrieved = self._fetch(
                        OHLCV,
                        {
                            "coin": asset_id,
                            "limit": 365,
                        },
                        asset_id,
                    )
                    batch = parse_history(payload, asset_id, digest, retrieved)
                    if not batch.candles:
                        raise ProviderError(ErrorCode.NO_DATA)
                    cached = self.history.get(asset_id)
                    store = MarketStore(Path(":memory:"), Origin.OBSERVED, clock=self.clock)
                    try:
                        _record(store, dataset, daily_window(retrieved, 365), batch)
                    except Exception:
                        store.close()
                        raise
                    self.history[asset_id] = (retrieved, store)
                    if cached:
                        cached[1].close()
                    self.history_errors.pop(asset_id, None)
            except ProviderError as exc:
                self.history_errors[asset_id] = exc.code
            except (sqlite3.Error, duckdb.Error, OSError, StoreConflict):
                self.history_errors[asset_id] = ErrorCode.STORAGE
            record = self.history.get(asset_id)
            if record is None:
                return None, self.history_errors.get(asset_id, ErrorCode.COOLDOWN)
            cutoff = self.clock()
            return record[1].snapshot(
                dataset, daily_window(cutoff, days), cutoff
            ), self.history_errors.get(asset_id)
