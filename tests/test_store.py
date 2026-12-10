from datetime import UTC, datetime, timedelta

import pytest

from cryptorisk.market import DEMO_DATASET
from cryptorisk.models import Candle, ErrorCode, MarketWindow, Origin, Receipt, Revision
from cryptorisk.providers import REGISTRY
from cryptorisk.store import MarketStore, StoreConflict, restore_backup

START = datetime(2025, 6, 1, tzinfo=UTC)
WINDOW = MarketWindow(start=START, end=START + timedelta(days=2))
DATASET = REGISTRY["coinbase"].dataset


def date(day):
    return START + timedelta(days=day - 1)


def candle(value, start=START):
    return Candle(start=start, low=value, high=value, open=value, close=value, volume=1)


def source_event(identifier, value, day, *, sequence=None):
    return Revision(
        start=START,
        candle=None if value is None else candle(value),
        source_event=identifier,
        source_sequence=sequence,
        availability_basis="authoritative_source",
        available_at=date(day),
        publication_at=date(day),
    )


def receipt(identifier, day, error=None):
    return Receipt(
        receipt_id=identifier,
        window=WINDOW,
        retrieved_at=date(day),
        recorded_at=date(day),
        error=error,
    )


def snapshot(store, day, recorded=10):
    return store.snapshot(DATASET, WINDOW, date(day), date(recorded))


def test_revision_replay_reversal_retraction_and_out_of_order(tmp_path):
    path = tmp_path / "observed.duckdb"
    with MarketStore(path, Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("poll1", 2), [source_event("e1", 100, 2)])
        store.ingest(DATASET, receipt("poll3", 6), [source_event("e3", 100, 6)])
        store.ingest(DATASET, receipt("poll2", 7), [source_event("e2", 90, 4)])
        store.ingest(DATASET, receipt("poll4", 8), [source_event("e4", None, 8)])
        store.ingest(DATASET, receipt("poll5", 9), [source_event("e3", 100, 6)])
    with MarketStore(path, Origin.OBSERVED) as store:
        a, b, a_again = [snapshot(store, day).events[0] for day in (2, 4, 6)]
        assert [event.revision.candle.close for event in (a, b, a_again)] == [100, 90, 100]
        assert a.event_id != a_again.event_id and a.content_hash == a_again.content_hash
        assert snapshot(store, 4, recorded=6).candles[0].close == 100
        retracted = snapshot(store, 8)
        assert not retracted.candles and retracted.events[0].revision.source_event == "e4"
        assert set(retracted.missing) == set(WINDOW.starts(86_400))
        assert snapshot(store, 9).events[0].revision.source_event == "e4"


def test_same_publication_time_uses_explicit_sequence(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("a", 3), [source_event("a", 90, 2, sequence=2)])
        store.ingest(DATASET, receipt("b", 4), [source_event("b", 100, 2, sequence=1)])
        assert snapshot(store, 4).candles[0].close == 90
        with pytest.raises(StoreConflict, match="ambiguous"):
            store.ingest(DATASET, receipt("c", 5), [source_event("c", 95, 2, sequence=2)])


def test_idempotent_receipt_and_conflict(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        event = source_event("a", 100, 2)
        attempt = receipt("a", 2)
        store.ingest(DATASET, attempt, [event])
        identifier = snapshot(store, 2).events[0].event_id
        store.ingest(DATASET, attempt, [event])
        assert snapshot(store, 2).events[0].event_id == identifier
        with pytest.raises(StoreConflict, match="Receipt identity"):
            store.ingest(DATASET, attempt, [source_event("a", 110, 2)])
        with pytest.raises(StoreConflict, match="Source event identity"):
            store.ingest(DATASET, receipt("b", 3), [source_event("a", 110, 2)])
        assert snapshot(store, 3).latest_attempt.receipt_id == "a"


def test_unversioned_receipts_preserve_observed_revisions(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:

        def live_event(value, day):
            return Revision(
                start=START,
                available_at=date(day),
                availability_basis="first_observed",
                candle=candle(value),
            )

        for day, value in enumerate((100, 100, 90, 100), start=2):
            store.ingest(DATASET, receipt(f"poll-{day}", day), [live_event(value, day)])
        first, repeated, second, third = [snapshot(store, day).events[0] for day in (2, 3, 4, 5)]
        assert first.event_id == repeated.event_id
        assert len({first.event_id, second.event_id, third.event_id}) == 3
        assert not snapshot(store, 1).candles
        with pytest.raises(StoreConflict, match="older"):
            store.ingest(DATASET, receipt("old", 3), [live_event(80, 3)])


def test_interrupted_write_rolls_back_everything(tmp_path, monkeypatch):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        append = store._append_event

        def interrupt(dataset, attempt, event):
            append(dataset, attempt, event)
            raise RuntimeError("simulated interruption before commit")

        with monkeypatch.context() as patch:
            patch.setattr(store, "_append_event", interrupt)
            with pytest.raises(RuntimeError, match="simulated interruption"):
                store.ingest(DATASET, receipt("a", 2), [source_event("a", 100, 2)])
        assert not snapshot(store, 2).events
        assert snapshot(store, 2).latest_attempt is None
        store.ingest(DATASET, receipt("a", 2), [source_event("a", 100, 2)])
        assert snapshot(store, 2).candles[0].close == 100


def test_outage_preserves_cache_and_records_error(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("ok", 2), [source_event("a", 100, 2)])
        store.ingest(DATASET, receipt("failure", 3, ErrorCode.SCHEMA))
        result = snapshot(store, 3)
        assert result.candles[0].close == 100
        assert result.latest_attempt.error == ErrorCode.SCHEMA
        assert result.last_success.receipt_id == "ok"


def test_backup_restore_persists_origin_and_revisions(tmp_path):
    backup, output = tmp_path / "backup.duckdb", tmp_path / "restored.duckdb"
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("a", 2), [source_event("a", 100, 2)])
        store.ingest(DATASET, receipt("b", 3), [source_event("b", 80, 3)])
        store.backup(backup)
        with pytest.raises(FileExistsError):
            store.backup(backup)
        assert snapshot(store, 3).candles[0].close == 80
    with pytest.raises(StoreConflict):
        restore_backup(backup, output, Origin.SYNTHETIC)
    restore_backup(backup, output, Origin.OBSERVED)
    with MarketStore(output, Origin.OBSERVED) as store:
        assert [snapshot(store, day).candles[0].close for day in (2, 3)] == [100, 80]


def test_origin_segregation(tmp_path):
    path = tmp_path / "market.duckdb"
    with MarketStore(path, Origin.OBSERVED) as store:
        with pytest.raises(StoreConflict, match="distinct"):
            store.ingest(DEMO_DATASET, receipt("a", 2))
    with pytest.raises(StoreConflict, match="origin"):
        MarketStore(path, Origin.SYNTHETIC)


def test_reject_unclosed_observation(tmp_path):
    obs = candle(100, date(2))
    event = Revision(
        start=obs.start, available_at=date(2), candle=obs, availability_basis="first_observed"
    )
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        with pytest.raises(StoreConflict, match="unclosed"):
            store.ingest(DATASET, receipt("a", 2), [event])
