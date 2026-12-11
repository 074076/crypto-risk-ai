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
