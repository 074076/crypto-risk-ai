"""Bounded archive admission and source permissions under real parser contracts."""

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from cryptorisk.participation.archive_store import store
from cryptorisk.participation.collection import ResearchCollection
from cryptorisk.predictive.acquisition import admit_payload, request
from cryptorisk.predictive.automatic import Receipt, discovery
from cryptorisk.predictive.public_scope import (
    AUTO_ADMISSIONS,
    AUTO_PERMISSIONS,
    Admissions,
    derivatives,
)
from cryptorisk.predictive.source_permissions import Use, allows

ITEM = request("binance-vision", "BTC", "funding", "2024-01")
WHEN = datetime(2024, 2, 2, tzinfo=UTC)


def archive(rate):
    data = BytesIO()
    with ZipFile(data, "w") as zipped:
        zipped.writestr(
            ITEM.filename.removesuffix(".zip") + ".csv",
            f"calc_time,funding_interval_hours,last_funding_rate\n1704067200000,8,{rate}\n",
        )
    body = data.getvalue()
    check = f"{sha256(body).hexdigest()}  {ITEM.filename}\n".encode()
    return body, check


def put(root, rate, received):
    raw, check = archive(rate)
    return store(root, ITEM, admit_payload(ITEM, raw, received, check), raw, check)


def test_disk_partition_retains_old_asof_revision_and_scope(tmp_path):
    first = put(tmp_path, ".001", WHEN)
    latest = put(tmp_path, ".002", WHEN + timedelta(days=1))
    # Simulate re-opening after the cache points to the latest receipt only.
    state = {
        AUTO_ADMISSIONS: Admissions().admit(
            Receipt(ITEM, "verified", data=latest), {ITEM.provider}, WHEN + timedelta(days=2)
        ),
        AUTO_PERMISSIONS: {ITEM.provider},
    }

    def view(at):
        return derivatives(state).view("BTC", at, permitted=True, start=first.start, end=first.end)[
            0
        ]

    assert tuple(row.value for row in view(WHEN)) == (Decimal(".001"),)
    assert tuple(row.value for row in view(WHEN + timedelta(days=1))) == (Decimal(".002"),)
    assert view(WHEN - timedelta(seconds=1)) == ()
    state[AUTO_PERMISSIONS] = set()
    assert view(WHEN + timedelta(days=1)) == ()


def test_partition_rejects_same_receipt_conflict_and_detects_corruption(tmp_path):
    p = put(tmp_path, ".001", WHEN)
    assert put(tmp_path, ".001", WHEN) == p
    with pytest.raises(ValueError, match="Conflicting publisher archive"):
        put(tmp_path, ".002", WHEN)
    with closing(sqlite3.connect(p.path)) as db, db:
        db.execute("UPDATE archive SET body=?", (b"modified",))
    with pytest.raises(ValueError, match="missing or changed"):
        p.load()
    assert ResearchCollection(partitions=(p,)).view("BTC", WHEN, permitted=False) == ((), ())


def test_usage_scope_does_not_grant_training_processing_or_public_use():
    assert allows("alternative-me", Use.ACQUIRE, Use.RESEARCH)
    assert allows("binance-vision", Use.STORE, Use.DERIVE)
    for use in (Use.TRAIN, Use.AI, Use.RAW_SHARE, Use.DERIVED_SHARE, Use.DISPLAY, Use.COMMERCIAL):
        assert not allows("binance-vision", use)
    assert not allows("kraken", Use.ACQUIRE)
    assert not allows("unregistered RPC", Use.RESEARCH)


def test_backfill_has_distinct_closed_months_and_adjacent_native_oi_dates():
    plans = discovery(date(2026, 12, 13))
    lane = plans[-1]
    assert len(lane) == len(set(lane))
    assert not set(lane) & set(plans[2])
    assert ITEM in lane
    assert request("binance-vision", "BTC", "positioning", "2026-12-10") in lane
    assert request("binance-vision", "BTC", "positioning", "2026-12-11") in lane
    assert all(item.asset in {"BTC", "ETH"} for item in lane)


def test_funding_feature_spans_native_archive_boundary(tmp_path):
    from dataclasses import replace

    from cryptorisk.participation.contracts import Clock, Observation
    from cryptorisk.participation.features import construct

    left = put(tmp_path, ".001", WHEN).load()
    old = left.rows[0]
    end = datetime(2024, 2, 1, tzinfo=UTC)
    next_source = request("binance-vision", "BTC", "funding", "2024-02").url
    receipts = (
        old.clock.receipt,
        old.clock.receipt,
        replace(old.clock.receipt, source=next_source),
    )
    rows = tuple(
        Observation(
            old.metric,
            old.instrument,
            Clock(end - timedelta(hours=8 * distance), receipt, str(distance)),
            Decimal(".001"),
            old.unit,
            timedelta(hours=8),
        )
        for distance, receipt in zip((2, 1, 0), receipts, strict=True)
    )
    facts = construct(rows, asset="BTC", end=end, interval=timedelta(days=1), cutoff=WHEN)
    funding = next(item for item in facts.facts if item.metric == "daily funding")
    assert funding.value == Decimal(".003")
    assert len(funding.revisions) == 3


def test_sentiment_reconciliation_retains_first_receipt_and_records_revision():
    from dataclasses import replace

    from cryptorisk.behaviour.sentiment import History, Reading, reconcile_history

    first = Reading(WHEN.date(), 20, "Extreme Fear", WHEN, WHEN, "earliest")
    second = replace(
        first,
        day=(WHEN + timedelta(days=1)).date(),
        provider_at=WHEN + timedelta(days=1),
        retrieved_at=WHEN + timedelta(days=1),
        revision="second",
    )
    original = History((first, second), second.retrieved_at, "1" * 64, (), ())
    next_time = WHEN + timedelta(days=2)
    revised = replace(second, value=21, retrieved_at=next_time, revision="correction")
    current = replace(
        original,
        readings=(replace(first, retrieved_at=next_time), revised),
        retrieved_at=next_time,
        digest="2" * 64,
    )
    result = reconcile_history(original, current)
    assert result.readings == (first, revised)
    assert result.revised_days == (second.day,)
    with pytest.raises(ValueError, match="matching provenance"):
        reconcile_history(replace(original, acquisition="imported"), current)


def test_multi_asset_positioning_reports_native_funding_and_unapproved_sol(tmp_path):
    from test_intelligence import research

    from cryptorisk.intelligence.briefing import build_report
    from cryptorisk.intelligence.integrations import DERIVATIVE_PERMISSION
    from cryptorisk.intelligence.universe import Basis, Cutoff

    scope = research(cutoff=Cutoff(WHEN, WHEN, Basis.LATEST), permissions={DERIVATIVE_PERMISSION})
    report = build_report(scope, "Compare BTC, ETH and SOL positioning and risk", "BTC", WHEN)
    assert report.question.assets == ("BTC", "ETH", "SOL")
    assert "SOL has no verified native USD-M derivatives research contract" in report.export()
    assert "BTC settled daily funding missing" in report.export()
    assert "ETH settled daily funding missing" in report.export()
    assert not report.evidence
