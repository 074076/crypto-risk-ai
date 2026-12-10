"""Market refresh, guarded data access, and a segregated synthetic demonstration."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock
from uuid import uuid4

import duckdb

from cryptorisk.models import DAY, Dataset, ErrorCode, MarketWindow, Origin, Receipt, Revision
from cryptorisk.providers import REGISTRY, Batch, CandleProvider, ProviderError, normalize_rows
from cryptorisk.settings import Settings
from cryptorisk.store import MarketSnapshot, MarketStore, StoreConflict, utc_now

DEMO_CLOCK = datetime(2025, 4, 1, 12, tzinfo=UTC)
REFRESH_INTERVAL = timedelta(minutes=15)
MAX_DATA_AGE = timedelta(hours=30)
REFRESH_LOCK = Lock()

DEMO_DATASET = Dataset(
    dataset_id="demo:BTC-USD:daily",
    provider="synthetic-fixture",
    instrument=REGISTRY["coinbase"].dataset.instrument.model_copy(
        update={
            "instrument_id": "fixture:BTC-USD:spot",
            "venue": "fixture",
            "provider_symbol": "FIXTURE-BTC-USD",
        }
    ),
    interval_seconds=DAY,
    origin=Origin.SYNTHETIC,
)


def daily_window(anchor: datetime, days: int) -> MarketWindow:
    end = anchor.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return MarketWindow(start=end - timedelta(days=days), end=end)


@dataclass(frozen=True)
class RefreshResult:
    error: ErrorCode | None = None
    cached: bool = False


def _record(
    store: MarketStore,
    dataset: Dataset,
    window: MarketWindow,
    batch: Batch,
    recorded_at: datetime,
    *,
    receipt_id: str | None = None,
):
    error = None if batch.candles else ErrorCode.NO_DATA
    receipt = Receipt(
        receipt_id=receipt_id or uuid4().hex,
        window=window,
        retrieved_at=batch.retrieved_at,
        recorded_at=recorded_at,
        raw_hashes=batch.raw_hashes,
        quarantined=batch.quarantined,
        error=error,
    )
    store.ingest(
        dataset,
        receipt,
        (
            Revision(
                start=candle.start,
                candle=candle,
                available_at=batch.retrieved_at,
                availability_basis="first_observed",
            )
            for candle in batch.candles
        ),
    )
    return RefreshResult(error)


def refresh(
    settings: Settings, store: MarketStore, window: MarketWindow, *, adapter=None, clock=utc_now
) -> RefreshResult:
    with REFRESH_LOCK:
        now = clock()
        approval = settings.approval(now)
        if approval is None:
            return RefreshResult(ErrorCode.UNAPPROVED)
        dataset = REGISTRY[settings.provider].dataset
        try:
            previous = store.snapshot(dataset, window, now, now).latest_attempt
            if (
                previous
                and previous.window.start <= window.start
                and previous.window.end >= window.end
                and now - previous.retrieved_at < REFRESH_INTERVAL
            ):
                return RefreshResult(previous.error, cached=True)
            source = adapter or CandleProvider(
                settings.provider, min_interval=1 / approval.requests_per_second
            )
            if source.source.dataset != dataset:
                raise StoreConflict("Refresh source does not match the approved dataset")
            try:
                batch = source.fetch(window)
            except ProviderError as exc:
                failed_at = clock()
                store.ingest(
                    dataset,
                    Receipt(
                        receipt_id=uuid4().hex,
                        window=window,
                        retrieved_at=failed_at,
                        recorded_at=failed_at,
                        error=exc.code,
                    ),
                )
                return RefreshResult(exc.code)
            return _record(store, dataset, window, batch, clock())
        except (duckdb.Error, StoreConflict):
            return RefreshResult(ErrorCode.STORAGE)


def seed_demo(store: MarketStore):
    # These deliberately invented integer values never go through a live database path.
    window = daily_window(DEMO_CLOCK, 365)
    rows = []
    for index, start in enumerate(window.starts(DAY)):
        if index % 23 == 9:
            continue
        opening = 52_000 + 95 * index + ((index * 11 % 37) - 18) * 120
        closing = opening + ((index * 7 % 19) - 9) * 165
        low = min(opening, closing) - 180 - index % 5 * 75
        high = max(opening, closing) + 210 + index % 4 * 90
        rows.append([int(start.timestamp()), low, high, opening, closing, 210 + index * 159 % 710])
    candles, quarantined = normalize_rows([rows], window, DEMO_CLOCK, "coinbase")
    _record(
        store,
        DEMO_DATASET,
        window,
        Batch(candles, quarantined, (), DEMO_CLOCK),
        DEMO_CLOCK,
        receipt_id="demo-v1",
    )


def freshness(snapshot: MarketSnapshot, anchor: datetime) -> str:
    if not snapshot.candles or not snapshot.last_success:
        return "Unavailable"
    newest_close = snapshot.candles[-1].start + timedelta(days=1)
    if (
        anchor - newest_close > MAX_DATA_AGE
        or anchor - snapshot.last_success.retrieved_at > MAX_DATA_AGE
    ):
        return "Stale"
    return "Current"
