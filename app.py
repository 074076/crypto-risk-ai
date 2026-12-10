"""Streamlit entry point for the CryptoRisk AI market workspace."""

from importlib.metadata import version

import duckdb
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from cryptorisk.market import DEMO_CLOCK, DEMO_DATASET, daily_window, freshness, refresh, seed_demo
from cryptorisk.models import ErrorCode, Origin
from cryptorisk.providers import REGISTRY
from cryptorisk.settings import Settings
from cryptorisk.store import MarketStore, StoreConflict, utc_now

st.set_page_config(page_title="CryptoRisk AI", layout="wide", page_icon="◈")

ERROR_MESSAGES = {
    ErrorCode.UNAPPROVED: "Live access requires an approved provider record.",
    ErrorCode.TIMEOUT: "The provider request timed out. Previously stored data is preserved.",
    ErrorCode.NETWORK: "The network or proxy could not reach this provider.",
    ErrorCode.COOLDOWN: "This provider is cooling down across all date ranges.",
    ErrorCode.RATE_LIMIT: "The provider limited requests. Try again after the refresh cooldown.",
    ErrorCode.OUTAGE: "The provider did not respond successfully after retries.",
    ErrorCode.RESPONSE: "The provider rejected the request or returned an unsupported response.",
    ErrorCode.SCHEMA: "The response did not match the candle schema.",
    ErrorCode.NO_DATA: "The provider supplied no eligible closed candles for this period.",
    ErrorCode.STORAGE: "Market storage could not be read or updated. Check the local database.",
}

st.html("""
<style>
.block-container {max-width: 1420px; padding-top: 2.4rem; padding-bottom: 2rem;}
[data-testid="stSidebar"] {border-right: 1px solid #253745;}
[data-testid="stMetric"] {min-width: 0;}
[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; letter-spacing: -.02em;}
[data-testid="stAlert"] {font-size: .95rem;}
[data-testid="stPlotlyChart"] {border-radius: .5rem;}
</style>
""")


@st.cache_resource
def open_store(path, origin):
    return MarketStore(path, origin)


def format_time(value):
    return value.strftime("%Y-%m-%d %H:%M UTC") if value else "—"


def base_figure(height, price_axis):
    figure = go.Figure()
    figure.update_layout(
        height=height,
        margin={"t": 14, "l": 20, "r": 10, "b": 35},
        paper_bgcolor="#111B24",
        plot_bgcolor="#111B24",
        font={"color": "#C9D9E1"},
        showlegend=False,
        hovermode="x unified",
        dragmode="pan",
        xaxis={"gridcolor": "#253745", "rangeslider": {"visible": False}, "fixedrange": False},
        yaxis={"gridcolor": "#253745", "side": "right", "title": price_axis, "fixedrange": False},
    )
    return figure


def render_charts(candles, demo):
    timestamps = [item.start for item in candles]
    colors = ["#64E5B5" if item.close >= item.open else "#F78888" for item in candles]
    ohlc = base_figure(420, "USD")
    ohlc.add_trace(
        go.Candlestick(
            x=timestamps,
            open=[float(item.open) for item in candles],
            high=[float(item.high) for item in candles],
            low=[float(item.low) for item in candles],
            close=[float(item.close) for item in candles],
            increasing={"line": {"color": "#64E5B5"}},
            decreasing={"line": {"color": "#F78888"}},
            name="Synthetic BTC/USD" if demo else "BTC/USD",
        )
    )
    volume = base_figure(220, "BTC")
    volume.add_trace(
        go.Bar(
            x=timestamps,
            y=[float(item.volume) for item in candles],
            marker_color=colors,
            name="Synthetic volume" if demo else "Volume",
        )
    )
    if demo:
        for figure in (ohlc, volume):
            figure.add_annotation(
                text="SYNTHETIC DATA",
                xref="paper",
                yref="paper",
                x=0.01,
                y=0.98,
                showarrow=False,
                font={"color": "#F2CD92", "size": 12},
                bgcolor="#26313A",
                borderpad=5,
            )
    config = {"displaylogo": False, "modeBarButtonsToRemove": ["toImage"]}
    st.plotly_chart(ohlc, config=config, key="daily-candlesticks")
    st.subheader("Volume", anchor=False)
    st.plotly_chart(volume, config=config, key="daily-volume")


def main():
    try:
        settings = Settings.from_env()
    except ValidationError:
        st.error("Invalid application settings. Choose coinbase or kraken and check local paths.")
        return
    with st.sidebar:
        st.title("CryptoRisk AI", anchor=False)
        st.caption(f"Market research workspace · v{version('cryptorisk-ai')}")
        demo = st.radio("Data mode", ["Live", "Offline demo"]) == "Offline demo"
        period = st.selectbox(
            "Date range", [7, 30, 90, 365], index=1, format_func=lambda n: f"{n} days"
        )
        st.divider()
        st.caption("Spot market · Daily candles · UTC")
    now = utc_now()
    anchor = DEMO_CLOCK if demo else now
    window = daily_window(anchor, period)
    origin = Origin.SYNTHETIC if demo else Origin.OBSERVED
    dataset = DEMO_DATASET if demo else REGISTRY[settings.provider].dataset
    source = "Synthetic demonstration" if demo else REGISTRY[settings.provider].label
    st.title("BTC / USD", anchor=False)
    st.caption(f"Bitcoin / US Dollar · {source} · Daily OHLCV")
    approval = settings.approval(now) if not demo else None
    if demo:
        st.info(
            "Offline demo · Synthetic prices and volumes. These are not actual market observations."
        )
    elif approval is None:
        st.warning(
            "Live data unavailable. This venue has no active local approval record. "
            "Select Offline demo to inspect the dashboard with synthetic data."
        )
        return
    if approval and approval.scope == "local_smoke":
        st.warning("Authorized local verification · Production use is pending approval.")
    try:
        store = open_store(settings.database(origin, approval), origin)
        if demo:
            seed_demo(store)
        elif st.button("Refresh market data", type="primary"):
            result = refresh(settings, store, window)
            if result.error:
                st.error(ERROR_MESSAGES[result.error])
            elif result.cached:
                st.caption("Showing stored data during the provider cooldown.")
            if result.next_request_at:
                st.caption(
                    f"Next provider request allowed at {format_time(result.next_request_at)}."
                )
        cutoff = DEMO_CLOCK if demo else utc_now()
        snapshot = store.snapshot(dataset, window, cutoff)
    except (duckdb.Error, OSError, StoreConflict):
        st.error(ERROR_MESSAGES[ErrorCode.STORAGE])
        return

    if not demo and snapshot.latest_attempt and snapshot.latest_attempt.error:
        st.warning(ERROR_MESSAGES[snapshot.latest_attempt.error])
    success = snapshot.last_success.retrieved_at if snapshot.last_success else None
    state = "Synthetic" if demo else freshness(snapshot, cutoff)
    expected = snapshot.expected_count
    quoted_close = f"${snapshot.candles[-1].close:,.2f}" if snapshot.candles else "—"
    labels = st.columns(4)
    labels[0].metric("Synthetic close" if demo else "Latest close", quoted_close)
    labels[1].metric("Data freshness", state)
    labels[2].metric("Eligible daily candles", f"{snapshot.eligible_count} / {expected}")
    labels[3].metric("Missing intervals", f"{len(snapshot.missing)}")
    st.caption(
        f"UTC window: {window.start.date()} to {window.end.date()} (end excluded) · "
        f"Last successful refresh: {format_time(success)}"
    )
    availability = (
        "Offline"
        if demo
        else (
            "Refresh failed"
            if snapshot.latest_attempt and snapshot.latest_attempt.error
            else "Response recorded"
            if snapshot.latest_attempt
            else "Awaiting first refresh"
        )
    )
    st.caption(
        f"Provider availability: {availability} · Coverage: {snapshot.coverage_percent:.1f}% "
        f"({snapshot.completeness}) · Quality: {snapshot.quality}"
    )
    st.caption(
        f"Latest eligible UTC candle: {format_time(snapshot.latest_market_timestamp)} · "
        f"Last confirmation of that candle: {format_time(snapshot.last_confirmation)}"
    )
    if not snapshot.analytically_eligible:
        st.caption("This window does not qualify as complete analytical input.")
    if snapshot.quarantined:
        st.warning(
            f"{len(snapshot.quarantined)} quarantined intervals, "
            f"including {len(snapshot.conflicting)} conflicts. Prior observations remain recorded "
            "and affected candles are excluded until revalidated."
        )
    if state == "Stale":
        st.warning("This view shows stored data beyond the freshness allowance.")
    if snapshot.candles:
        render_charts(snapshot.candles, demo)
    else:
        st.info(
            "No eligible candles for the selected dates. Check the provider and refresh status."
        )
    with st.expander("Data source and methodology"):
        if approval:
            st.text(approval.attribution)
            st.text(REGISTRY[settings.provider].endpoint)
            latest_event = next(
                (event for event in reversed(snapshot.events) if event.revision.candle is not None),
                None,
            )
            if latest_event:
                st.caption(
                    "Latest displayed candle retrieved at "
                    f"{format_time(latest_event.receipt.retrieved_at)}"
                )
        st.write(
            "Bars cover one UTC day. Only closed, validated candles are displayed. "
            "Missing intervals stay empty. Volume is measured in BTC, and prices are in fiat USD."
        )
        if not demo:
            st.write(
                "For this live feed, timing evidence establishes availability at successful "
                "retrieval. An old candle retrieved today does not prove historical availability."
            )
        if snapshot.quarantined:
            st.text(
                "Quarantined: "
                + ", ".join(
                    f"{item.start.date()} ({item.reason.value})" for item in snapshot.quarantined
                )
            )
        if snapshot.missing:
            st.text(", ".join(day.strftime("%Y-%m-%d") for day in snapshot.missing))


main()
