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


def snapshot(store, day, recorded=None):
    cutoff = date(recorded) if recorded is not None else None
    return store.snapshot(DATASET, WINDOW, date(day), cutoff)


def test_revision_replay_reversal_retraction_and_out_of_order(tmp_path):
    path = tmp_path / "observed.duckdb"
    now = date(1)
    with MarketStore(path, Origin.OBSERVED, clock=lambda: now) as store:
        for acquisition, version, value, publication in (
            (2, "e1", 100, 2),
            (6, "e3", 100, 6),
            (7, "e2", 90, 4),
            (8, "e4", None, 8),
            (9, "e3", 100, 6),
        ):
            now = date(acquisition)
            store.ingest(
                DATASET,
                receipt(f"poll{acquisition}", acquisition),
                [source_event(version, value, publication)],
            )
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
        store.ingest(DATASET, receipt("c", 5), [source_event("c", 95, 2, sequence=2)])
        disputed = snapshot(store, 5)
        assert not disputed.candles and disputed.events[0].revision.candle.close == 90
        assert disputed.conflicting[0].receipt.receipt_id == "c"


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
        store.ingest(DATASET, receipt("b", 3), [source_event("a", 110, 2)])
        disputed = snapshot(store, 3)
        assert disputed.last_success.receipt_id == "a"
        assert disputed.latest_attempt.receipt_id == "b"
        assert disputed.events[0].event_id == identifier and disputed.conflicting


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
        store.ingest(DATASET, receipt("old", 3), [live_event(80, 3)])
        disputed = snapshot(store, 5)
        assert disputed.events[0].event_id == third.event_id
        assert not disputed.candles and disputed.conflicting[0].receipt.receipt_id == "old"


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


def first_seen(value, day, start=START):
    return Revision(
        start=start,
        available_at=date(day),
        availability_basis="first_observed",
        candle=candle(value, start),
    )


def test_delayed_conflict_uses_latest_confirmation_and_preserves_frozen_state(tmp_path):
    now = date(2)
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED, clock=lambda: now) as store:
        store.ingest(DATASET, receipt("original", 2), [first_seen(100, 2)])
        now = date(6)
        store.ingest(DATASET, receipt("confirmed", 6), [first_seen(100, 6)])
        before = store.snapshot(DATASET, WINDOW, date(6))
        assert before.eligible_count == 1 and before.last_confirmation == date(6)
        now = date(7)
        store.ingest(DATASET, receipt("delayed", 5), [first_seen(90, 5)])
        after = store.snapshot(DATASET, WINDOW, date(7))
        assert after.events == before.events
        assert after.conflicting[0].reason == "delayed_conflict"
        assert after.latest_attempt.receipt_id == "delayed"
        assert after.last_success.receipt_id == "confirmed"
        assert after.last_confirmation is None and not after.analytically_eligible
        assert store.snapshot(DATASET, WINDOW, date(6), token=before.token) == before
        assert snapshot(store, 7, recorded=6) == before

        now = date(8)
        store.ingest(DATASET, receipt("new-check", 8), [first_seen(100, 8)])
        revalidated = snapshot(store, 8)
        assert revalidated.events == before.events and not revalidated.quarantined
        assert revalidated.last_confirmation == date(8)
        for next_day, value in ((9, 90), (10, 100)):
            now = date(next_day)
            store.ingest(
                DATASET, receipt(f"accepted-{next_day}", next_day), [first_seen(value, next_day)]
            )
        assert [snapshot(store, day).candles[0].close for day in (8, 9, 10)] == [100, 90, 100]
        assert snapshot(store, 10).events[0].event_id != before.events[0].event_id


def test_equal_time_conflict_requires_newer_confirmation(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        for index, value in enumerate((100, 90, 100)):
            store.ingest(DATASET, receipt(f"receipt-{index}", 3), [first_seen(value, 3)])
        disputed = snapshot(store, 3)
        assert disputed.events[0].revision.candle.close == 100
        assert disputed.eligible_count == 0 and disputed.conflicting
        assert disputed.last_success.receipt_id == "receipt-0"
        store.ingest(DATASET, receipt("later", 4), [first_seen(100, 4)])
        assert snapshot(store, 4).last_confirmation == date(4)
        assert not snapshot(store, 4).quarantined


def test_commit_clock_and_token_survive_backdating_and_identical_commit_times(tmp_path):
    now = date(5)
    path = tmp_path / "history.duckdb"
    with MarketStore(path, Origin.OBSERVED, clock=lambda: now) as store:
        store.ingest(DATASET, receipt("original", 3), [source_event("a", 100, 2)])
        frozen = store.freeze()
        assert (
            store.snapshot(DATASET, WINDOW, date(4), token=frozen).events[0].receipt.recorded_at
            == now
        )
        assert not snapshot(store, 4, recorded=4).events
        store.ingest(DATASET, receipt("late", 4), [source_event("b", 90, 3)])
        assert snapshot(store, 4, recorded=5).candles[0].close == 90
        assert store.freeze().sequence == frozen.sequence + 1
        assert store.snapshot(DATASET, WINDOW, date(4), token=frozen).candles[0].close == 100
        assert snapshot(store, 2, recorded=5).candles[0].close == 100
        changed_hint = receipt("late", 4).model_copy(update={"recorded_at": date(9)})
        store.ingest(DATASET, changed_hint, [source_event("b", 90, 3)])
        assert store.freeze().sequence == frozen.sequence + 1
    with MarketStore(path, Origin.OBSERVED) as store:
        assert store.snapshot(DATASET, WINDOW, date(4), token=frozen).candles[0].close == 100
    with MarketStore(tmp_path / "other.duckdb", Origin.OBSERVED) as store:
        with pytest.raises(StoreConflict, match="committed history"):
            store.snapshot(DATASET, WINDOW, date(4), token=frozen)


def test_quality_partial_quarantine_revalidation_and_failure(tmp_path):
    second = START + timedelta(days=1)
    with MarketStore(tmp_path / "quality.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("good", 3), [first_seen(100, 3), first_seen(110, 3, second)])
        ready = snapshot(store, 3)
        assert ready.coverage_percent == 100 and ready.analytically_eligible
        partial = receipt("partial", 4).model_copy(
            update={"quarantined": (START,), "conflicting": (START,)}
        )
        store.ingest(DATASET, partial, [first_seen(111, 4, second)])
        data = snapshot(store, 4)
        assert data.completeness == "Partial" and data.quality == "Degraded"
        assert data.coverage_percent == 50 and not data.missing and not data.analytically_eligible
        assert data.expected_count == 2 and data.eligible_count == 1
        assert data.conflicting[0].start == START and data.last_confirmation == date(4)
        assert data.events[0].revision.candle.close == 100

        invalid = receipt("invalid", 5, ErrorCode.NO_DATA).model_copy(
            update={"quarantined": (START,)}
        )
        store.ingest(DATASET, invalid)
        invalid_view = snapshot(store, 5)
        assert invalid_view.quarantined[0].reason == "conflict"
        assert invalid_view.latest_attempt.receipt_id == "invalid"
        assert snapshot(store, 5).last_successful_acquisition == date(4)

        store.ingest(DATASET, receipt("failure", 6, ErrorCode.OUTAGE))
        failed = snapshot(store, 6)
        assert failed.quarantined and failed.events == data.events
        assert (
            failed.last_confirmation == date(4) and failed.latest_attempt.error == ErrorCode.OUTAGE
        )
        assert failed.freshness(date(6)) == "Stale"

        store.ingest(DATASET, receipt("verified", 7), [first_seen(100, 7)])
        checked = snapshot(store, 7)
        assert checked.coverage_percent == 100 and not checked.quarantined
        assert checked.events[0] == ready.events[0] and checked.analytically_eligible
        # The newest market bar was not included in this successful revalidation.
        assert checked.last_successful_acquisition == date(7)
        assert checked.last_confirmation == date(4)


def test_synthetic_2001_daily_candles_across_provider_sized_ingestions(tmp_path):
    from cryptorisk.models import DAY, DisplayWindow, ProviderWindow, request_windows

    dataset = DEMO_DATASET
    whole = MarketWindow(start=START - timedelta(days=2001), end=START)
    expected = whole.starts(DAY)
    for limited in (ProviderWindow, DisplayWindow):
        with pytest.raises(ValueError, match="365 days"):
            limited(start=whole.start, end=whole.end)
    chunks = tuple(request_windows(whole))
    assert len(chunks) == 6
    assert tuple(start for chunk in chunks for start in chunk.starts(DAY)) == expected

    with MarketStore(tmp_path / "demo-history.duckdb", Origin.SYNTHETIC) as store:
        for index, chunk in enumerate(reversed(chunks)):
            attempt = Receipt(receipt_id=f"batch-{index}", window=chunk, retrieved_at=START)
            revisions = [
                Revision(
                    start=start,
                    available_at=START,
                    availability_basis="first_observed",
                    candle=candle(100 + (start - whole.start).days, start),
                )
                for start in chunk.starts(DAY)
            ]
            store.ingest(dataset, attempt, revisions)
            store.ingest(dataset, attempt, revisions)
        result = store.snapshot(dataset, whole, START)
        assert result.token.sequence == len(chunks)
        assert tuple(row.start for row in result.candles) == expected
        assert [row.close for row in result.candles] == list(range(100, 2101))
        assert result.coverage_percent == 100 and result.eligible_count == 2001
        assert not result.missing and not result.quarantined


def test_migration_keeps_legacy_receipts_and_does_not_trust_their_recorded_time(
    tmp_path, monkeypatch
):
    import cryptorisk.store as store_module

    path = tmp_path / "legacy.duckdb"
    migrations = store_module.MIGRATIONS
    # Build the original schema and one v1 row directly to exercise a real upgrade.
    with store_module.duckdb.connect(str(path)) as db:
        db.execute(migrations[0])
        db.execute("CREATE TABLE migrations (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO migrations VALUES (1)")
        db.execute("INSERT INTO environment VALUES (?)", [Origin.OBSERVED.value])
        db.execute(
            "INSERT INTO datasets VALUES (?, ?)",
            [DATASET.dataset_id, DATASET.model_dump_json(exclude={"schema_version"})],
        )
        db.execute(
            "INSERT INTO schema_contracts VALUES (?, ?, ?)",
            [DATASET.dataset_id, DATASET.schema_version, DATASET.model_dump_json()],
        )
        attempt = receipt("legacy", 3).model_copy(update={"quarantined": (START,)})
        from hashlib import sha256

        old_hash = sha256(attempt.model_dump_json(exclude={"conflicting"}).encode())
        old_hash.update(DATASET.model_dump_json().encode())
        db.execute(
            "INSERT INTO receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                attempt.receipt_id,
                DATASET.dataset_id,
                old_hash.hexdigest(),
                WINDOW.start,
                WINDOW.end,
                attempt.retrieved_at,
                attempt.recorded_at,
                None,
                attempt.model_dump_json(exclude={"conflicting"}),
            ],
        )
    with MarketStore(path, Origin.OBSERVED, clock=lambda: date(7)) as store:
        assert not snapshot(store, 6, recorded=6).quarantined
        restored = snapshot(store, 7, recorded=7)
        assert restored.quarantined[0].receipt.receipt_id == "legacy"
        assert restored.quarantined[0].receipt.recorded_at == date(7)
        store.ingest(DATASET, attempt)
        assert store.freeze().sequence == 1


def test_backup_rejects_corrupt_copy_and_preserves_source(tmp_path, monkeypatch):
    import cryptorisk.store as store_module

    source = tmp_path / "market.duckdb"
    target = tmp_path / "backup.duckdb"
    with MarketStore(source, Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("a", 2), [first_seen(100, 2)])
        monkeypatch.setattr(
            store_module.shutil, "copyfileobj", lambda source, target: target.write(b"bad")
        )
        with pytest.raises(StoreConflict, match="checksum"):
            store.backup(target)
        assert not target.exists()
        assert snapshot(store, 2).candles[0].close == 100


def test_later_commit_with_older_acquisition_does_not_regress_last_success(tmp_path):
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("newer-acquisition", 6), [source_event("b", 110, 4)])
        store.ingest(DATASET, receipt("delayed-acquisition", 5), [source_event("a", 100, 2)])
        observed = snapshot(store, 6)
        assert observed.latest_attempt.receipt_id == "delayed-acquisition"
        assert observed.last_successful_acquisition == date(6)
        assert observed.last_confirmation == date(6) and observed.candles[0].close == 110
        assert snapshot(store, 3).candles[0].close == 100


@pytest.mark.parametrize("change", ["venue", "quote", "base", "interval", "schema"])
def test_snapshot_rejects_incompatible_registered_identity(tmp_path, change):
    dataset = DATASET
    with MarketStore(tmp_path / "identity.duckdb", Origin.OBSERVED) as store:
        store.ingest(dataset, receipt("identity", 2), [first_seen(100, 2)])
        instrument = dataset.instrument
        if change in {"base", "quote"}:
            asset = getattr(instrument, change).model_copy(update={"asset_id": "another-asset"})
            requested = dataset.model_copy(
                update={"instrument": instrument.model_copy(update={change: asset})}
            )
        elif change == "venue":
            requested = dataset.model_copy(
                update={"instrument": instrument.model_copy(update={"venue": "other"})}
            )
        else:
            requested = dataset.model_copy(
                update=(
                    {"interval_seconds": 3600} if change == "interval" else {"schema_version": 2}
                )
            )
        with pytest.raises(StoreConflict):
            store.snapshot(requested, WINDOW, date(2))


def test_specific_fresh_acquisition_cannot_pass_on_seven_cached_candles(tmp_path):
    from cryptorisk.market import _record
    from cryptorisk.providers import Batch

    window = MarketWindow(start=START, end=date(8))
    rows = tuple(candle(100, day) for day in window.starts(86_400))
    with MarketStore(tmp_path / "smoke.duckdb", Origin.OBSERVED) as store:
        initial = _record(store, DATASET, window, Batch(rows, (), (), date(9)))
        assert initial.acquisition.covers(window)
        partial = _record(store, DATASET, window, Batch(rows[-1:], (), (), date(10)))
        assert snapshot(store, 10).last_success is not None
        assert len(store.snapshot(DATASET, window, date(10)).candles) == 7
        assert partial.acquisition.confirmed == 1 and partial.acquisition.accepted == 0
        assert not partial.acquisition.covers(window)


def test_chart_provenance_matches_latest_eligible_candle(tmp_path):
    second = date(2)
    with MarketStore(tmp_path / "provenance.duckdb", Origin.OBSERVED) as store:
        store.ingest(DATASET, receipt("earlier-origin", 3), [first_seen(100, 3)])
        store.ingest(DATASET, receipt("latest-origin", 4), [first_seen(110, 4, second)])
        issue = receipt("latest-conflict", 5).model_copy(
            update={"quarantined": (second,), "conflicting": (second,)}
        )
        store.ingest(DATASET, issue)
        view = snapshot(store, 5)
        assert view.candles[-1].start == view.latest_displayed_event.revision.start == START
        assert view.latest_displayed_event.receipt.receipt_id == "earlier-origin"
        assert not view.eligible_for_observed_research(permitted=False, minimum=1)


def test_observed_eligibility_requires_origin_permissions_and_sample(tmp_path):
    with MarketStore(tmp_path / "demo.duckdb", Origin.SYNTHETIC) as store:
        store.ingest(
            DEMO_DATASET, receipt("demo-one", 3), [first_seen(100, 3), first_seen(110, 3, date(2))]
        )
        result = store.snapshot(DEMO_DATASET, WINDOW, date(3))
        assert result.analytically_eligible
        assert not result.eligible_for_observed_research(permitted=True, minimum=1)
    with MarketStore(tmp_path / "observed.duckdb", Origin.OBSERVED) as store:
        store.ingest(
            DATASET, receipt("observed-one", 3), [first_seen(100, 3), first_seen(110, 3, date(2))]
        )
        result = snapshot(store, 3)
        assert result.eligible_for_observed_research(permitted=True, minimum=2)
        assert not result.eligible_for_observed_research(permitted=True, minimum=400)
        assert not result.eligible_for_observed_research(permitted=False, minimum=2)
