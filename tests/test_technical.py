from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from cryptorisk.models import Candle, Origin
from cryptorisk.technical.dashboard import synthetic
from cryptorisk.technical.evidence import revision_delta
from cryptorisk.technical.indicators import Parameters, calculate, ema
from cryptorisk.technical.inputs import Bar, Scope, Series, aggregate, aligned_as_of
from cryptorisk.technical.structure import Rules, analyze
from cryptorisk.technical.volume import (
    Trade,
    Trades,
    approximate_bar_vwap,
    trade_vwap,
    volume_profile,
)

AT = datetime(2025, 1, 6, tzinfo=UTC)
DAY = timedelta(days=1)
SMALL = Parameters(
    averages=(3,),
    rsi=2,
    fast=2,
    slow=3,
    signal=2,
    stochastic=2,
    k=2,
    d=2,
    directional=2,
    momentum=2,
    bands=3,
    atr=2,
    volume=2,
)


def fixtures(
    closes, *, omit=(), high=None, low=None, opening=None, volume=None, delay=timedelta(), step=DAY
):
    bars = []
    for i, price in enumerate(closes):
        if i in omit:
            continue
        start = AT + i * step
        candle = Candle(
            start=start,
            close=str(price),
            open=str(opening[i] if opening else price),
            high=str(high[i] if high else price + 0.5),
            low=str(low[i] if low else price - 0.5),
            volume=str(volume[i] if volume else 10 + i),
        )
        end = start + step
        bars.append(Bar(candle, end, end + delay, end + delay, (f"revision-{i}",)))
    end = AT + len(closes) * step
    scope = Scope(
        "fixture",
        "BTC",
        "btc-usd",
        "fixture",
        "venue",
        "USD",
        "base quantity",
        int(step.total_seconds()),
        Origin.SYNTHETIC,
        True,
        "fixture",
        "spot",
    )
    return Series(scope, AT, end, end + delay, tuple(bars))


def series_values(series, params=SMALL):
    return {name: value.values for name, value in calculate(series, params).indicators.items()}


def test_independent_sma_ema_macd_momentum_and_bollinger():
    values = series_values(fixtures([10, 20, 30, 20]))
    assert values["SMA 3"] == (None, None, 20, pytest.approx(70 / 3))
    assert ema([10, 20, 30, 30], 3) == [None, None, 20, 25]
    assert values["EMA 3"][2:] == (20, 20)
    assert values["MACD"][2:] == pytest.approx((5, 5 / 3))
    assert values["MACD histogram"][-1] == pytest.approx(-5 / 3)
    assert values["Momentum"][2] == 20
    assert series_values(fixtures([100, 105, 110]))["ROC"][2] == pytest.approx(10)
    assert values["Bollinger middle"][2] == 20
    width = 2 * (200 / 3) ** 0.5
    assert values["Bollinger upper"][2] == pytest.approx(20 + width)
    assert values["Bollinger lower"][2] == pytest.approx(20 - width)
    assert values["Percentage B"][2] == pytest.approx(50 + 500 / width)
    assert values["Bandwidth"][2] == pytest.approx(200 * width / 20)


def test_independent_wilder_stochastic_rsi_and_volume():
    values = series_values(fixtures([10, 20, 30, 20, 30, 20], volume=[5, 7, 11, 13, 17, 19]))
    assert values["RSI"][:5] == (None, None, 100, 50, 75)
    assert values["Stochastic RSI"][:5] == (None, None, None, 0, 100)
    assert values["Stochastic K"][4] == 50
    assert values["Stochastic D"][5] == 50
    assert values["OBV"][:5] == (0, 7, 18, 5, 22)
    assert values["Relative volume"][2] == pytest.approx(11 / 6)
    flat = series_values(fixtures([10] * 8, high=[10] * 8, low=[10] * 8))
    assert flat["RSI"][-1] == 50
    assert flat["Stochastic RSI"][-1] is None
    assert flat["OBV"][-1] == 0
    assert flat["ADX"][-1] == 0
    assert series_values(fixtures([20, 19, 18, 17]))["RSI"][-1] == 0


def test_true_range_gaps_atr_directional_ties_and_adx():
    result = series_values(
        fixtures([95, 105, 115, 125], high=[97, 110, 120, 130], low=[94, 100, 110, 120])
    )
    assert result["True range"] == (3, 15, 15, 15)
    assert result["ATR"][1:] == (9, 12, 13.5)
    assert result["+DM"] == (None, 13, 10, 10)
    assert result["-DM"] == (None, 0, 0, 0)
    assert result["+DI"][2] == pytest.approx(100 * 11.5 / 15)
    assert result["ADX"][-1] == 100
    tie = series_values(fixtures([10, 10, 10], high=[11, 12, 11], low=[9, 8, 9]))
    assert tie["+DM"] == (None, 0, 0)
    assert tie["-DM"] == (None, 0, 0)


def test_gap_resets_and_gate_rejects_unapproved_minimum_and_duplicates():
    data = fixtures([10, 20, 30, 40, 50, 60, 70], omit=(3,))
    result = series_values(data)
    assert result["EMA 3"] == (None, None, 20, None, None, 60)
    assert result["ROC"] == (None, None, 200, None, None, pytest.approx(40))
    assert calculate(replace(data, scope=replace(data.scope, permitted=False)), SMALL).unavailable
    assert "95%" in replace(data, scope=replace(data.scope, origin=Origin.OBSERVED)).eligibility()
    short = fixtures([10] * 10)
    assert "365" in replace(short, scope=replace(short.scope, origin=Origin.OBSERVED)).eligibility()
    with pytest.raises(ValueError, match="duplicate"):
        replace(data, bars=(data.bars[0], *data.bars))
    unknown = replace(data, scope=replace(data.scope, volume_unit=None))
    assert "OBV" not in series_values(unknown)
    with pytest.raises(ValueError):
        Candle(start=AT, open="1", high="2", low="1", close="1", volume="-5")


def test_aggregation_utc_grid_and_higher_timeframe_no_lookahead():
    hour = timedelta(hours=1)
    source = fixtures([100, 105, 102, 110, 111, 112, 113, 115], step=hour)
    higher = aggregate(source, 14400)
    item = higher.bars[0]
    assert (
        item.candle.open,
        item.candle.high,
        item.candle.low,
        item.candle.close,
        item.candle.volume,
    ) == (100, Decimal("110.5"), Decimal("99.5"), 110, 46)
    assert item.refs == tuple(f"revision-{i}" for i in range(4))
    assert aligned_as_of(higher, AT + hour * 3, source) is None
    assert aligned_as_of(higher, AT + hour * 4, source) == item
    gap = fixtures([100] * 8, step=hour, omit=(2,))
    assert len(aggregate(gap, 14400).bars) == 1
    delayed = fixtures([100] * 8, step=hour, delay=hour)
    assert aligned_as_of(aggregate(delayed, 14400), AT + hour * 4, delayed) is None
    with pytest.raises(ValueError):
        aggregate(fixtures([100] * 7), 3600)
    assert aggregate(fixtures([100] * 14), 604800).bars[0].start == AT


def test_exact_vwap_profile_conservation_and_quote_volume_gate():
    source = fixtures([100, 130])
    rows = (
        Trade("1", "btc-usd", "venue", AT, AT, Decimal(2), Decimal(100)),
        Trade("2", "btc-usd", "venue", AT + DAY, AT + DAY, Decimal(1), Decimal(130)),
    )
    trades = Trades(source.scope, rows, AT, AT + 2 * DAY)
    assert trade_vwap(trades, AT) == 110
    assert trade_vwap(trades, AT + DAY) == 130
    profile = volume_profile(trades, Decimal(10))
    assert sum(qty for _, qty in profile.bins) == 3
    assert (profile.control, profile.value_low, profile.value_high) == (100, 100, 140)
    assert profile.high_nodes == (100,)
    assert profile.low_nodes == (130,)
    assert approximate_bar_vwap(source, AT, "date")[0] == 100
    quote = replace(source, scope=replace(source.scope, volume_unit="USD reported volume"))
    assert approximate_bar_vwap(quote, AT, "date") == (None, None)
    with pytest.raises(ValueError, match="compatible trades"):
        Trades(quote.scope, rows, AT, AT + 2 * DAY)
    with pytest.raises(ValueError, match="compatible trades"):
        Trades(source.scope, (rows[0], rows[0]), AT, AT + 2 * DAY)


DEFAULT_RULES = Rules(left=1, right=1, spacing=1, tolerance=0, gap_atr=0)


def event_set(data, rules=DEFAULT_RULES):
    return analyze(calculate(data, SMALL), rules)


def test_pivot_confirmation_equal_level_and_gap_availability():
    rules = Rules(left=1, right=2, spacing=1, tolerance=0, gap_atr=0)
    a = fixtures(
        [95, 99, 110, 106, 107],
        high=[100, 102, 111, 108, 109],
        low=[94, 98, 105, 105, 106],
        delay=timedelta(hours=5),
    )
    before = replace(a, bars=a.bars[:4], end=AT + 4 * DAY, cutoff=AT + 4 * DAY + timedelta(hours=5))
    assert not any(item.kind == "Swing high" for item in event_set(before, rules))
    events = event_set(a, rules)
    pivot = next(item for item in events if item.kind == "Swing high")
    assert pivot.observed == AT + 2 * DAY
    assert pivot.confirmed == AT + 5 * DAY
    assert pivot.available == pivot.acquired == AT + 5 * DAY + timedelta(hours=5)
    gap = next(item for item in events if item.kind == "Bullish FVG candidate")
    assert gap.price == (100, 105)
    assert gap.confirmed == AT + 3 * DAY
    assert not any(
        item.kind.startswith("Swing high") for item in event_set(fixtures([100, 101, 101, 100]))
    )


def test_breakout_retest_trap_equal_level_and_level_order():
    data = fixtures([100, 110, 100, 110, 100, 114, 111, 106, 95, 103, 118])
    events = event_set(data)
    by_kind = {
        kind: [item for item in events if item.kind == kind]
        for kind in {event.kind for event in events}
    }
    assert by_kind["Equal high"][0].price == (110.5,)
    zone = by_kind["Resistance zone"][0]
    assert zone.confirmed == AT + 5 * DAY
    breakout = next(item for item in by_kind["Resistance breakout"] if item.parent == zone.id)
    assert breakout.observed == AT + 5 * DAY
    assert breakout.confirmed == AT + 6 * DAY
    assert by_kind["Breakout retest and defense candidate"][0].confirmed == AT + 7 * DAY
    assert by_kind["Potential bull trap"][0].confirmed == AT + 8 * DAY
    assert "Bullish BOS candidate" in by_kind
    assert any(item.parent == zone.id for item in by_kind["Resistance zone invalidated"])


def test_choch_and_order_block_wait_for_opposing_structural_break():
    data = fixtures(
        [100, 110, 99, 108, 97, 105, 96, 112],
        opening=[100, 110, 99, 108, 97, 105, 100, 98],
        high=[101, 111, 100, 109, 98, 106, 101, 113],
        low=[99, 109, 98, 107, 96, 104, 95, 97],
    )
    before = replace(data, bars=data.bars[:-1], end=AT + 7 * DAY, cutoff=AT + 7 * DAY)
    rules = Rules(left=1, right=1, spacing=1, tolerance=0, gap_atr=0, displacement=0.5)
    assert not any(
        "CHoCH" in event.kind or event.kind == "Order block candidate"
        for event in event_set(before, rules)
    )
    events = event_set(data, rules)
    assert any(item.kind == "Potential bearish structure" for item in events)
    assert any(
        item.kind == "Bullish CHoCH candidate" and item.confirmed == AT + 8 * DAY for item in events
    )
    order = next(item for item in events if item.kind == "Order block candidate")
    assert order.price == (95, 101)
    assert order.confirmed == AT + 8 * DAY and order.observed == AT + 6 * DAY


def test_gap_revisits_are_versioned_and_wick_sweep_is_not_bos():
    data = fixtures(
        [95, 102, 107, 106, 102, 104],
        high=[100, 105, 110, 109, 104, 108],
        low=[94, 98, 105, 103, 100, 103],
    )
    events = event_set(data)
    gap = next(item for item in events if item.kind == "Bullish FVG candidate")
    assert [e.kind for e in events if e.parent == gap.id] == [
        "Fair value gap partially revisited",
        "Fair value gap fully revisited",
    ]
    wick = fixtures([100, 110, 105, 108], high=[101, 111, 106, 114], low=[99, 109, 104, 107])
    e = event_set(wick)
    assert any(
        item.kind == "High-side sweep candidate" and item.confirmed == AT + 4 * DAY for item in e
    )
    assert not any(item.kind == "Bullish BOS candidate" for item in e)


def test_prefix_invariance_indicators_events_and_explicit_revision_ids():
    full = synthetic("BTC")
    all_study = calculate(full)
    all_events = analyze(all_study)
    assert len(all_events) > 100
    assert any(e.kind == "Fibonacci and range references" for e in all_events)
    assert any(e.kind.endswith(" line") for e in all_events)
    for n in (50, 100, 220, 364):
        end = full.bars[n - 1].end
        part = replace(full, end=end, cutoff=end, bars=full.bars[:n])
        later = calculate(part)
        for name, result in later.indicators.items():
            assert result.values == all_study.indicators[name].values[:n]
        assert analyze(later) == tuple(event for event in all_events if event.confirmed <= end)
    revised = replace(
        full,
        bars=(*full.bars[:80], replace(full.bars[80], refs=("new-revision",)), *full.bars[81:]),
    )
    removed, added = revision_delta(all_events, analyze(calculate(revised)))
    assert removed and added
    assert all_evidence_held(all_events, revised, removed)


def all_evidence_held(events, revised, removed):
    return all(event.confirmed > revised.bars[80].start for event in events if event.id in removed)


def test_streamlit_offline_workspace_and_unsupported_interval():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string(
        "from cryptorisk.technical.dashboard import show_technical\nshow_technical(None)"
    ).run()
    assert not app.exception
    assert any("Synthetic demonstration" in warning.value for warning in app.warning)
    assert app.get("plotly_chart")
    next(widget for widget in app.radio if widget.label == "Timeframe").set_value(
        "15 minutes"
    ).run()
    assert any("No eligible feed" in item.value for item in app.info)
    assert not app.get("plotly_chart")


def test_bearish_mirror_and_past_only_range_reentry():
    prices = [100, 110, 100, 110, 100, 114, 111, 106, 95, 103, 118]
    data = fixtures([220 - price for price in prices])
    events = event_set(data)
    zone = next(item for item in events if item.kind == "Support zone")
    assert zone.price == (109.5, 109.5)
    down = next(
        item for item in events if item.kind == "Support breakdown" and item.parent == zone.id
    )
    assert down.confirmed == AT + 6 * DAY
    trap = next(item for item in events if item.kind == "Potential bear trap")
    assert trap.confirmed == AT + 8 * DAY
    assert not any(item.kind == "Wyckoff-inspired spring" for item in events)
    established = fixtures([220 - p for p in [100, 110, 100, 110, 100, 110, 100, 114, 111, 106]])
    assert any(item.kind == "Wyckoff-inspired spring" for item in event_set(established))
    visible = replace(data, bars=data.bars[:7], end=AT + 7 * DAY, cutoff=AT + 7 * DAY)
    assert event_set(visible) == tuple(item for item in events if item.confirmed <= visible.cutoff)
    assert not any(item.kind == "Potential bear trap" for item in event_set(visible))


def test_confirmation_tolerance_and_volume_filter_remain_strict():
    data = fixtures([100, 110, 100, 111, 112, 109], volume=[10, 10, 10, 10, 10, 10])
    strict = Rules(left=1, right=1, spacing=1, tolerance=0.02, gap_atr=0, volume_ratio=2)
    before = event_set(data, strict)
    assert not any("BOS candidate" in item.kind for item in before)
    spike = fixtures([100, 110, 100, 112, 114, 109], volume=[10, 10, 10, 10, 40, 10])
    volume_confirmed = event_set(spike, strict)
    assert any(item.kind == "Bullish BOS candidate" for item in volume_confirmed)
    assert all(item.confirmed >= item.observed for item in volume_confirmed)


def test_indicator_prefix_metadata_and_missing_trade_permission():
    data = fixtures([100, 110, 120])
    trade = Trade("id", "btc-usd", "venue", AT, AT + DAY, Decimal(2), Decimal(100))
    trades = Trades(data.scope, (trade,), AT, AT + 3 * DAY)
    assert trade_vwap(trades, AT, AT + DAY / 2) is None
    assert trade_vwap(trades, AT, AT + DAY) == 100
    with pytest.raises(ValueError, match="compatible trades"):
        Trades(replace(data.scope, permitted=False), (trade,), AT, AT + 3 * DAY)
    gapped = fixtures([100, 110, 120], omit=(1,))
    assert approximate_bar_vwap(gapped, AT, "date") == (100, None)


def test_in_the_approved_365_day_bridge_only_eligible_versions_enter_the_study(tmp_path):
    import httpx

    from cryptorisk.live import CoinLoreEvaluation
    from cryptorisk.technical.inputs import from_coinlore

    now = AT + DAY / 2
    payload = {
        "meta": {"coin_id": "90", "interval": "1d"},
        "data": [
            {
                "time": (AT - n * DAY).isoformat(),
                "open": "10",
                "high": "12",
                "low": "9",
                "close": "11",
                "volume": "200",
            }
            for n in range(1, 366)
        ],
    }
    service = CoinLoreEvaluation(
        tmp_path,
        clock=lambda: now,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)),
    )
    snapshot, error = service.history_snapshot("90", 365)
    assert error is None
    research = from_coinlore(snapshot, now)
    assert research.scope.volume_unit == "USD reported volume"
    assert research.eligibility() is None and research.coverage == 1
    assert all(bar.available == now and bar.retrieved == now for bar in research.bars)
    # The storage read dropped a retracted candle.
    delayed = from_coinlore(replace(snapshot, candles=snapshot.candles[:-1]), now)
    assert len(delayed.bars) == 364
    assert "365" in delayed.eligibility()
    assert not calculate(delayed).indicators
    changed = replace(
        snapshot, dataset=snapshot.dataset.model_copy(update={"provider": "unapproved"})
    )
    with pytest.raises(ValueError, match="Unapproved"):
        from_coinlore(changed, now)


def test_weekly_uses_complete_bars_without_a_new_annual_gate():
    fixture = synthetic("BTC")
    eligible = replace(fixture, scope=replace(fixture.scope, origin=Origin.OBSERVED))
    weekly = aggregate(eligible, 604800)
    assert len(weekly.bars) == weekly.expected == 51
    results = calculate(weekly)
    assert results.unavailable is None
    assert results.indicators["EMA 21"].valid_count == 31
    assert results.indicators["EMA 200"].valid_count == 0
    shorter = replace(eligible, bars=eligible.bars[:-1], end=eligible.end - DAY)
    assert aggregate(shorter, 604800).eligibility() is not None


def test_atr_tolerance_waits_after_initial_warmup_and_gap_but_zero_is_eligible():
    data = fixtures([100, 110, 100, 108, 100, 100, 110, 100, 108], omit=(5,))
    parameters = replace(SMALL, atr=4)
    study = calculate(data, parameters)
    rules = replace(DEFAULT_RULES, atr_tolerance=0.5)
    gated = analyze(study, rules)
    ungated = analyze(study, DEFAULT_RULES)

    def is_pivot(event):
        return event.kind.startswith(("Swing ", "Lower ", "Higher ", "Equal "))

    assert any(is_pivot(event) and event.confirmed == AT + 3 * DAY for event in ungated)
    assert not any(
        is_pivot(event) and event.confirmed in {AT + 3 * DAY, AT + 8 * DAY} for event in gated
    )
    assert any(is_pivot(event) and event.confirmed == AT + 5 * DAY for event in gated)

    # A zero-valued eligible ATR is distinct from an unavailable measurement.
    short = calculate(fixtures([100, 110, 100]), SMALL)
    atr = short.indicators["ATR"]
    zero = replace(
        short, indicators=short.indicators | {"ATR": replace(atr, values=(None, 0.0, 0.0))}
    )
    assert any(e.kind == "Swing high" and e.confirmed == AT + 3 * DAY for e in analyze(zero, rules))


def test_provisional_break_resolves_once_and_retest_can_later_fail():
    data = fixtures(
        [100, 110, 100, 112, 113, 114, 111, 105, 104], volume=[10, 10, 10, 10, 10, 40, 12, 60, 10]
    )
    rules = replace(DEFAULT_RULES, volume_ratio=2)
    events = event_set(data, rules)
    pivot = next(e for e in events if e.kind == "Swing high")
    candidates = [e for e in events if e.parent == pivot.id and e.state == "provisional"]
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.confirmed == AT + 4 * DAY
    resolution = next(e for e in events if e.parent == candidate.id)
    assert resolution.state == "superseded" and resolution.confirmed == AT + 6 * DAY
    breakout = next(e for e in events if e.parent == pivot.id and e.kind == "Resistance breakout")
    assert breakout.confirmed == resolution.confirmed
    assert [e.kind for e in events if e.parent == breakout.id] == [
        "Breakout retest and defense candidate",
        "Failed breakout",
    ]
    assert sum(e.kind == "Potential bull trap" for e in events) == 1
    assert not any("sweep candidate" in e.kind for e in events if e.parent == candidate.id)


def test_unconfirmed_volume_does_not_manufacture_sweep_and_watches_expire():
    wick = fixtures([100, 110, 100, 109], high=[101, 111, 101, 113], volume=[10, 10, 10, 10])
    rules = replace(DEFAULT_RULES, volume_ratio=2)
    events = event_set(wick, rules)
    assert any(e.kind == "Penetration re-entry unconfirmed" for e in events)
    assert not any("sweep candidate" in e.kind for e in events)
    pending = fixtures([100, 110, 100, 112, 113, 114], volume=[10] * 6)
    events = event_set(pending, replace(rules, retest=1))
    watch = next(e for e in events if e.state == "provisional")
    assert [(e.kind, e.confirmed) for e in events if e.parent == watch.id] == [
        ("Penetration monitoring expired", AT + 6 * DAY)
    ]


def test_current_summary_never_reuses_pre_gap_structure_and_selects_active_zones():
    from cryptorisk.technical.evidence import summarize

    extended = fixtures([100, 104, 101, 107, 104, 110, 107, 111, 100, 100], omit=(8,))
    study = calculate(extended, SMALL)
    events = analyze(study, DEFAULT_RULES)
    assert any(e.kind == "Potential bullish structure" for e in events)
    state = {item.topic: item.finding for item in summarize(study, events)}
    assert state["Market structure"] == "Insufficient confirmed swing sequence."
    assert "current segment" in state["Support and resistance"]

    reference = next(e for e in events if e.kind == "Potential bullish structure")
    last = extended.bars[-1].end
    support = replace(
        reference, id="active", kind="Support zone", price=(95.0, 96.0), confirmed=last
    )
    old = replace(support, id="old", kind="Resistance zone", price=(110.0, 111.0))
    new = replace(old, id="replacement", parent=old.id, price=(112.0, 113.0))
    invalidate = replace(
        new,
        id="invalidation",
        kind="Resistance zone invalidated",
        parent=new.id,
        state="invalidated",
    )
    summary = {
        item.topic: item.finding for item in summarize(study, (support, old, new, invalidate))
    }
    assert summary["Support and resistance"] == "Support zone 95–96"


def test_continuity_rendering_status_and_projection_end():
    from cryptorisk.technical.dashboard import chart_line, projection_end
    from cryptorisk.technical.evidence import latest_status, retired_at

    clock = [AT, AT + DAY, AT + 3 * DAY, AT + 4 * DAY]
    xs, ys = chart_line(clock, [20, 25, 35, 40], DAY)
    assert list(zip(xs, ys, strict=True))[2] == (AT + 2 * DAY, None)
    study = calculate(fixtures([100, 110, 100, 110, 100, 125], omit=(4,)), SMALL)
    indicator = study.indicators["EMA 3"]
    assert indicator.valid_count > 0
    assert latest_status(indicator, 1, True) == "Unavailable after gap · current warm-up"
    baseline = next(e for e in analyze(study, DEFAULT_RULES) if e.kind == "Swing high")
    for kind in ("Support zone", "Ascending support line", "Fibonacci and range references"):
        parent = replace(baseline, kind=kind, id="parent")
        successor = replace(parent, parent="parent", id="child", confirmed=AT + 4 * DAY)
        assert (
            projection_end(
                parent, {parent.confirmed: AT + 6 * DAY}, retired_at((parent, successor))
            )
            == AT + 4 * DAY
        )
        for status in ("invalidated", "expired", "superseded"):
            resolution = replace(successor, state=status)
            assert (
                projection_end(
                    parent, {parent.confirmed: AT + 6 * DAY}, retired_at((parent, resolution))
                )
                == AT + 4 * DAY
            )
        assert projection_end(parent, {parent.confirmed: AT + 3 * DAY}, {}) == AT + 3 * DAY


@pytest.mark.parametrize("left,right,atr", [(1, 1, 2), (2, 3, 8), (4, 2, 20)])
def test_prefix_properties_across_parameters_gaps_delays_and_simultaneous_signals(left, right, atr):
    full = synthetic("BTC")
    bars = tuple(
        replace(bar, available=full.cutoff, retrieved=full.cutoff)
        for i, bar in enumerate(full.bars)
        if i not in {52, 105}
    )
    full = replace(full, bars=bars)
    parameters = replace(SMALL, atr=atr)
    rules = Rules(left=left, right=right, spacing=1, gap_atr=0, atr_tolerance=0.2)
    result = calculate(full, parameters)
    events = analyze(result, rules)
    assert len({e.id for e in events}) == len(events)
    assert any(a.confirmed == b.confirmed for a, b in zip(events[:-1], events[1:], strict=True))
    assert all(e.available == full.cutoff and e.observed < e.confirmed for e in events)
    for stop in (20, 51, 52, 53, 104, 105, 106, 132, 190, 251, 300):
        prefix = replace(
            full,
            end=full.start + stop * DAY,
            bars=tuple(bar for bar in bars if bar.start < full.start + stop * DAY),
        )
        earlier = calculate(prefix, parameters)
        assert analyze(earlier, rules) == tuple(e for e in events if e.confirmed <= prefix.end)
        assert all(
            item.values == result.indicators[name].values[: len(prefix.bars)]
            for name, item in earlier.indicators.items()
        )
    shifted = replace(full, start=full.start + 15 * DAY, bars=full.bars[15:])
    assert shifted.eligibility() is None
    assert result.indicators["EMA 3"].values[15] is not None
    assert calculate(shifted, parameters).indicators["EMA 3"].values[0] is None
    observed = replace(full, scope=replace(full.scope, origin=Origin.OBSERVED))
    assert "365" in observed.eligibility()
    assert not analyze(calculate(observed, parameters), rules)


def test_recursive_reference_and_all_published_results_remain_finite():
    from math import isfinite

    linear = fixtures(list(range(100, 500)))
    result = calculate(linear)
    # EMA(200) on a unit-slope line lags by (200-1)/2, including its SMA seed.
    assert result.indicators["EMA 200"].values[-1] == pytest.approx(499 - 199 / 2)
    assert result.indicators["RSI"].values[-1] == 100
    assert result.indicators["ADX"].values[-1] == pytest.approx(100)
    assert result.indicators["ATR"].values[-1] == pytest.approx(1.5)
    assert result.indicators["MACD"].values[-1] == pytest.approx(7)
    assert result.indicators["MACD histogram"].values[-1] == pytest.approx(0, abs=1e-12)
    extreme = fixtures(
        [1, 10**19] * 200, high=[1, 10**19] * 200, low=[1, 10**19] * 200, volume=[0] * 400
    )
    values = series_values(extreme)
    assert all(x is None or isfinite(x) for sequence in values.values() for x in sequence)
    assert not any(value is not None for value in values["Relative volume"])
    assert set(value for value in values["OBV"] if value is not None) == {0.0}


def test_anchored_bar_vwap_needs_complete_first_candle_and_actual_confirmation():
    data = fixtures([100, 110, 120], step=timedelta(hours=4), volume=[0, 2, 1])
    assert approximate_bar_vwap(data, AT + timedelta(hours=1), "date") == (None,) * 3
    observed = approximate_bar_vwap(data, AT, "date")
    assert observed[:2] == (None, 110)
    assert float(observed[2]) == pytest.approx(340 / 3)
    late = replace(data, bars=data.bars[1:])
    assert approximate_bar_vwap(late, AT, "date") == (None, None)
    assert approximate_bar_vwap(data, AT + timedelta(hours=4), "confirmed event") == (None,) * 3
    assert (
        approximate_bar_vwap(data, AT, "confirmed event", event_available=AT + timedelta(seconds=1))
        == (None,) * 3
    )
    assert (
        approximate_bar_vwap(data, AT + timedelta(hours=4), "confirmed event", event_available=AT)[
            1
        ]
        == 110
    )

    across = fixtures([100] * 7 + [130], step=timedelta(hours=4), omit=(0, 2))
    reset = approximate_bar_vwap(across, AT, "UTC session")
    assert reset[:-2] == (None,) * (len(reset) - 2)
    assert reset[-2] == 100
    assert reset[-1] > 100


def test_trade_profile_scope_completeness_receipts_and_exact_conservation():
    from cryptorisk.technical.volume import CoverageReceipt

    source = fixtures([100, 130])
    scope = replace(source.scope, origin=Origin.OBSERVED)
    end, known = AT + DAY, AT + 2 * DAY
    basic = Trade(
        "trade",
        scope.instrument,
        scope.venue,
        AT,
        AT,
        Decimal("2.123456789123456789"),
        Decimal(100),
        scope.provider,
        scope.currency,
        scope.volume_unit,
        known,
    )
    second = replace(basic, id="second", price=Decimal(130), quantity=Decimal(1))
    subset = Trades(scope, (basic, second), AT, known, end)
    profile = volume_profile(subset, Decimal(10))
    assert profile.coverage == "Supplied trades only"
    assert profile.value_low == 100 and profile.value_high == 140
    assert sum(qty for _, qty in profile.bins) == Decimal("3.123456789123456789")
    assert trade_vwap(subset, AT, end) is None
    receipt = CoverageReceipt(
        AT,
        end,
        known,
        scope.dataset,
        scope.provider,
        scope.instrument,
        scope.venue,
        scope.currency,
        scope.volume_unit,
        "reconciled pages",
        True,
    )
    assert (
        volume_profile(replace(subset, coverage=receipt), Decimal(10)).coverage_reference
        == "reconciled pages"
    )
    with pytest.raises(ValueError, match="receipt"):
        replace(subset, coverage=replace(receipt, end=known))
    for key, value in (
        ("currency", "USDT"),
        ("provider", "other"),
        ("volume_unit", "quote"),
        ("retrieved", None),
        ("available", known + DAY),
    ):
        with pytest.raises(ValueError, match="compatible trades"):
            replace(subset, rows=(replace(basic, **{key: value}),))
    with pytest.raises(ValueError, match="compatible trades"):
        replace(subset, rows=(replace(basic, time=end, available=end),))
    with pytest.raises(ValueError, match="2,000 bins"):
        volume_profile(subset, Decimal(".001"))


def test_binance_vision_validates_closed_rows_and_excludes_conflicts():
    from cryptorisk.providers import ProviderError
    from cryptorisk.technical.binance_vision import normalize_page, source_for

    stamp = int(AT.timestamp()) * 1000
    step = 900_000

    def row(start):
        return [start, "10", "12", "9", "11", "100", start + step - 1, "0", 1, "0", "0", "0"]

    scope = source_for("BTC", "15m").dataset
    assert scope.instrument.quote.symbol == "USDT" and scope.instrument.quote.kind == "stablecoin"
    with pytest.raises(ValueError, match="Unsupported"):
        source_for("SOL", "15m")
    candles, bad = normalize_page(
        [row(stamp + step * 2), row(stamp), row(stamp), row(stamp + step)],
        stamp,
        stamp + step * 3,
        step,
        "fixture",
        AT + timedelta(minutes=31),
    )
    assert bad == 2  # Duplicate and still-forming positions.
    assert [bar.start for bar in candles] == [AT + timedelta(minutes=15)]
    assert candles[0].available == AT + timedelta(minutes=31)
    with pytest.raises(ProviderError):
        normalize_page([row(stamp - 1)], stamp, stamp + step, step, "fixture", AT + DAY)


def test_provider_price_correction_and_retraction_keep_prior_events_and_reseed_after_gap():
    initial = synthetic("BTC")
    original_events = analyze(calculate(initial), DEFAULT_RULES)
    split = 123
    bar = initial.bars[split]
    received = initial.cutoff + DAY
    revised = replace(
        bar,
        candle=bar.candle.model_copy(update={"high": bar.candle.high + Decimal("1")}),
        refs=("changed-high-revision",),
        available=received,
        retrieved=received,
    )
    history = replace(
        initial,
        cutoff=received,
        bars=(
            *initial.bars[:split],
            revised,
            *initial.bars[split + 1 : split + 4],
            *initial.bars[split + 5 :],
        ),
    )
    study = calculate(history)
    events = analyze(study, DEFAULT_RULES)
    assert [e for e in events if e.confirmed <= bar.start] == [
        e for e in original_events if e.confirmed <= bar.start
    ]
    assert revision_delta(original_events, events)[0]
    assert any(e.available == received for e in events)
    assert study.indicators["EMA 21"].values[split + 4] is None


def test_binance_vision_reads_one_scoped_window_caches_and_honors_provider_ban(tmp_path):
    import httpx

    from cryptorisk.models import ErrorCode
    from cryptorisk.technical.binance_vision import BinanceVision

    tick = AT + timedelta(hours=9)
    requests = []

    def clock():
        nonlocal tick
        tick += timedelta(seconds=0.5)
        return tick

    def handler(request):
        requests.append(str(request.url))
        assert request.url.host == "data-api.binance.vision"
        assert request.url.params["symbol"] == "ETHUSDT"
        assert request.url.params["interval"] == "4h"
        step = 14_400_000
        return httpx.Response(
            200,
            json=[
                [t, "100", "105", "95", "102", "4", t + step - 1, "0", 1, "0", "0", "0"]
                for t in range(
                    int(request.url.params["startTime"]),
                    int(request.url.params["endTime"]) + 1,
                    step,
                )
            ],
        )

    provider = BinanceVision(
        tmp_path / "success", clock=clock, transport=httpx.MockTransport(handler)
    )
    result, status = provider.history_snapshot("ETH", "4h")
    assert status is None
    assert (result.expected, len(result.bars)) == (540, 540)
    assert result.eligibility() is None and result.scope.currency == "USDT"
    assert provider.history_snapshot("ETH", "4h")[0] is result
    assert len(requests) == 1

    def ban(request):
        requests.append(str(request.url))
        return httpx.Response(418, headers={"retry-after": "600"})

    blocked = BinanceVision(tmp_path / "blocked", clock=clock, transport=httpx.MockTransport(ban))
    assert blocked.history_snapshot("BTC", "4h") == (None, ErrorCode.RATE_LIMIT)
    assert blocked.history_snapshot("ETH", "1h") == (None, ErrorCode.COOLDOWN)
    assert len(requests) == 2
