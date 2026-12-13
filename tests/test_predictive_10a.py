"""Adversarial cases for the reviewed Phase 10 defects."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256

import pytest
from test_predictive import NOW, START, archive, price, research

from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.onchain.contracts import DAY
from cryptorisk.predictive.ablation import risk_coverage
from cryptorisk.predictive.history import (
    VENUE_DATASET,
    VENUE_SCOPE,
    Example,
    assemble_venue,
    features,
    label,
)
from cryptorisk.predictive.records import capture_abstention, settle_abstention
from cryptorisk.technical.binance_vision import ENDPOINT


def venue_price(offset, amount=100, *, receipt=None, public=None):
    end = START + offset * DAY
    p = price(offset, amount, code="sol", received=receipt or end, public=public)
    return replace(
        p,
        witness=replace(
            p.witness,
            dataset=VENUE_DATASET,
            source=ENDPOINT,
            permission=VENUE_SCOPE,
            methodology="binance-spot-daily-v1",
            revision=sha256(repr((offset, amount, receipt, public)).encode()).hexdigest(),
        ),
    )


def test_recorded_sol_replay_cannot_see_later_received_correction():
    data = tuple(venue_price(i) for i in range(48))
    corrected = venue_price(30, 125, receipt=START + 35 * DAY)
    sample = assemble_venue(
        (*data, corrected),
        Cutoff(NOW, NOW, Basis.RECORDED),
        {VENUE_SCOPE},
        START + 30 * DAY,
        START + 45 * DAY,
        horizon=1,
        fee_bps=D(0),
    )
    earlier = sample.examples[0].feature
    assert earlier.decision == START + 30 * DAY
    assert earlier.receipt_bound == earlier.decision
    assert earlier.inputs[-1] == data[30].witness
    assert sample.examples[5].feature.inputs[-6] == corrected.witness
    public = assemble_venue(
        data,
        Cutoff(NOW, NOW, Basis.PUBLIC),
        {VENUE_SCOPE},
        START + 30 * DAY,
        START + 45 * DAY,
        horizon=1,
        fee_bps=D(0),
    )
    assert public.examples == ()


def test_sol_prospective_journal_matures_without_usd_substitution(tmp_path):
    scope = research(allowed=frozenset({VENUE_SCOPE}))
    data = tuple(venue_price(i, 100 + i) for i in range(12))
    path = tmp_path / "journal.sqlite"
    event = capture_abstention(path, "SOL", 1, scope, venue=data, clock=lambda: START + 5 * DAY)
    assert event.instrument == VENUE_DATASET
    assert event.evidence[-1] == data[5].witness.revision
    with pytest.raises(ValueError, match="outcome path"):
        settle_abstention(path, event, scope)
    assert settle_abstention(path, event, scope, venue=data)
    assert not settle_abstention(path, event, scope, venue=data)


def test_a_profitable_trade_can_have_deep_daily_equity_drawdown():
    cutoff = Cutoff(NOW, NOW, Basis.LATEST)
    scope = research(archive(60))
    history = {p.end: p for p in (price(i, 100) for i in range(31))}
    stamp = START + 30 * DAY
    for i, amount in enumerate((100, 50, 110), 31):
        p = price(i, amount)
        history[p.end] = p
    row = features("BTC", stamp, history, cutoff, scope.permissions)
    p = price(34, 110)
    history[p.end] = p
    outcome = label(history, stamp, 3, D(0), NOW)
    report = risk_coverage((Example(row, outcome),), (0.8,), (True,), 0.1)
    assert report.net == pytest.approx(0.1)
    assert report.drawdown == pytest.approx(0.5)


def test_public_and_recorded_clocks_have_different_receipt_bounds():
    from cryptorisk.predictive.history import decision_cutoff

    stamp = datetime(2022, 1, 1, tzinfo=UTC)
    assert decision_cutoff(Cutoff(NOW, NOW, Basis.PUBLIC), stamp).recorded == NOW
    assert decision_cutoff(Cutoff(NOW, NOW, Basis.RECORDED), stamp).recorded == stamp
    assert decision_cutoff(Cutoff(NOW, NOW, Basis.LATEST), stamp).recorded == NOW


def test_validation_selection_does_not_depend_on_future_feature_coverage():
    from cryptorisk.predictive.ablation import validation_families
    from cryptorisk.predictive.history import assemble
    from cryptorisk.predictive.panels import Feature, Panel

    begin = datetime(2021, 10, 1, tzinfo=UTC)
    scope = research(archive(900, first=begin))
    sample = assemble(scope, "BTC", begin, begin + 895 * DAY, horizon=1, fee_bps=D(0))
    rows = tuple(
        (Feature("macro", "real_yield", D(1), "percent", row.feature.decision, row.feature.inputs),)
        for row in sample.examples
    )
    panel = Panel(sample, rows, families=("macro",))
    cutoff = datetime(2024, 1, 1, tzinfo=UTC)
    missing_test = replace(
        panel,
        features=tuple(
            f if row.feature.decision < cutoff else ()
            for f, row in zip(rows, sample.examples, strict=True)
        ),
    )
    assert validation_families(panel) == validation_families(missing_test) == ("macro",)


def test_familywise_adjustment_keeps_unscored_hypotheses_in_budget():
    from cryptorisk.predictive.ablation import adjust_familywise

    first, second, absent = adjust_familywise((0.01, 0.03, None), budget=6)
    assert (first, second) == pytest.approx((0.06, 0.18))
    assert absent is None


def test_regime_audit_preserves_missing_and_suppresses_thin_cells():
    from cryptorisk.predictive.ablation import regime_audit

    results = regime_audit(((("Recovery", "Supported"),), ()), (1, 0), (0.7, 0.3), (0.6, 0.4))
    recovered = next(
        row for row in results if row.regime == "Recovery" and row.state == "Supported"
    )
    missing = next(
        row for row in results if row.regime == "Recovery" and row.state == "Insufficient evidence"
    )
    assert recovered.count == missing.count == 1
    assert recovered.brier is None and missing.brier is None


def test_acquisition_pauses_recovers_and_retries_incomplete_file(tmp_path):
    from threading import Event

    import httpx
    from test_predictive_remediation import ByteStream

    from cryptorisk.predictive.acquisition import acquire, batch_plan

    todo = batch_plan("coin-metrics", ("BTC", "ETH"), ("community",))
    calls = []
    operator_pause = Event()
    now = NOW

    def advance(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    def response(req):
        calls.append(req.url.path)
        day = "2009-01-03" if req.url.path.endswith("btc.csv") else "2015-07-30"
        body = f"time,PriceUSD\n{day},100\n".encode()
        return httpx.Response(200, stream=ByteStream(body, interrupted=len(calls) == 1))

    def report(name, state):
        if name == "btc.csv" and state == "Downloaded and validated":
            operator_pause.set()

    opts = dict(
        authorization="coin-metrics",
        transport=httpx.MockTransport(response),
        clock=lambda: now,
        pace=advance,
        retries=1,
    )
    first = acquire(todo, tmp_path, paused=operator_pause.is_set, progress=report, **opts)
    assert first[0][1] == "Downloaded and validated" and "paused" in first[1][1]
    assert calls == ["/coinmetrics/data/master/csv/btc.csv"] * 2
    second = acquire(todo, tmp_path, **opts)
    assert tuple(x[1] for x in second) == ("Verified existing file", "Downloaded and validated")
    assert len(calls) == 3


def test_local_alfred_revalidates_production_import_without_saving_key(tmp_path):
    import json
    from io import BytesIO

    from cryptorisk.predictive.acquisition import acquire, batch_plan, load_saved

    secret = "7" * 32
    items = batch_plan("alfred", ("UNRATE",), ("vintages",))
    rows = {
        "realtime_start": "1776-07-04",
        "realtime_end": "9999-12-31",
        "units": "lin",
        "output_type": 1,
        "offset": 0,
        "count": 1,
        "observations": [
            {
                "date": "2020-02-01",
                "value": "3.5",
                "realtime_start": "2020-03-06",
                "realtime_end": "9999-12-31",
            }
        ],
    }

    class Opener:
        def open(self, request, timeout):
            assert secret in request.full_url
            assert timeout <= 20
            response = BytesIO(json.dumps(rows).encode())
            response.headers = {}
            return response

    result = acquire(
        items,
        tmp_path,
        authorization="alfred",
        alfred_key=secret,
        alfred_opener=Opener(),
        clock=lambda: NOW,
        pace=lambda _: None,
    )
    assert result[0][1] == "Downloaded and validated"
    record, dataset = load_saved(tmp_path, items[0], authorization="alfred")
    assert dataset.rows[0].value == D("3.5")
    assert dataset.rows[0].public_at > datetime(2020, 3, 6, tzinfo=UTC)
    assert record["downloaded"] == NOW.isoformat()
    assert all(secret not in p.read_text() for p in tmp_path.rglob("*.json"))
    with pytest.raises(ValueError, match="Separate approval"):
        load_saved(tmp_path, items[0], authorization="binance-vision")
