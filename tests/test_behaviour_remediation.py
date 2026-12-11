"""Independent checks for Phase 04 observation and release contracts."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import isfinite

import pytest

from cryptorisk.behaviour.dashboard import demonstration
from cryptorisk.behaviour.descriptive import episodes
from cryptorisk.behaviour.evidence import (
    CYCLE,
    REGISTRY,
    Features,
    classify,
    coefficient,
    feature_events,
    feature_history,
)
from cryptorisk.behaviour.sentiment import DAY, MAX_BYTES, decode_response
from cryptorisk.behaviour.study import (
    DEFAULT_COHORTS,
    HORIZONS,
    Cohort,
    Exclusion,
    Outcome,
    Prices,
    assess,
    bootstrap,
    designated_entry,
    nonoverlapping,
    report,
    summarize,
)
from cryptorisk.live import HISTORY_IDS, reference_dataset
from cryptorisk.models import Origin


def observed_demo():
    history, prices = demonstration()
    series = []
    for source, asset_id in zip((prices.btc, prices.eth), HISTORY_IDS, strict=True):
        identity = reference_dataset(asset_id)
        scope = replace(
            source.scope,
            provider=identity.provider,
            venue=identity.instrument.venue,
            instrument=identity.instrument.instrument_id,
            dataset=identity.dataset_id,
            volume_unit="USD reported volume",
            origin=Origin.OBSERVED,
            price_basis="aggregate reference",
            retrospective=True,
        )
        series.append(replace(source, scope=scope))
    observed = replace(
        history,
        readings=tuple(replace(row, origin="observed") for row in history.readings),
        provider="alternative.me",
        acquisition="direct",
    )
    return observed, Prices(*series)


@pytest.mark.parametrize(
    "field,value",
    [
        ("dataset", "unregistered:BTC"),
        ("instrument", "fake:BTC"),
        ("volume_unit", "BTC"),
        ("price_basis", "daily exchange mark"),
        ("retrospective", False),
        ("permitted", False),
    ],
)
def test_c3_reference_identity_and_permissions_cannot_be_bypassed(field, value):
    _, prices = observed_demo()
    source = replace(prices.btc, scope=replace(prices.btc.scope, **{field: value}))
    with pytest.raises(ValueError):
        Prices(source, prices.eth)


def test_c3_coverage_is_checked_at_construction_and_again_at_cutoff():
    history, prices = observed_demo()
    with pytest.raises(ValueError, match="365"):
        Prices(replace(prices.btc, bars=prices.btc.bars[:-1]), prices.eth)
    with pytest.raises(ValueError, match="365"):
        assess(history, prices, 7, prices.btc.cutoff - DAY)
    with pytest.raises(ValueError, match="unauthorized"):
        assess(replace(history, provider="unapproved source"), prices, 7, prices.btc.cutoff)
    with pytest.raises(ValueError, match="timezone"):
        prices.eligible_series(datetime(2025, 12, 15))


def test_official_file_uses_same_validation_and_never_becomes_recorded_data():
    history, prices = observed_demo()
    last = history.readings[60]
    payload = {
        "name": "Fear and Greed Index",
        "metadata": {"error": None},
        "data": [
            {
                "value": "23",
                "value_classification": "Fear",
                "timestamp": str(int(last.provider_at.timestamp())),
                "time_until_update": "999",
            }
        ],
    }
    raw = json.dumps(payload).encode()
    direct = decode_response(raw, prices.btc.cutoff)
    imported = decode_response(raw, prices.btc.cutoff, imported=True)
    assert imported.readings == direct.readings
    assert imported.digest == direct.digest
    assert direct.acquisition == "direct" and direct.seconds_to_update == 999
    assert imported.acquisition == "imported" and imported.seconds_to_update is None
    assert isinstance(assess(imported, prices, 7, prices.btc.cutoff).assessed[0], Outcome)
    with pytest.raises(ValueError, match="unauthorized"):
        assess(imported, prices, 7, prices.btc.cutoff, recorded=True)
    for invalid in (raw.replace(b'"23"', b'"101"'), b"[" * 1400, b"a" * (MAX_BYTES + 1)):
        with pytest.raises(ValueError):
            decode_response(invalid, prices.btc.cutoff, imported=True)


def test_delivered_count_includes_conflicts_and_duplicate_rows():
    _, prices = observed_demo()
    t = int(prices.btc.bars[130].end.timestamp())
    row = {"value": "23", "value_classification": "Fear", "timestamp": str(t)}
    conflict = dict(row, timestamp=str(t + 86400))
    raw = json.dumps(
        {
            "name": "Fear and Greed Index",
            "metadata": {"error": None},
            "data": [row, row, conflict, dict(conflict, value="24")],
        }
    ).encode()
    history = decode_response(raw, prices.btc.cutoff, imported=True)
    result = report(assess(history, prices, 7, prices.btc.cutoff), Cohort("All", "all"), "ETH")
    assert (result.delivered, result.duplicate_or_conflicting, result.candidates) == (4, 3, 1)


def _progressive_history(history):
    return replace(
        history,
        readings=tuple(
            replace(row, retrieved_at=row.provider_at + DAY) for row in history.readings[:-1]
        ),
    )


def test_cutoff_removes_late_inputs_before_recursion_and_restarts_warmup():
    history, pair = demonstration()
    history = _progressive_history(history)
    late, target = pair.btc.bars[75], pair.btc.bars[82]
    cutoff = target.end + DAY
    send = cutoff + DAY
    btc = replace(
        pair.btc,
        bars=(
            *pair.btc.bars[:75],
            replace(late, retrieved=send, available=send, refs=("btc-revision",)),
            *pair.btc.bars[76:],
        ),
    )
    eth_late = replace(pair.eth.bars[76], retrieved=send + DAY, refs=("eth-late",))
    eth = replace(pair.eth, bars=(*pair.eth.bars[:76], eth_late, *pair.eth.bars[77:]))
    corrected = Prices(btc, eth)
    original = {row.confirmed_at: row for row in feature_history(history, pair, cutoff)}
    early = {row.confirmed_at: row for row in feature_history(history, corrected, cutoff)}
    assert "BTC relative ATR" in dict(original[target.end].values)
    assert "BTC relative ATR" not in dict(early[target.end].values)
    assert late.end not in early
    assert early[pair.btc.bars[65].end] == original[pair.btc.bars[65].end]
    rebuilt = {row.confirmed_at: row for row in feature_history(history, corrected, send + DAY)}
    actual = rebuilt[target.end]
    assert actual.available_at == send + DAY
    assert {"price:eth-late", "price:btc-revision"} <= set(actual.input_revisions)
    assert actual.revision != early[target.end].revision
    assert "BTC relative ATR" in dict(actual.values)


def test_feature_conditioned_entry_uses_delayed_confirmation_and_receipt():
    history, prices = demonstration()
    history = _progressive_history(history)
    cutoff = prices.btc.cutoff
    features = feature_history(history, prices, cutoff)
    source = next(row for row in feature_events(features, "divergence", "BTC") if row.matched)
    feature = replace(
        source, confirmed_at=source.confirmed_at + DAY, available_at=source.confirmed_at + 3 * DAY
    )
    cohort = Cohort("Timed divergence", "divergence")
    for recorded, days in ((False, 3), (True, 5)):
        evaluation = assess(
            history,
            prices,
            7,
            cutoff,
            recorded=recorded,
            delay_days=1,
            feature_kind="divergence",
            features=(feature,),
        )
        result = report(evaluation, cohort, "BTC")
        (outcome,) = result.outcomes
        assert outcome.entry == source.confirmed_at + days * DAY
        assert outcome.exit == outcome.entry + 7 * DAY
        assert outcome.latest_input_receipt >= feature.available_at
        assert outcome.feature == feature
        assert result.candidates == result.benchmark_count == 1
    forged = replace(source, available_at=source.available_at - DAY)
    for old in (
        forged,
        replace(source, input_revisions=(*source.input_revisions, "price:retracted")),
    ):
        result = report(
            assess(history, prices, 7, cutoff, feature_kind="divergence", features=(old,)),
            cohort,
            "BTC",
        )
        assert result.candidates == 0
        assert result.unavailable_features > 0
    rows = tuple(
        replace(row, revision="new-sentiment-revision") if row.day == source.day else row
        for row in history.readings
    )
    revised = assess(
        replace(history, readings=rows),
        prices,
        7,
        cutoff,
        feature_kind="divergence",
        features=(source,),
    )
    assert not report(revised, cohort, "BTC").outcomes
    with pytest.raises(ValueError, match="timed feature"):
        report(assess(history, prices, 7, cutoff), cohort, "BTC")


@pytest.mark.parametrize("horizon", HORIZONS)
@pytest.mark.parametrize(("recorded", "delay"), [(False, 0), (False, 2), (True, 1)])
def test_delivered_candidate_exclusion_and_benchmark_counts_reconcile(horizon, recorded, delay):
    history, pair = demonstration()
    history = _progressive_history(history)
    adjusted = tuple(
        replace(row, published_at=row.provider_at + timedelta(hours=18)) if i % 3 == 0 else row
        for i, row in enumerate(history.readings)
    )
    btc = replace(pair.btc, bars=tuple(bar for i, bar in enumerate(pair.btc.bars) if i != 81))
    prices = Prices(btc, pair.eth)
    history = replace(history, readings=adjusted)
    evaluated = assess(
        history, prices, horizon, pair.btc.cutoff, delay_days=delay, recorded=recorded
    )
    result = report(evaluated, Cohort("All", "all"), "BTC")
    assert result.candidates == len(result.outcomes) + sum(n for _, n in result.exclusions)
    assert (
        result.delivered == result.candidates + result.outside_window + result.unavailable_at_cutoff
    )
    assert result.benchmark_count == len(result.outcomes)
    assert dict(result.exclusions)["Missing common entry mark"] == 1 or not recorded
    assert any(reason.startswith("Right-censored") for reason, _ in result.exclusions)
    assert any(reason == "Incomplete common daily path" for reason, _ in result.exclusions)
    for item in result.outcomes:
        boundary = (
            max(item.event.historical_boundary, item.event.available_at)
            if recorded
            else item.event.historical_boundary
        )
        assert item.entry == designated_entry(boundary, delay)
        assert item.exit - item.entry == horizon * DAY


def test_episode_ended_status_depends_on_subsequent_receipt_and_release_order():
    history, _ = demonstration()
    first = history.readings[20]
    second = replace(
        history.readings[21],
        classification="Neutral",
        published_at=history.readings[21].provider_at + timedelta(hours=6),
    )
    first = replace(first, retrieved_at=second.provider_at)
    second = replace(second, retrieved_at=second.provider_at + DAY * 3)
    early = episodes((first, second), second.retrieved_at - DAY)
    (ended, _) = episodes((first, second), second.retrieved_at)
    assert early[-1].status == "Right-censored"
    assert ended.status == "Ended" and ended.available_at == second.retrieved_at
    assert ended.confirmed_by == second
    assert designated_entry(second.historical_boundary) == second.provider_at + DAY
    revised = replace(second, classification=first.classification, revision="same-class-revision")
    assert len(episodes((first, revised), second.retrieved_at)) == 1
    interrupted = replace(
        second,
        day=second.day + DAY,
        provider_at=second.provider_at + DAY,
        published_at=second.published_at + DAY,
    )
    assert episodes((first, interrupted), interrupted.retrieved_at)[0].status.startswith(
        "Interrupted"
    )


def test_statistical_release_uses_c4_floors_and_explicit_episode_dependence():
    history, pair = observed_demo()
    evaluated = assess(history, pair, 7, pair.btc.cutoff)
    result = report(evaluated, DEFAULT_COHORTS[0], "BTC", uncertainty=True)
    assert result.descriptive_eligible and result.full.count == 78
    assert len(result.nonoverlap) == 12 and result.disjoint_episode_count < 10
    assert "episodes required" in result.inference_reason
    assert result.uncertainty is None and not result.formal_inference
    thin = report(replace(evaluated, assessed=evaluated.assessed[:20]), Cohort("All", "all"), "BTC")
    assert thin.full is thin.sensitivity is thin.episode_summary is thin.benchmark is None
    assert not thin.descriptive_eligible
    assert all(
        not (a.entry == b.entry)
        for a, b in zip(result.nonoverlap, result.nonoverlap[1:], strict=False)
    )
    shared = replace(
        result.outcomes[1], entry=result.outcomes[0].entry, exit=result.outcomes[0].exit
    )
    assert len(nonoverlapping((result.outcomes[0], shared))) == 1


def test_experimental_methods_are_bounded_reproducible_and_allow_selection_sensitivity():
    history, pair = observed_demo()
    rows = tuple(
        replace(row, classification="Neutral" if i % 3 == 0 else "Extreme Fear")
        for i, row in enumerate(history.readings)
    )
    value = assess(replace(history, readings=rows), pair, 7, pair.btc.cutoff)
    result = report(value, DEFAULT_COHORTS[0], "BTC", uncertainty=True)
    assert result.disjoint_episode_count >= 10
    assert result.uncertainty is not None and result.uncertainty[0] < result.uncertainty[1]
    assert (
        result.resampling_sensitivity
        == report(value, DEFAULT_COHORTS[0], "BTC", uncertainty=True).resampling_sensitivity
    )
    assert len(result.resampling_sensitivity) == 4
    with pytest.raises(ValueError):
        bootstrap((1.0,) * 501)
    with pytest.raises(ValueError):
        bootstrap((float("inf"),) * 11)


@pytest.mark.parametrize(
    ("a", "b", "reason"),
    [
        ("1e-300", "1e300", "Unavailable numeric return"),
        ("1e-310", "1e-312", None),
        ("1e309", "2", "Unavailable numeric price"),
        ("0", "100", "Unavailable numeric price"),
    ],
)
def test_numeric_path_extremes_do_not_emit_nonfinite_results(a, b, reason):
    history, prices = demonstration()
    history = _progressive_history(history)
    event = history.readings[22]
    bars = []
    for index, bar in enumerate(prices.btc.bars):
        if index in range(24, 32):
            changes = {"close": Decimal(a if index == 24 else b)}
            bar = replace(bar, candle=bar.candle.model_copy(update=changes))
        bars.append(bar)
    pair = Prices(replace(prices.btc, bars=tuple(bars)), prices.eth)
    one = replace(history, readings=(event,))
    (outcome,) = assess(one, pair, 7, pair.btc.cutoff).assessed
    if reason:
        assert isinstance(outcome, Exclusion) and outcome.reason == reason
    else:
        assert outcome.returns[0] == pytest.approx(-0.99)
        assert all(isfinite(x) for x in outcome.paths[0])


def test_stable_summary_and_constant_correlation():
    extreme = summarize((1.6e308, 1.6e308, 1.6e308), (0, 0, 0))
    assert extreme.mean == extreme.median == 1.6e308
    assert extreme.sd == 0
    assert summarize((float("nan"),), (0,)) is None
    assert coefficient([(2.0, float(i)) for i in range(20)]) is None
    assert coefficient([(i * 1e300, i * 1e-300) for i in range(1, 22)]) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("label", "preceding", "change", "expected"),
    [
        ("Greed", 8, -5, "Bullish continuation weakening"),
        ("Fear", -9, 5, "Bearish decline slowing"),
    ],
)
def test_directional_exhaustion_and_cycle_qualifications(label, preceding, change, expected):
    now = datetime(2025, 12, 20, tzinfo=UTC)
    item = Features(
        now.date(),
        now,
        now,
        (
            (f"Consecutive Extreme {label} days", 6),
            ("BTC preceding 7d return %", preceding),
            ("BTC change in 7d momentum points", change),
            ("BTC relative ATR", 0.8),
        ),
        "direction",
        "fixture",
        "synthetic",
    )
    definition = next(item for item in REGISTRY if item.name == "Emotional exhaustion")
    result = classify(definition, item)
    assert expected in result.definition.hypothesis and result.status == "Limited evidence"
    assert "partly mechanical" in result.dependence
    reversed_change = replace(
        item,
        values=(*item.values[:2], ("BTC change in 7d momentum points", -change), item.values[3]),
    )
    assert classify(definition, reversed_change).contradictory
    assert len([classify(stage, item) for stage in CYCLE]) == 12
    assert all(stage.alternatives for stage in CYCLE)
