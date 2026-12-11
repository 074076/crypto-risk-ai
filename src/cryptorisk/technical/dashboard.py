"""Responsive, read-only technical research workspace."""

from dataclasses import asdict, fields
from datetime import UTC, datetime, timedelta
from math import sin

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.live import ATTRIBUTION, HISTORY_IDS, KNOWN_ASSETS
from cryptorisk.models import Candle, Origin
from cryptorisk.technical import VERSION
from cryptorisk.technical.binance_vision import TERMS
from cryptorisk.technical.evidence import latest_status, retired_at, revision_delta, summarize
from cryptorisk.technical.indicators import Parameters, calculate
from cryptorisk.technical.inputs import (
    INTERVALS,
    Bar,
    Scope,
    Series,
    aggregate,
    aligned_as_of,
    from_coinlore,
)
from cryptorisk.technical.structure import Rules, analyze

OVERLAYS = {
    "Confirmed swings": lambda kind: kind.startswith(("Swing ", "Higher ", "Lower ", "Equal ")),
    "Reaction zones": lambda kind: (
        kind in {"Support zone", "Resistance zone", "Demand reaction zone", "Supply reaction zone"}
    ),
    "Trendlines": lambda kind: kind in {"Ascending support line", "Descending resistance line"},
    "Fibonacci levels": lambda kind: kind == "Fibonacci and range references",
    "Breakouts and retests": lambda kind: any(
        word in kind.lower() for word in ("breakout", "breakdown", "trap", "retest window")
    ),
    "BOS and CHoCH": lambda kind: "BOS" in kind or "CHoCH" in kind or "structural breach" in kind,
    "FVG and order blocks": lambda kind: "FVG candidate" in kind or kind == "Order block candidate",
    "Sweeps and Wyckoff": lambda kind: "sweep" in kind.lower() or "Wyckoff" in kind,
}

COLORS = ("#66e0bc", "#ffe085", "#a9a7ff", "#f3a4d7", "#93d2ff", "#e1b486")


def synthetic(asset: str) -> Series:
    """Deterministic educational sample, with no provider calls."""
    end = datetime(2026, 1, 1, tzinfo=UTC)
    start = end - timedelta(days=365)
    bars = []
    for i in range(365):
        stamp = start + timedelta(days=i)
        value = 125 + 12 * sin(i * 0.21) + 6 * sin(i * 0.53) + 0.04 * i + (5 if i % 37 == 0 else 0)
        opening = value + sin(i) * 2
        low, high = min(value, opening) - 1, max(value, opening) + 1
        candle = Candle(
            start=stamp,
            open=f"{opening:.5f}",
            high=f"{high:.5f}",
            low=f"{low:.5f}",
            close=f"{value:.5f}",
            volume=800 + 45 * (i % 17),
        )
        close = stamp + timedelta(days=1)
        bars.append(Bar(candle, close, close, close, (f"synthetic-{asset}-{i}",)))
    scope = Scope(
        f"technical-demo-{asset}",
        asset,
        f"demo-{asset}",
        "Offline fixture",
        "Synthetic",
        "Demo units",
        "Synthetic units",
        86400,
        Origin.SYNTHETIC,
        True,
        "fixture-v1",
        "synthetic",
        False,
    )
    return Series(scope, start, end, end, tuple(bars))


@st.cache_data(ttl=900, max_entries=8, show_spinner=False)
def _evaluate(series, parameters, rules, methodology):
    if methodology != VERSION:
        raise ValueError("Invalid methodology cache key")
    study = calculate(series, parameters)
    return study, analyze(study, rules)


def _settings():
    defaults = Parameters()
    rules = Rules()
    with st.expander("Indicator and pattern settings"):
        with st.form("technical-parameters"):
            averages = st.text_input(
                "Moving-average periods (comma separated)", "9, 20, 21, 50, 100, 200"
            )
            lengths = {}
            for field in fields(defaults):
                if field.name == "averages":
                    continue
                label = {
                    "k": "Stochastic %K",
                    "d": "Stochastic %D",
                    "deviations": "Bollinger deviation multiplier",
                    "fast": "MACD fast EMA",
                    "slow": "MACD slow EMA",
                    "signal": "MACD signal EMA",
                    "bands": "Bollinger period",
                    "atr": "ATR period",
                    "rsi": "RSI period",
                }.get(field.name, field.name.title())
                value = getattr(defaults, field.name)
                lengths[field.name] = st.number_input(
                    label,
                    min_value=0.1 if field.name == "deviations" else 2,
                    max_value=10.0 if field.name == "deviations" else 250,
                    value=value,
                )
            settings = {}
            for field in fields(rules):
                value = getattr(rules, field.name)
                label = {
                    "tolerance": "Price tolerance (fraction)",
                    "volume_ratio": "Minimum relative volume (0 disables filter)",
                    "gap_atr": "Minimum FVG size (ATR multiple)",
                    "spacing": "Minimum pivot bar separation",
                    "atr_tolerance": "ATR tolerance multiplier",
                }.get(field.name, field.name.replace("_", " ").title())
                if isinstance(value, tuple):
                    settings[field.name] = st.text_input(label, ", ".join(map(str, value)))
                else:
                    settings[field.name] = st.number_input(
                        label,
                        min_value=0.0 if isinstance(value, float) else 1,
                        max_value=25.0 if isinstance(value, float) else 250,
                        value=value,
                    )
            if st.form_submit_button("Apply research settings"):
                try:
                    parameters = Parameters(
                        averages=tuple(int(x.strip()) for x in averages.split(",")), **lengths
                    )
                    for name in ("retracements", "extensions"):
                        settings[name] = tuple(
                            float(x.strip()) for x in settings[name].split(",") if x.strip()
                        )
                    configured = Rules(**settings)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.session_state["technical_parameters"] = parameters, configured
    return st.session_state.get("technical_parameters", (defaults, rules))


def _chart(height):
    figure = go.Figure()
    figure.update_layout(
        height=height,
        margin={"l": 5, "r": 10, "t": 15, "b": 30},
        xaxis_rangeslider_visible=False,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#101c26",
        legend={"orientation": "h", "y": 1.02, "font": {"size": 11}},
        yaxis={"side": "right"},
        dragmode="pan",
    )
    return figure


def chart_line(clock, values, step):
    """Use the same discontinuous grid for every line and histogram."""
    xs, ys = [], []
    for i, (timestamp, value) in enumerate(zip(clock, values, strict=True)):
        if i and timestamp - clock[i - 1] != step:
            xs.append(clock[i - 1] + step)
            ys.append(None)
        xs.append(timestamp)
        ys.append(value)
    return xs, ys


def projection_end(event, segment_ends, retired):
    terminal = retired.get(event.id)
    end = segment_ends[event.confirmed]
    return min(end, terminal.confirmed) if terminal else end


def _plots(study, events, count, rules, *, licensed=False):
    source = study.source
    step = timedelta(seconds=source.scope.interval)
    window_start = source.end - count * step
    first = next(
        (i for i, bar in enumerate(source.bars) if bar.start >= window_start), len(source.bars)
    )
    visible = slice(first, None)
    bars = source.bars[visible]
    if not bars:
        st.info("No eligible bars in the selected display window.")
        return
    clock = [bar.start for bar in bars]
    indicators = study.indicators

    overlays = st.multiselect(
        "Price overlays", tuple(OVERLAYS), default=("Confirmed swings", "Reaction zones")
    )
    lines = st.multiselect(
        "Indicator overlays",
        [
            name
            for name in indicators
            if name.startswith(("SMA ", "EMA ", "Bollinger "))
            and not (" slope" in name or " distance" in name)
        ],
        default=[
            name
            for name in ("EMA 21", "EMA 50")
            if name in indicators and indicators[name].valid_count
        ],
    )
    figure = _chart(460)
    figure.add_trace(
        go.Candlestick(
            x=clock,
            open=[float(b.candle.open) for b in bars],
            high=[float(b.candle.high) for b in bars],
            low=[float(b.candle.low) for b in bars],
            close=[float(b.candle.close) for b in bars],
            name=study.source.scope.asset,
            increasing_line_color="#65e0bb",
            decreasing_line_color="#ff838e",
        )
    )
    for n, name in enumerate(lines):
        xs, ys = chart_line(clock, indicators[name].values[visible], step)
        figure.add_scatter(
            x=xs,
            y=ys,
            name=name,
            mode="lines",
            connectgaps=False,
            line={"color": COLORS[n % len(COLORS)], "width": 1.2},
        )
    visible_events = [
        item
        for item in events
        if item.confirmed >= clock[0] and any(OVERLAYS[label](item.kind) for label in overlays)
    ][-45:]
    segment_ends = {bar.end: segment[-1].end for segment in source.segments() for bar in segment}
    retired = retired_at(events)
    for event in visible_events:
        stop = projection_end(event, segment_ends, retired)
        if not event.price:
            continue
        if len(event.price) == 5 and event.kind.endswith(" line"):
            step = timedelta(seconds=event.interval)
            _, last, slope, _, delay = event.price
            current = last + slope * (delay + 1)
            figure.add_shape(
                type="line",
                x0=event.confirmed,
                x1=stop,
                y0=current,
                y1=current + slope * ((stop - event.confirmed) / step),
                line_color="#93d2ff",
            )
        elif event.kind == "Fibonacci and range references":
            for level in event.price:
                figure.add_shape(
                    type="line",
                    x0=event.confirmed,
                    x1=stop,
                    y0=level,
                    y1=level,
                    opacity=0.25,
                    line_dash="dot",
                )
        elif (
            event.kind.endswith("zone")
            or "FVG candidate" in event.kind
            or event.kind == "Order block candidate"
        ) and len(event.price) == 2:
            figure.add_shape(
                type="rect",
                x0=event.confirmed,
                x1=stop,
                y0=event.price[0],
                y1=event.price[1],
                line_width=0,
                fillcolor="rgba(102,224,188,.17)",
            )
        figure.add_scatter(
            x=[event.confirmed],
            y=[event.price[0]],
            mode="markers",
            showlegend=False,
            marker={
                "size": 7,
                "color": "#93d2ff" if event.state == "provisional" else "#e1b486",
                "symbol": "circle-open" if event.state == "provisional" else "circle",
            },
            hovertext=[
                f"{event.kind}<br>Observed {event.observed:%Y-%m-%d %H:%M} UTC"
                f"<br>Logical confirmation {event.confirmed:%Y-%m-%d %H:%M} UTC"
                f"<br>Recorded availability {event.available:%Y-%m-%d %H:%M} UTC"
                f"<br>State {event.state}"
            ],
            hoverinfo="text",
        )
    figure.update_yaxes(title=study.source.scope.currency)
    config = {"displaylogo": False, "modeBarButtonsToRemove": ["toImage"] if licensed else []}
    st.plotly_chart(figure, config=config, key="technical-price")
    st.caption(
        "Markers use logical confirmation time. Open circles are provisional. Hover for the original observation and recorded availability."
    )
    panel = st.radio(
        "Indicator panel",
        ("RSI", "MACD", "ADX and ATR", "Volume", "Stochastic RSI", "Momentum"),
        horizontal=True,
    )
    names = {
        "RSI": ("RSI",),
        "MACD": ("MACD", "MACD signal", "MACD histogram"),
        "ADX and ATR": ("ADX", "+DI", "-DI", "ATR percentage"),
        "Volume": ("Relative volume", "OBV"),
        "Stochastic RSI": ("Stochastic RSI", "Stochastic K", "Stochastic D"),
        "Momentum": ("ROC", "Momentum"),
    }[panel]
    if panel == "Volume" and study.source.scope.volume_unit:
        volume = _chart(190)
        volume.add_bar(
            x=clock,
            y=[float(b.candle.volume) for b in bars],
            name=study.source.scope.volume_unit,
            marker_color="#456e81",
        )
        st.plotly_chart(volume, config=config, key="technical-volume")
    for unit in dict.fromkeys(indicators[name].unit for name in names if name in indicators):
        chart = _chart(240)
        for n, name in enumerate(names):
            if name not in indicators or indicators[name].unit != unit:
                continue
            vals = indicators[name].values[visible]
            if not any(value is not None for value in vals):
                st.caption(f"{name} unavailable in this window.")
                continue
            xs, ys = chart_line(clock, vals, step)
            if name == "MACD histogram":
                chart.add_bar(x=xs, y=ys, name=name, marker_color="#547d8f")
            else:
                chart.add_scatter(
                    x=xs,
                    y=ys,
                    mode="lines",
                    name=name,
                    connectgaps=False,
                    line={"color": COLORS[n]},
                )
        if chart.data:
            if panel == "RSI":
                for level in (rules.oversold, 50, rules.overbought):
                    chart.add_hline(y=level, line_dash="dot", opacity=0.36)
            chart.update_yaxes(title=unit)
            st.plotly_chart(chart, config=config, key=f"technical-panel-{panel}-{unit}")
    if panel == "Volume" and not study.source.scope.volume_unit:
        st.info("Volume analysis requires compatible measurements.")


def _daily_weekly(daily, series, parameters, rules, study, events, interval):
    st.caption("Trend, momentum, volatility and structure use each timeframe's own eligible bars.")
    try:
        weekly = series if interval == "1 week" else aggregate(daily, INTERVALS["1w"])
        weekly_issue = weekly.eligibility()
        last_week = aligned_as_of(weekly, daily.cutoff, daily) if not weekly_issue else None
        if last_week:
            daily_result, daily_events = (
                (study, events)
                if interval == "1 day"
                else _evaluate(daily, parameters, rules, VERSION)
            )
            weekly_result, weekly_events = (
                (study, events)
                if interval == "1 week"
                else _evaluate(weekly, parameters, rules, VERSION)
            )
            st.write(
                f"Weekly · closed {last_week.end:%Y-%m-%d %H:%M UTC}, "
                f"available {max(last_week.available, last_week.retrieved):%Y-%m-%d %H:%M UTC}."
            )
            topics = {"Trend", "Momentum", "Volatility", "Market structure"}
            daily_items = {item.topic: item for item in summarize(daily_result, daily_events)}
            weekly_items = {item.topic: item for item in summarize(weekly_result, weekly_events)}
            st.table(
                [
                    {
                        "Evidence": topic,
                        "Daily": f"{day.finding} {day.qualification}",
                        "Weekly": f"{week.finding} {week.qualification}",
                    }
                    for topic, day in daily_items.items()
                    if topic in topics
                    for week in (weekly_items[topic],)
                ]
            )
            for period in (100, 200):
                result = weekly_result.indicators.get(f"EMA {period}")
                if result and result.values[-1] is None:
                    st.caption(f"Weekly EMA {period} unavailable at the latest eligible bar.")
        else:
            st.write(weekly_issue or "No compatible weekly bar at the daily information cutoff.")
    except ValueError as exc:
        st.write(str(exc))
    st.write(
        "4h, 1h and 15m are unavailable for this USD reference. No combined directional score."
    )


def show_technical(service, vision=None):
    st.title("Technical Analysis")
    st.caption("Charts and confirmed price-action candidates for local research")
    sources = ["CoinLore local history", "Synthetic demonstration"]
    if vision is not None:
        sources.append("Binance Vision noncommercial research")
    choice = st.radio(
        "Data source", sources, horizontal=True, index=0 if service is not None else 1
    )
    asset = st.radio("Asset", ["BTC", "ETH"], horizontal=True)
    intraday = {"4 hours": "4h", "1 hour": "1h", "15 minutes": "15m"}
    noncommercial = choice == "Binance Vision noncommercial research"
    interval = st.radio(
        "Timeframe",
        list(intraday) if noncommercial else ["1 day", "1 week", *intraday],
        horizontal=True,
    )
    count = st.selectbox("Display window (bars)", [30, 90, 180, 365], index=1)
    if noncommercial:
        if st.get_option("server.address") not in {"localhost", "127.0.0.1", "::1"}:
            st.info("Binance Vision research requires a loopback server.")
            return
        st.markdown(
            f"Binance Vision Spot · {asset}/USDT · Local noncommercial data science evaluation. "
            f"[Dataset terms]({TERMS}) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)"
        )
        if not st.checkbox("Use for local noncommercial research"):
            return
        if st.button("Load 90-day exchange history"):
            st.session_state["technical_binance_key"] = asset, interval
        if st.session_state.get("technical_binance_key") != (asset, interval):
            return
        with st.spinner("Reading closed Binance Vision Spot candles"):
            series, error = vision.history_snapshot(asset, intraday[interval])
        if error:
            st.warning(f"Binance Vision history status: {error.value}.")
        if series is None:
            return
    elif interval in intraday:
        st.info(
            "This intraday interval requires 90 calendar days of approved closed OHLCV. No eligible feed is configured for this source."
        )
        return
    elif choice == "Synthetic demonstration":
        series = synthetic(asset)
        st.warning(
            "Synthetic demonstration. Prices, volumes and events are fabricated educational examples."
        )
    else:
        if service is None or st.get_option("server.address") not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            st.info(
                "Enable the existing loopback CoinLore local evaluation to load approved daily observations."
            )
            return
        key = next(key for key in HISTORY_IDS if KNOWN_ASSETS[key][0] == asset)
        st.button("Read provider cache")
        snapshot, error = service.history_snapshot(key, 365)
        if error:
            st.warning(f"CoinLore history status: {error.value}.")
        if snapshot is None:
            return
        cutoff = max(
            [
                snapshot.window.end,
                *(event.receipt.retrieved_at for event in snapshot.events),
                *(event.revision.available_at for event in snapshot.events),
            ]
        )
        try:
            series = from_coinlore(snapshot, min(cutoff, datetime.now(UTC)))
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.markdown(
            f"Daily USD aggregate reference data from [CoinLore]({ATTRIBUTION}). Retrospective analysis."
        )
    daily = series
    if interval == "1 week":
        try:
            series = aggregate(series, INTERVALS["1w"])
        except ValueError as exc:
            st.info(str(exc))
            return
    st.caption(
        f"{series.scope.instrument} · {series.scope.origin.value} · {len(series.bars)}/{series.expected} closed bars "
        f"({series.coverage:.1%}) · Information cutoff {series.cutoff:%Y-%m-%d %H:%M UTC}."
    )
    for warning in series.warnings:
        st.warning(warning)
    if reason := series.eligibility():
        st.warning(reason)
        return
    st.caption(
        f"Latest closed bar {series.bars[-1].end:%Y-%m-%d %H:%M UTC} · "
        f"Last observed receipt {max(bar.retrieved for bar in series.bars):%Y-%m-%d %H:%M UTC}."
    )
    parameters, rules = _settings()
    study, events = _evaluate(series, parameters, rules, VERSION)
    if series.scope.origin == Origin.OBSERVED:
        comparison_key = (
            series.scope.dataset,
            series.scope.interval,
            series.start,
            series.end,
            parameters,
            rules,
        )
        previous = st.session_state.get("technical_previous_evidence")
        if previous and previous[0][:2] == comparison_key[:2] and previous[0][2] != series.start:
            st.info(
                "The history start moved. Indicator seeds and event IDs use this new calculation window."
            )
        if previous and previous[0] == comparison_key and previous[1] != series.scope.snapshot:
            removed, added = revision_delta(previous[2], events)
            if removed or added:
                st.warning(
                    "Provider snapshot changed. Earlier signal versions remain identifiable by their original IDs."
                )
                st.write(
                    {"Removed or superseded IDs": removed[-30:], "New version IDs": added[-30:]}
                )
        st.session_state["technical_previous_evidence"] = (
            comparison_key,
            series.scope.snapshot,
            events,
        )
    _plots(study, events, count, rules, licensed=noncommercial)
    st.subheader("Technical evidence")
    with st.expander("Timeframe evidence"):
        if noncommercial:
            st.info(
                "Intraday Spot USDT evidence is specific to the selected venue, pair and interval. The daily/weekly comparison is available from the separate CoinLore USD view."
            )
        else:
            _daily_weekly(daily, series, parameters, rules, study, events, interval)

    st.table([asdict(row) for row in summarize(study, events)])
    st.info(
        "Trade VWAP and volume profile require approved trade-level base quantities. The active candle feed does not provide them."
    )
    with st.expander("Indicator eligibility"):
        latest_segment = tuple(series.segments())[-1]
        latest_available = max(max(bar.available, bar.retrieved) for bar in latest_segment)
        st.caption(
            f"Observation {series.bars[-1].start:%Y-%m-%d %H:%M UTC} · "
            f"Latest contiguous prefix available {latest_available:%Y-%m-%d %H:%M UTC} · Methodology {VERSION}."
        )
        st.json(asdict(parameters), expanded=False)
        st.dataframe(
            [
                {
                    "Indicator": result.name,
                    "Units": result.unit,
                    "Warm-up": result.warmup,
                    "Eligible results": result.valid_count,
                    "Latest result": result.values[-1],
                    "Status": latest_status(
                        result, len(latest_segment), len(latest_segment) < len(series.bars)
                    ),
                }
                for result in study.indicators.values()
            ],
            hide_index=True,
        )
    st.subheader("Chronological signals")
    st.caption(
        "Confirmed time is the earliest candle-sequence confirmation. Availability includes the recorded provider acquisition."
    )
    resolutions = retired_at(events)
    rows = [
        {
            "Event": event.kind,
            "Observation (UTC)": event.observed,
            "Confirmation (UTC)": event.confirmed,
            "Available (UTC)": event.available,
            "Acquired (UTC)": event.acquired,
            "State": event.state,
            "Later resolution": resolutions[event.id].kind if event.id in resolutions else "",
            "Prices": ", ".join(f"{x:.6g}" for x in event.price),
            "ID": event.id,
            "Parent": event.parent,
            "Evidence": event.evidence,
            "Input revisions": ", ".join(event.references),
            "Input prefix": event.prefix,
        }
        for event in events[-75:]
    ]
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.info("No confirmed events for these settings.")
    st.caption(f"Methodology {VERSION}. Results describe eligible past observations.")
