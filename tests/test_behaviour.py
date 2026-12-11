"""Independent timing and finance cases for the Phase 04 research contracts."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from cryptorisk.behaviour.dashboard import demonstration
from cryptorisk.behaviour.descriptive import changes, episodes, percentile
from cryptorisk.behaviour.evidence import (
    REGISTRY,
    Features,
    associations,
    classify,
    cycle_candidates,
    divergences,
    feature_history,
    stabilization_candidates,
)
from cryptorisk.behaviour.sentiment import DAY, AlternativeMe, History, Reading, midnight, parse
from cryptorisk.behaviour.study import (
    DEFAULT_COHORTS,
    HORIZONS,
    Cohort,
    Exclusion,
    Outcome,
    Prices,
    assess,
    bootstrap,
    max_drawdown,
    nonoverlapping,
    report,
    summarize,
)
from cryptorisk.models import ErrorCode

NOW = datetime(2025, 1, 15, 12, tzinfo=UTC)


NOW_DATE = NOW.date()


def row(day=NOW_DATE, value="20", label="Extreme Fear", **extra):
    return {
        "value": value,
        "value_classification": label,
        "timestamp": str(int(midnight(day).timestamp())),
        **extra,
    }


def payload(*rows):
    return {"name": "Fear and Greed Index", "metadata": {"error": None}, "data": list(rows)}


def reading(day, value=20, label="Extreme Fear", **extra):
    return Reading(day, value, label, midnight(day), NOW, f"{day}-{value}-{label}", **extra)


def test_published_value_is_not_reclassified():
    history = parse(payload(row(value="90", label="Fear", time_until_update="123")), NOW, "raw")
    assert history.latest.classification == "Fear"
    assert history.latest.historical_boundary == datetime(2025, 1, 16, tzinfo=UTC)
    assert history.latest.available_at == NOW
    assert history.latest.precision == "provider date only"
    assert history.seconds_to_update == 123
    assert history.digest == "raw"


@pytest.mark.parametrize(
    "bad_row",
    [
        row(value="101"),
        row(value="-1"),
        row(value="12.5"),
        row(value=20),
        row(label="Panic"),
        row(day=NOW.date() + DAY),
        {"value": "20"},
        {"value": "20", "value_classification": "Fear", "timestamp": "not-a-date"},
    ],
)
def test_invalid_sentiment_rows(bad_row):
    with pytest.raises(ValueError):
        parse(payload(bad_row), NOW, "bad")


@pytest.mark.parametrize(
    "invalid", [[], {"data": []}, payload(), {"name": "Fear and Greed Index", "metadata": {}}]
)
def test_unexpected_sentiment_schema(invalid):
    with pytest.raises(ValueError):
        parse(invalid, NOW, "bad")


def test_conflicts_quarantined_and_exact_duplicates_deduplicated():
    early, middle, late = (NOW.date() - i * DAY for i in (3, 2, 0))
    original = row(early)
    history = parse(
        payload(row(late), original, row(middle), original, row(middle, "80")), NOW, "raw"
    )
    assert [obs.day for obs in history.readings] == [early, late]
    assert history.conflicts == (middle,)
    assert history.missing == (middle, middle + DAY)
    assert history.duplicates == 2


def test_shared_cooldown_stale_cache_and_revision(tmp_path):
    clock = [NOW]
    calls = []
    day = NOW.date()
    responses = [
        (200, payload(row(day - DAY), row(day)), {}),
        (429, {}, {"Retry-After": "3600"}),
        (200, payload(row(day - DAY), row(day, "31"), row(day + DAY)), {}),
    ]

    def respond(request):
        assert (request.url.scheme, request.url.host, request.url.path) == (
            "https",
            "api.alternative.me",
            "/fng/",
        )
        assert request.url.params["limit"] == "0"
        calls.append(request)
        status, body, headers = responses.pop(0)
        return httpx.Response(status, json=body, headers=headers)

    transport = httpx.MockTransport(respond)
    service = AlternativeMe(tmp_path, clock=lambda: clock[0], transport=transport)
    other = AlternativeMe(tmp_path, clock=lambda: clock[0], transport=transport)
    first = service.read()
    assert first.history.latest.value == 20
    assert other.read().error == ErrorCode.COOLDOWN
    clock[0] += timedelta(minutes=15)
    stale = service.read()
    assert stale.history is first.history and stale.stale and stale.error == ErrorCode.RATE_LIMIT
    clock[0] += timedelta(minutes=59)
    assert service.read().stale
    assert len(calls) == 2
    clock[0] += DAY
    revised = service.read()
    assert revised.history.revised_days == (day,)
    assert revised.history.readings[0].retrieved_at == NOW
    assert revised.history.readings[1].retrieved_at == clock[0]
    assert not revised.stale


def test_invalid_transport_and_expired_history(tmp_path):
    malformed = AlternativeMe(
        tmp_path / "bad",
        clock=lambda: NOW,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="no")),
    )
    assert malformed.read().error == ErrorCode.SCHEMA
    old = AlternativeMe(
        tmp_path / "old",
        clock=lambda: NOW,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json=payload(row(NOW.date() - 3 * DAY)))
        ),
    )
    assert old.read().stale


def test_index_points_past_only_rank_and_run_breaks():
    date0 = NOW.date() - 40 * DAY
    rows = tuple(reading(date0 + i * DAY, 25) for i in range(35))
    final = reading(date0 + 36 * DAY, 40)
    readings = (*rows, final, reading(date0 + 37 * DAY, 20, "Fear"))
    assert changes(readings[:-1], cutoff=NOW)[1] is None
    assert changes(readings[:-1], cutoff=NOW)[7] == 15
    assert percentile(readings, final, NOW) == (100, 35)
    result = episodes(readings, NOW)
    assert [(item.days, item.status) for item in result] == [
        (35, "Interrupted by missing dates"),
        (1, "Ended"),
        (1, "Right-censored"),
    ]


def prices_with_path(values, *, remove_eth=None):
    _, pair = demonstration()
    first = pair.btc.bars[0].end
    sources = []
    for series in (pair.btc, pair.eth):
        bars = []
        for idx, value in enumerate(values):
            item = series.bars[idx]
            if series.scope.asset == "ETH" and idx == remove_eth:
                continue
            price = Decimal(str(value))
            bars.append(
                replace(
                    item,
                    candle=item.candle.model_copy(
                        update=dict.fromkeys(("open", "high", "low", "close"), price)
                    ),
                )
            )
        sources.append(replace(series, bars=tuple(bars)))
    return Prices(*sources), first


def event_for(first, **changes):
    day = first.date() - 2 * DAY
    event = Reading(
        day,
        31,
        "Extreme Fear",
        midnight(day),
        first - DAY,
        "fixture",
        origin="synthetic",
        **changes,
    )
    return History((event,), event.retrieved_at, "raw", (), ())


def test_independent_forward_drawdown_and_return_sign_cases():
    pair, first = prices_with_path((100, 120, 90, 110, 110, 110, 110, 110))
    history = event_for(first)
    (outcome,) = assess(history, pair, 7, first + 7 * DAY).assessed
    assert isinstance(outcome, Outcome)
    assert outcome.entry == first
    assert outcome.entry > history.latest.historical_boundary
    assert outcome.exit == first + 7 * DAY
    assert outcome.returns == pytest.approx((0.10, 0.10))
    assert outcome.drawdowns == pytest.approx((0.25, 0.25))
    assert outcome.paths[0][:4] == pytest.approx((1, 1.2, 0.9, 1.1))
    assert max_drawdown((100, 120, 90, 110)) == pytest.approx(0.25)
    stats = summarize((-0.2, 0, 0.1, 0.3), (0.25, 0, 0.1, 0.05))
    assert (stats.mean, stats.median, stats.positive, stats.zero, stats.negative) == pytest.approx(
        (0.05, 0.05, 0.5, 0.25, 0.25)
    )
    assert stats.worst_drawdown == 0.25


def test_date_only_recorded_time_delay_and_strict_boundaries():
    pair, first = prices_with_path((100, 105, 107, 108, 110, 112, 115, 120, 125, 130))
    history = event_for(first)
    (delayed,) = assess(history, pair, 7, first + 9 * DAY, delay_days=1).assessed
    assert delayed.entry == first + DAY and delayed.exit == first + 8 * DAY
    assert delayed.returns[0] == pytest.approx(125 / 105 - 1)
    day = history.latest.day
    exact_release = datetime.combine(day, datetime.min.time(), tzinfo=UTC) + timedelta(hours=23)
    exact_history = event_for(first, published_at=exact_release)
    (missing,) = assess(exact_history, pair, 7, first + 9 * DAY).assessed
    assert missing.reason == "No common entry coverage"
    late = replace(history.latest, retrieved_at=first + DAY)
    late_history = replace(history, readings=(late,), retrieved_at=late.retrieved_at)
    (actual,) = assess(late_history, pair, 7, first + 9 * DAY, recorded=True).assessed
    assert actual.entry == first + 2 * DAY
    assert assess(late_history, pair, 7, first).assessed == ()


def test_missing_intermediate_cross_asset_and_right_censoring():
    pair, first = prices_with_path((100,) * 21, remove_eth=3)
    history = event_for(first)
    (missing,) = assess(history, pair, 7, first + 20 * DAY).assessed
    assert isinstance(missing, Exclusion) and missing.reason == "Incomplete common daily path"
    for horizon in (30, 90, 180):
        (censored,) = assess(history, pair, horizon, first + 20 * DAY).assessed
        assert censored.reason.startswith("Right-censored")
    with pytest.raises(ValueError):
        assess(replace(history, permitted=False), pair, 7, first + 20 * DAY)
    with pytest.raises(ValueError):
        Prices(pair.btc, replace(pair.eth, scope=replace(pair.eth.scope, currency="USDT")))


def test_c4_selection_boundaries_and_dependence():
    history, pair = demonstration()
    cutoff = pair.btc.cutoff
    cohort = DEFAULT_COHORTS[0]
    evaluation = assess(history, pair, 7, cutoff)
    result = report(evaluation, cohort, "BTC", uncertainty=True)
    assert (len(result.outcomes), len(result.nonoverlap)) == (78, 12)
    assert result.uncertainty == pytest.approx((-0.04319401303266525, 0.05020690799460636))
    assert result.uncertainty == report(evaluation, cohort, "BTC", uncertainty=True).uncertainty
    overlap = nonoverlapping(result.outcomes)
    assert overlap[1].entry == overlap[0].exit
    thin = report(assess(history, pair, 30, cutoff), cohort, "BTC", uncertainty=True)
    assert thin.full.count >= 30 and len(thin.nonoverlap) < 10
    assert thin.uncertainty is None
    valid = tuple(item for item in evaluation.assessed if isinstance(item, Outcome))
    assert report(
        replace(evaluation, assessed=valid[:29]), Cohort("All", "all"), "BTC"
    ).inference_reason.startswith("At least 30")
    assert bootstrap(tuple(range(10))) == bootstrap(tuple(range(10)))
    with pytest.raises(ValueError):
        bootstrap(tuple(range(9)))


def test_official_and_custom_definitions_are_distinct():
    pair, first = prices_with_path((100,) * 8)
    history = event_for(first)
    evaluation = assess(history, pair, HORIZONS[0], first + 7 * DAY)
    assert report(evaluation, Cohort("Extreme Fear"), "ETH").candidates == 1
    assert report(evaluation, Cohort("Custom", "custom", high=20), "ETH").candidates == 0


def test_behaviour_evidence_contradiction_and_unavailable_constructs():
    features = Features(
        NOW.date(),
        NOW,
        NOW,
        (
            ("BTC 7d return %", 10),
            ("Sentiment 7d points", -10),
            ("BTC relative reported volume", 2),
        ),
        "fixture",
        "synthetic",
        "synthetic",
    )
    fomo = classify(REGISTRY[0], features)
    assert fomo.status == "Mixed evidence"
    assert "Leverage" in fomo.missing and len(fomo.supporting) == 2
    assert len(fomo.contradictory) == 1
    assert cycle_candidates(features) == ()
    assert len(REGISTRY) == 18
    assert {
        item.name
        for item in REGISTRY
        if classify(item, features).status == "Unavailable measurement"
    } >= {
        "Overconfidence",
        "Loss aversion",
        "Confirmation bias",
        "Disposition effect",
        "Gambler’s fallacy",
        "Sunk cost fallacy",
    }
    assert divergences((features,)) == (features,)


def test_stabilization_requires_later_consecutive_evidence():
    values = (
        ("BTC 30d distance from peak %", -25),
        ("BTC 7d return %", -10),
        ("Consecutive Extreme Fear days", 2),
        ("BTC relative reported volume", 2),
        ("BTC relative ATR", 1.5),
    )
    before = Features(NOW_DATE, NOW, NOW, values, "pressure", "fixture", "synthetic")
    later = tuple(
        Features(
            NOW_DATE + i * DAY,
            NOW + i * DAY,
            NOW + i * DAY,
            (("BTC 7d return %", 1), ("Sentiment 7d points", 3)),
            f"later-{i}",
            "fixture",
            "synthetic",
        )
        for i in (1, 2, 3)
    )
    assert stabilization_candidates((before, *later[:2])) == ()
    assert stabilization_candidates((before, later[0], later[-1])) == ()
    (followup,) = stabilization_candidates((before, *later))
    assert followup.pressure.observation is before
    assert followup.confirmed.confirmed_at == NOW + 3 * DAY


def test_unchanged_feature_prefix_and_correction_revision():
    history, pair = demonstration()
    cutoff = pair.btc.cutoff
    full = feature_history(history, pair, cutoff)
    partial = replace(history, readings=history.readings[:91])
    prefix = feature_history(partial, pair, cutoff)
    assert full[: len(prefix)] == prefix
    target = partial.readings[40]
    changed = replace(target, value=target.value + 1, revision="corrected")
    corrected = replace(
        partial, readings=partial.readings[:40] + (changed,) + partial.readings[41:]
    )
    new = feature_history(corrected, pair, cutoff)
    assert prefix[:40] == new[:40]
    assert prefix[40].revision != new[40].revision
    assert all(item.available_at >= item.confirmed_at for item in full)
    assert len(associations(history, pair, cutoff)) == 10


def test_streamlit_fixture_and_portfolio_preserved(monkeypatch, tmp_path):
    for config in ("ALTERNATIVE_ME", "COINLORE", "KRAKEN", "BINANCE_VISION"):
        monkeypatch.delenv(f"CRYPTORISK_{config}_LOCAL", raising=False)
    monkeypatch.setenv("CRYPTORISK_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "app.py", default_timeout=30
    ).run()
    next(widget for widget in app.radio if widget.label == "Data mode").set_value(
        "Investor Psychology"
    ).run()
    assert any("Alternative.me sentiment is unavailable" in item.value for item in app.info)
    next(widget for widget in app.radio if widget.label == "Research data").set_value(
        "Synthetic demonstration"
    ).run()
    assert not app.exception
    assert app.metric[0].label == "Fixture index"
    assert [item.label for item in app.tabs] == ["Sentiment", "Evidence", "Cohorts", "Comparison"]
    next(
        widget for widget in app.selectbox if widget.label == "Predeclared sentiment cohort"
    ).set_value("Increase of at least 15 points").run()
    assert any(
        "Insufficient eligible events for cohort return" in item.value for item in app.caption
    )
    next(widget for widget in app.radio if widget.label == "Data mode").set_value("Portfolio").run()
    assert not app.exception
