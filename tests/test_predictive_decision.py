"""Synthetic-only adversarial fixtures for decision reconstruction and provenance."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest
from test_predictive import NOW, START, archive, price, research

from cryptorisk.intelligence.integrations import MACRO_PERMISSION, macro_history
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.macro.contracts import Book
from cryptorisk.macro.sources import EARLIEST_VINTAGE, LATEST_VINTAGE, read_archive
from cryptorisk.onchain.contracts import DAY, PERMISSION
from cryptorisk.onchain.sources import SPECS
from cryptorisk.predictive.acquisition import batch_plan, validate
from cryptorisk.predictive.authentication import Protocol
from cryptorisk.predictive.diagnostics import Measurement, assess_families, detect
from cryptorisk.predictive.events import Event
from cryptorisk.predictive.history import VENUE_DATASET, VENUE_SCOPE
from cryptorisk.predictive.panels import build_decision_panel, macro_release_features
from cryptorisk.predictive.phase09 import phase09_rows
from cryptorisk.predictive.records import Abstention, record_abstention, settle_abstention


def test_historical_index_batch_matches_approved_anchor_scores_and_retains_witnesses():
    scope = research(archive(300))
    anchors = tuple(START + n * DAY for n in range(200, 227))
    result = tuple(phase09_rows(scope, "BTC", anchors, window=90))
    assert len(result) == 27
    for day, scores, regimes in (result[0], result[-1]):
        snap = scope.snapshot("BTC", day, 90)
        assert (scores, regimes) == (snap.scores, snap.regimes)
        assert next(row for row in scores if row.definition.code == "IDX-01").coverage == D(".80")
    panel = build_decision_panel(
        scope, Protocol("BTC", anchors[0], anchors[-1], 7, D(20)), window=90
    )
    feature = next(f for f in panel.features[0] if f.name == "IDX-01")
    assert feature.calibration_days == 90
    assert len(feature.witnesses) >= 90
    assert max(w.measured for w in feature.witnesses) <= feature.end
    assert "IDX-09" in panel.missing_at(panel.features[0])
    with pytest.raises(ValueError, match="failed reconstruction"):
        build_decision_panel(
            scope,
            Protocol("BTC", anchors[0], anchors[-1], 7, D(20)),
            window=90,
            claim=replace(panel, features=()),
        )


def test_replay_withholds_a_retroactive_archive_without_actual_decision_receipts():
    scope = research(archive(150), mode=Basis.RECORDED)
    protocol = Protocol("BTC", START, START + 100 * DAY, 7, D(20))
    panel = build_decision_panel(scope, protocol)
    assert panel.features == ()
    assert dict(panel.sample.exclusions)["feature unavailable"] == 101
    assert panel.sample.marks > 90


def test_vintage_replay_does_not_use_later_revisions_or_forge_receipts():
    rows = [
        {
            "date": "2020-01-01",
            "value": "3.6",
            "realtime_start": "2020-02-07",
            "realtime_end": "2020-03-16",
        },
        {
            "date": "2020-01-01",
            "value": "4.0",
            "realtime_start": "2020-03-17",
            "realtime_end": "9999-12-31",
        },
        {
            "date": "2020-02-01",
            "value": "3.5",
            "realtime_start": "2020-03-06",
            "realtime_end": "9999-12-31",
        },
    ]
    response = {
        "series_id": "UNRATE",
        "response": {
            "count": len(rows),
            "offset": 0,
            "output_type": 1,
            "observations": rows,
            "units": "lin",
            "realtime_start": EARLIEST_VINTAGE,
            "realtime_end": LATEST_VINTAGE,
        },
    }
    dataset = read_archive(
        json.dumps(response).encode(),
        "UNRATE",
        NOW,
        permitted=True,
        filename="UNRATE-vintages.json",
        attested=True,
        vintages=True,
    )
    book = Book().add(dataset, permitted=True)
    early = datetime(2020, 3, 12, tzinfo=UTC)
    later = datetime(2020, 3, 19, tzinfo=UTC)
    scope = {MACRO_PERMISSION}

    def unemployment(end, basis):
        items = macro_history(book, "BTC", START, end, Cutoff(end, NOW, basis), scope)
        return macro_release_features(items, end, basis)

    (initial,) = tuple(unemployment(early, Basis.PUBLIC))
    (amended,) = tuple(unemployment(later, Basis.PUBLIC))
    assert initial.value == D("-.1")
    assert amended.value == D("-.5")
    assert initial.available == NOW and max(w.public for w in initial.witnesses) < early
    assert tuple(unemployment(early, Basis.RECORDED)) == ()


def test_venue_regimes_keep_price_witnesses_in_sol_usdt():
    from cryptorisk.technical.binance_vision import ENDPOINT

    path = tuple(
        replace(
            p,
            witness=replace(
                p.witness,
                dataset=VENUE_DATASET,
                permission=VENUE_SCOPE,
                source=ENDPOINT,
                methodology="binance-spot-daily-v1",
            ),
        )
        for p in (price(i, 100 + i % 21 + i // 13, code="sol") for i in range(250))
    )
    scope = research(allowed=frozenset({VENUE_SCOPE}))
    day = path[-1].end
    _, scores, regimes = next(phase09_rows(scope, "SOL", (day,), window=90, venue=path))
    risk = next(s for s in scores if s.definition.code == "IDX-01")
    assert risk.value is not None
    assert {w.dataset for i in risk.inputs if i.evidence for w in i.evidence.feature.witnesses} == {
        VENUE_DATASET
    }
    assert len(regimes) == 12
    assert next(s for s in scores if s.definition.code == "IDX-10").value is None


def test_utc_equivalence_and_matured_outcomes_are_append_only(tmp_path):
    path = tmp_path / "research.sqlite"
    decision = START + 5 * DAY
    event = Abstention(
        "BTC",
        1,
        decision,
        decision,
        None,
        (),
        "fixture-v2",
        instrument=SPECS["btc"].dataset,
        permissions=(PERMISSION,),
        fee_bps=D(0),
    )
    local = decision.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert record_abstention(path, event)
    assert not record_abstention(path, replace(event, decision=local, collected=local))
    scope = research(archive(100))
    premature = replace(scope, cutoff=Cutoff(decision + DAY, NOW, Basis.LATEST))
    with pytest.raises(ValueError, match="elapsed horizon"):
        settle_abstention(path, event, premature)
    with pytest.raises(ValueError, match="original permissions"):
        settle_abstention(path, event, replace(scope, permissions=frozenset()))
    assert settle_abstention(path, event, scope)
    assert not settle_abstention(path, event, scope)
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(path)) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM predictive_outcomes")


def test_anomaly_missing_calibration_and_dependent_events_do_not_create_false_labels():
    path = tuple(price(i, 100 + i) for i in range(40))
    observations = tuple(
        Measurement(p.end, D(i % 7) if i != 35 else D(1000), (p.witness,))
        for i, p in enumerate(path)
    )
    cutoff = Cutoff(NOW, NOW, Basis.LATEST)
    rows = detect(observations, path[30].end, path[-1].end, cutoff, {PERMISSION}, window=30)
    assert rows[5].state == "alert" and len(rows[5].witnesses) == 31
    gaps = detect(
        observations[:20] + observations[21:],
        path[30].end,
        path[-1].end,
        cutoff,
        {PERMISSION},
        window=30,
    )
    assert all(r.state == "insufficient contiguous calibration" for r in gaps)

    def event(key, family, day):
        return Event(
            key, family, "test fixture", day, NOW, "UTC", "https://example.org", key, "a" * 64, ""
        )

    first = event("a", "x", path[34].end)
    result = assess_families(
        (first, event("b", "x", path[35].end), event("c", "y", path[35].end)), rows, cutoff
    )
    assert (
        result.independent_families,
        result.assessable_families,
        result.alerted_families,
        result.unlabelled_alerts,
    ) == (1, 1, 1, 0)
    with pytest.raises(ValueError, match="Duplicate event"):
        assess_families((first, first), rows, cutoff)


def test_hourly_batch_preserves_exact_missing_hours_and_rejects_duplicates():
    planned = batch_plan(
        "binance-vision", ("BTC", "SOL"), ("spot hourly", "spot daily"), "2026-11", "2026-11"
    )
    assert len(planned) == 4
    item = planned[2]
    assert item.url.endswith("/SOLUSDT/1h/SOLUSDT-1h-2026-11.zip")
    ms = int(datetime(2026, 11, 1, tzinfo=UTC).timestamp()) * 1_000_000
    data = BytesIO()
    with ZipFile(data, "w") as handle:
        handle.writestr(
            item.filename.removesuffix(".zip") + ".csv",
            f"{ms},100,130,90,110,10,{ms + 3_600_000_000 - 1},1000,3,6,600,0\n",
        )
    raw = data.getvalue()
    checksum = f"{sha256(raw).hexdigest()}  {item.filename}".encode()
    first, last, count, missing = validate(item, raw, NOW, checksum)
    assert (first, last, count, len(missing)) == (
        date(2026, 11, 1).isoformat(),
        date(2026, 11, 30).isoformat(),
        1,
        719,
    )
    assert missing[0] == "2026-11-01T01:00:00+00:00"
    with pytest.raises(ValueError, match="unique"):
        batch_plan("coin-metrics", ("BTC", "BTC"), ("community",))


def test_recorded_replay_recovers_earlier_prices_before_late_archive_correction():
    from cryptorisk.onchain.sources import read_archive as read_chain

    def make(rows, receipt):
        raw = ["time,PriceUSD"]
        raw.extend(f"{(START + n * DAY).date()},{100 + n}" for n in rows)
        return read_chain("\n".join(raw).encode(), "btc", receipt, permitted=True, partial=True)

    original = make(range(75), START + 75 * DAY)
    subsequent = make(range(75, 100), NOW)
    scope = research(original, subsequent, mode=Basis.RECORDED)
    spec = Protocol("BTC", START + 73 * DAY, START + 95 * DAY, 3, D(0))
    panel = build_decision_panel(scope, spec, window=90)
    assert len(panel.sample.examples) == 1
    example = panel.sample.examples[0]
    assert example.feature.decision == START + 75 * DAY
    assert example.label.entry == START + 76 * DAY
    assert all(f.available <= example.feature.decision for f in panel.features[0])
    assert "macro_release" in panel.missing_at(panel.features[0])
