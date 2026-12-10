"""Market refresh, guarded data access, and a segregated synthetic demonstration."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import duckdb

from cryptorisk.models import (
    DAY,
    Dataset,
    DisplayWindow,
    ErrorCode,
    MarketWindow,
    Origin,
    ProviderWindow,
    Receipt,
    Revision,
)
from cryptorisk.providers import REGISTRY, Batch, CandleProvider, ProviderError, normalize_rows
from cryptorisk.quota import ProviderQuota
from cryptorisk.settings import Settings
from cryptorisk.store import MarketSnapshot, MarketStore, StoreConflict, utc_now

DEMO_CLOCK = datetime(2025, 4, 1, 12, tzinfo=UTC)
REFRESH_INTERVAL = timedelta(minutes=15)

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


def daily_window(anchor: datetime, days: int) -> DisplayWindow:
    end = anchor.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return DisplayWindow(start=end - timedelta(days=days), end=end)


@dataclass(frozen=True)
class Acquisition:
    receipt: Receipt
    starts: tuple[datetime, ...]
    accepted: int
    confirmed: int
    rejected: int
    quarantined: int

    def covers(self, window: MarketWindow) -> bool:
        return (
            not self.receipt.error
            and not self.quarantined
            and not self.rejected
            and self.starts == window.starts(DAY)
        )


@dataclass(frozen=True)
class RefreshResult:
    error: ErrorCode | None = None
    cached: bool = False
    next_request_at: datetime | None = None
    acquisition: Acquisition | None = None


def _record(
    store: MarketStore,
    dataset: Dataset,
    window: MarketWindow,
    batch: Batch,
    *,
    receipt_id: str | None = None,
):
    error = None if batch.candles else ErrorCode.NO_DATA
    receipt = Receipt(
        receipt_id=receipt_id or uuid4().hex,
        window=window,
        retrieved_at=batch.retrieved_at,
        recorded_at=DEMO_CLOCK if dataset.origin == Origin.SYNTHETIC else None,
        raw_hashes=batch.raw_hashes,
        quarantined=batch.quarantined,
        conflicting=batch.conflicting,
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
    saved, starts, accepted, quarantined = store.acquisition(receipt.receipt_id)
    rejected = len(batch.candles) - len(starts) + len(batch.quarantined) - quarantined
    return RefreshResult(
        error,
        acquisition=Acquisition(
            saved, starts, accepted, len(starts) - accepted, rejected, quarantined
        ),
    )


def refresh(
    settings: Settings, store: MarketStore, window: MarketWindow, *, adapter=None, clock=utc_now
) -> RefreshResult:
    now = clock()
    approval = settings.approval(now)
    if approval is None:
        return RefreshResult(ErrorCode.UNAPPROVED)
    window = ProviderWindow(start=window.start, end=window.end)
    window.starts(DAY)
    dataset = REGISTRY[settings.provider].dataset
    try:
        quota = ProviderQuota(settings.data_dir)
        deadline = quota.reserve(dataset.provider, now, REFRESH_INTERVAL)
        if deadline:
            previous = store.snapshot(dataset, window, now).latest_attempt
            if (
                previous
                and previous.window.start <= window.start
                and previous.window.end >= window.end
            ):
                return RefreshResult(previous.error, cached=True, next_request_at=deadline)
            return RefreshResult(ErrorCode.COOLDOWN, next_request_at=deadline)
        source = adapter or CandleProvider(
            settings.provider, min_interval=1 / approval.requests_per_second
        )
        if source.source.dataset != dataset:
            raise StoreConflict("Refresh source does not match the approved dataset")
        retry_until = now + REFRESH_INTERVAL

        def record_retry_after(when: datetime):
            nonlocal retry_until
            quota.extend(dataset.provider, when)
            retry_until = max(retry_until, when)

        try:
            batch = source.fetch(window, on_retry_after=record_retry_after)
        except ProviderError as exc:
            receipt = Receipt(
                receipt_id=uuid4().hex, window=window, retrieved_at=clock(), error=exc.code
            )
            store.ingest(dataset, receipt)
            saved, _, _, _ = store.acquisition(receipt.receipt_id)
            return RefreshResult(
                exc.code,
                next_request_at=retry_until,
                acquisition=Acquisition(saved, (), 0, 0, 0, 0),
            )
        return _record(store, dataset, window, batch)
    except (duckdb.Error, sqlite3.Error, OSError, StoreConflict):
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
        receipt_id="demo-v1",
    )


def freshness(snapshot: MarketSnapshot, anchor: datetime) -> str:
    return snapshot.freshness(anchor)
