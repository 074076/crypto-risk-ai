"""Independent Phase 10 fixtures including adversarial information boundaries."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from cryptorisk.intelligence.research import Research
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness
from cryptorisk.onchain.contracts import DAY, PERMISSION
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.onchain.sources import SPECS, read_archive
from cryptorisk.predictive.backtest import Costs, deployment_cohort, fill, simulate
from cryptorisk.predictive.evaluate import (
    Classification,
    classification,
    fit_experiment,
    probability_metrics,
    release_packet,
    split,
)
from cryptorisk.predictive.events import EVENT_SCOPE, anomalies, events, incident_matches, study
from cryptorisk.predictive.history import (
    TRAIN_SCOPE,
    VENUE_DATASET,
    VENUE_SCOPE,
    Price,
    assemble,
    assemble_venue,
    checked_index,
    features,
    freeze_phase09,
    label,
)
from cryptorisk.quant.analytics import drawdown

START = datetime(2020, 1, 1, tzinfo=UTC)
NOW = datetime(2026, 12, 12, tzinfo=UTC)
MASK = frozenset({PERMISSION, TRAIN_SCOPE})


def price(offset, amount, *, code="btc", received=NOW, public=None):
    source = SPECS[code]
    end = START + offset * DAY
    return Price(
        end,
        D(amount),
        Witness(
            source.dataset,
            source.url,
            f"{code}-{offset}-{amount}",
            end,
            received,
            public,
            PERMISSION,
            "fixture-only",
            "a" * 64,
        ),
    )


def archive(days, *, first=START, code="btc", gap=None, revision=None):
    basis = datetime(2026, 12, 1, tzinfo=UTC)
    raw = ["time,SplyCur,PriceUSD"]
    for day in range(days):
        if day != gap:
            raw.append(
                f"{(first + day * DAY).date()},1000,{100 + day // 40 + (day * 11) % 31 + (500 if revision == day else 0)}"
            )
    return read_archive("\n".join(raw).encode(), code, basis, permitted=True, partial=True)


def research(*sources, mode=Basis.LATEST, allowed=MASK, at=NOW):
    result = ResearchCollection()
    for source in sources:
        result = result.add(source, permitted=True)
    return Research(result, allowed, Cutoff(at, NOW, mode))


def test_independent_finance_reference_fixtures():
    prices = (price(0, 100), price(1, 100), price(2, 110))
    outcome = label(checked_index(prices), START, 1, D(0), NOW)
    assert outcome.gross == outcome.net == D(".1")
    cost = Costs(D(10))
    cash, size, charge = fill(D(10000), D(0), D(50), D(100), cost)
    assert (cash, size, charge) == (D(4995), D(50), D(5))
    cash, size, charge = fill(cash, size, D(-50), D(110), cost)
    assert (cash, size, charge) == (D("10489.5"), D(0), D("5.50"))
    assert cash / D(10000) - 1 == D(".04895")
    assert drawdown(tuple(map(D, (100, 120, 90, 108, 130)))).maximum == D(".25")
    with pytest.raises(ValueError, match="negative cash"):
        fill(D(10000), D(0), D(101), D(100), cost)
    with pytest.raises(ValueError, match="short"):
        fill(D(10000), D(0), D(-1), D(100), cost)


def test_independent_classification_calibration_and_abstention():
    r = Classification(40, 10, 30, 20, 100)
    assert (
        r.accuracy,
        r.precision,
        r.recall,
        r.specificity,
        r.fpr,
        r.balanced,
        r.f1,
    ) == pytest.approx((0.7, 0.8, 2 / 3, 0.75, 0.25, 17 / 24, 8 / 11))
    y = [1, 0, 1, 0]
    brier, loss, bins = probability_metrics(y, [0.8, 0.3, 0.6, 0.1])
    assert brier == pytest.approx(0.075)
    assert loss > 0 and sum(b.count for b in bins) == 4
    s = classification([1] * 100, [1] * 30 + [0] * 10 + [None] * 60)
    assert (s.accuracy, s.coverage, s.abstention) == pytest.approx((0.75, 0.4, 0.6))
    with pytest.raises(ValueError, match="Malformed"):
        probability_metrics(y, [0.8, 0.3, 0.6, float("nan")])


def test_authentication_prefix_invariance_and_late_release():
    initial = archive(160)
    extra = archive(161, revision=160)
    early = research(initial)
    with_future = research(extra)
    end = START + 90 * DAY
    a = assemble(early, "BTC", START, end, horizon=7, fee_bps=D(20))
    b = assemble(with_future, "BTC", START, end, horizon=7, fee_bps=D(20))
    # Reacquired complete archives carry new raw fingerprints. Numeric features/outcomes
    # remain invariant, but independently revised source evidence must remain distinguishable.
    assert [e.feature.values for e in a.examples] == [e.feature.values for e in b.examples]
    index = checked_index(tuple(price(k, 100 + k) for k in range(65)))
    fixed = features("BTC", end - 50 * DAY, index, early.cutoff, MASK)
    later = dict(index)
    new = price(65, 1_000_000)
    later[new.end] = new
    assert fixed == features("BTC", end - 50 * DAY, later, early.cutoff, MASK)
    for mode in (Basis.PUBLIC, Basis.RECORDED):
        strict = assemble(research(initial, mode=mode), "BTC", START, end, horizon=7, fee_bps=D(20))
        assert strict.examples == ()
    after = freeze_phase09(early, early.snapshot("BTC", end, 90))
    with pytest.raises(ValueError, match="reconstruct"):
        freeze_phase09(early, replace(after, instrument="forged"))
    denied = assemble(
        research(initial, allowed=frozenset()), "BTC", START, end, horizon=7, fee_bps=D(20)
    )
    assert denied.examples == () and denied.marks == 0


def test_next_close_costs_gaps_benchmark_and_cash_reconciliation():
    prices = tuple(price(k, v) for k, v in enumerate((100, 110, 121, 99)))
    result = simulate(prices, "Immediate", D(10000), Costs(D(0)))
    assert result.fills[0].price == D(110) and result.fills[0].end == START + DAY
    assert result.fills[0].decision == START
    assert result.terminal == pytest.approx(D(9000))
    assert result.drawdown == pytest.approx(D(2) / 11)
    assert simulate(prices, "Cash", D(10000), Costs(D(10))).terminal == D(10000)
    assert all(
        f.cash >= 0 and f.units >= 0
        for f in simulate(prices, "Immediate", D(10000), Costs(D(20))).fills
    )
    with pytest.raises(ValueError, match="complete"):
        simulate((prices[0], prices[2], prices[3]), "Immediate", D(10000), Costs(D(0)))
    with pytest.raises(ValueError, match="splice"):
        checked_index((prices[0], price(1, 110, code="eth")))


def test_staged_deployment_has_same_initial_capital_and_disjoint_episodes():
    px = tuple(price(i, 100 + i % 7) for i in range(370))
    results = deployment_cohort(px, D(10000), Costs(D(20)), days=180)
    assert len(results) == 2
    assert all(r.initial == D(10000) and r.fills[-1].cash >= 0 for ep in results for r in ep[:3])
    assert results[0][0].nav[-1][0] == results[1][0].nav[0][0]
    assert len(results[0][1].fills) == 12 and len(results[0][2].fills) == 4


def test_purge_excludes_intersecting_label_and_embargo_and_completeness():
    source = research(archive(400))
    rows = assemble(source, "BTC", START, START + 399 * DAY, horizon=7, fee_bps=D(20)).examples
    cut = START + 240 * DAY
    result = split(rows, cut, START + 367 * DAY, embargo=3)
    assert result.purged == 11
    assert result.train[-1].label.exit < cut - 3 * DAY
    assert all(
        a.label.exit <= b.label.entry
        for a, b in zip(result.evaluation, result.evaluation[1:], strict=False)
    )
    hole = checked_index(tuple(price(i, 100 + i) for i in range(12) if i != 4))
    assert label(hole, START, 7, D(0), NOW) is None
    assert (
        label(
            checked_index(tuple(price(i, 100 + i) for i in range(12))),
            START,
            7,
            D(0),
            START + 6 * DAY,
        )
        is None
    )


def test_calibration_no_test_fitting_and_holdout_applies_separate_asset_gate():
    begin = datetime(2015, 12, 1, tzinfo=UTC)
    source = research(archive(3600, first=begin))
    sample = assemble(
        source,
        "BTC",
        datetime(2016, 1, 1, tzinfo=UTC),
        begin + 3599 * DAY,
        horizon=7,
        fee_bps=D(20),
    )
    result = fit_experiment(sample)
    assert result.holdout >= 20 and len(result.folds) == 3
    assert len({r.name for r in result.rows}) >= 9
    assert all(r.brier >= 0 for r in result.rows)
    updated = tuple(
        replace(e, label=replace(e.label, net=-e.label.net))
        if e.feature.decision.year >= 2024
        else e
        for e in sample.examples
    )
    adversarial = fit_experiment(replace(sample, examples=updated))
    assert (result.selected, result.model, result.platt, result.validation_scores) == (
        adversarial.selected,
        adversarial.model,
        adversarial.platt,
        adversarial.validation_scores,
    )
    assert result.rows != adversarial.rows
    assert release_packet("BTC", 7, result, sample.permissions).probability is None
    assert release_packet("ETH", 7, result, sample.permissions).experiment is None
    assert not release_packet("BTC", 7, result, frozenset()).experiment
    with pytest.raises(ValueError, match="experimental fitting"):
        fit_experiment(replace(sample, permissions=frozenset()))


def test_sol_venue_comparator_never_mixes_or_promotes_currency():
    from cryptorisk.technical.binance_vision import ENDPOINT

    legitimate = tuple(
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
        for p in (price(i, 100 + i) for i in range(123))
    )
    scope = frozenset({VENUE_SCOPE, TRAIN_SCOPE})
    with pytest.raises(ValueError, match="explicit"):
        assemble_venue(
            legitimate,
            Cutoff(NOW, NOW, Basis.LATEST),
            frozenset(),
            START,
            legitimate[-1].end,
            horizon=7,
            fee_bps=D(20),
        )
    result = assemble_venue(
        legitimate,
        Cutoff(NOW, NOW, Basis.LATEST),
        scope,
        START,
        legitimate[-1].end,
        horizon=7,
        fee_bps=D(20),
    )
    assert result.instrument == VENUE_DATASET and result.asset == "SOL" and result.examples
    assert fit_experiment(result).selected is None
    with pytest.raises(ValueError, match="splice"):
        assemble_venue(
            (*legitimate[:-1], price(122, 222)),
            Cutoff(NOW, NOW, Basis.LATEST),
            scope,
            START,
            legitimate[-1].end,
            horizon=7,
            fee_bps=D(20),
        )


def test_event_family_correction_and_anomaly_selection_stay_asof():
    from cryptorisk.crisis.catalogue import MILESTONES, Revision

    sig = MILESTONES[0]
    pub = sig.milestone.public
    viewed = Cutoff(pub + DAY, sig.receipt.acquired + 2 * DAY, Basis.PUBLIC)
    receipt = replace(sig.receipt, acquired=sig.receipt.acquired + DAY)
    updated = replace(
        sig.milestone, description="Later investigation", published=pub + 10 * DAY, witness=receipt
    )
    revised = Revision(sig.key, receipt, updated)
    original = events(viewed, {EVENT_SCOPE}, source=(sig, revised))
    assert len(original) == 1 and original[0].revision == sig.milestone.version
    assert not events(viewed, frozenset(), source=(sig, revised))
    assert not events(
        Cutoff(pub + DAY, sig.receipt.acquired + DAY, Basis.RECORDED), {EVENT_SCOPE}, source=(sig,)
    )

    decision = pub.replace(hour=0, minute=0, second=0, microsecond=0)
    when = (decision - START).days
    marks = tuple(price(i, 100 + i % 8) for i in range(when - 150, when + 15))
    impact = study(original[0], "BTC", marks, (), Cutoff(NOW + DAY, NOW + DAY, Basis.LATEST))
    assert impact.outcome.entry > pub and impact.controls >= 5
    assert impact.relative is None
    spikes = tuple(price(i, 100 + i % 8 if i != 150 else 300) for i in range(170))
    alerts = anomalies(spikes, window=30, threshold=D(4))
    assert any(a.end == START + timedelta(days=150) for a in alerts)
    assert alerts == tuple(
        a
        for a in anomalies((*spikes, price(170, 500)), window=30, threshold=D(4))
        if a.end < START + 170 * DAY
    )
    assert incident_matches((original[0], original[0]), alerts)[:2] == (1, 0)


def test_calibration_block_interval_requires_sample_and_is_reproducible():
    from cryptorisk.predictive.evaluate import paired_block_interval

    assert paired_block_interval([0.01] * 39) is None
    assert paired_block_interval([0.01] * 80) == pytest.approx((0.01, 0.01))
    noisy = [0.02, -0.03, -0.01, 0.05] * 25
    assert paired_block_interval(noisy) == paired_block_interval(noisy)
    with pytest.raises(ValueError, match="Invalid"):
        paired_block_interval([float("inf")] * 40)


def test_venue_scope_denial_requires_no_network(tmp_path):
    from cryptorisk.predictive.venue import sol_daily

    with pytest.raises(ValueError, match="Enable"):
        sol_daily(tmp_path, frozenset(), transport=object())


def test_incident_similarity_thin_family_sample_withholds_analogs():
    from cryptorisk.predictive.events import Event, Impact, similar_incidents

    label_result = label(
        checked_index(tuple(price(i, 100 + i) for i in range(9))), START, 7, D(0), NOW
    )
    original = Event(
        "m",
        "one",
        "operational",
        START,
        NOW,
        "published UTC",
        "https://example.invalid",
        "x",
        "a" * 64,
        "fixture",
    )
    query = Impact(
        replace(original, identity="latest", family="new", public=START + 90 * DAY),
        "BTC",
        label_result,
        None,
        None,
        None,
        0,
        (D(0), D(".5")),
    )
    items = tuple(
        Impact(
            replace(original, identity=str(i), family=f"family-{i // 2}"),
            "BTC",
            label_result,
            None,
            None,
            None,
            0,
            (D(i) / 100, D(".5")),
        )
        for i in range(10)
    )
    assert similar_incidents(query, items[:8]) == ()
    eligible = similar_incidents(query, items)
    assert len(eligible) == 5 and len({x.family for x in eligible}) == 5
    assert eligible[0].identity == "0" and eligible[-1].distance == D(".8")
