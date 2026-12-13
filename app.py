"""Streamlit entry point for the CryptoRisk AI market workspace."""

import os
from importlib.metadata import version

import duckdb
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from cryptorisk.behaviour.dashboard import show_behaviour
from cryptorisk.behaviour.sentiment import AlternativeMe
from cryptorisk.crisis.dashboard import show_crisis
from cryptorisk.intelligence.dashboard import SECTIONS, show_intelligence
from cryptorisk.kraken_stream import start_kraken_stream
from cryptorisk.live import ATTRIBUTION, HISTORY_IDS, KNOWN_ASSETS, POLL_SECONDS, CoinLoreEvaluation
from cryptorisk.macro.dashboard import show_geopolitics, show_macro
from cryptorisk.market import DEMO_CLOCK, DEMO_DATASET, daily_window, freshness, refresh, seed_demo
from cryptorisk.models import ErrorCode, Origin
from cryptorisk.onchain.dashboard import show_onchain
from cryptorisk.operations.dashboard import WORKSPACE, show_operations
from cryptorisk.participation.dashboard import show_participation
from cryptorisk.predictive.acquisition_ui import maintain_public, show_acquisition
from cryptorisk.predictive.dashboard import LAB, show_lab
from cryptorisk.providers import REGISTRY
from cryptorisk.quant.dashboard import show_portfolio
from cryptorisk.settings import Settings
from cryptorisk.store import MarketStore, StoreConflict, utc_now
from cryptorisk.technical.binance_vision import BinanceVision
from cryptorisk.technical.dashboard import show_technical

st.set_page_config(page_title="CryptoRisk AI", layout="wide", page_icon="◈")

WORKSPACES = (
    "Global Market Overview",
    "Technical and Price Action Analysis",
    "Investor Psychology",
    "Retail versus Institutional Intelligence",
    "Fear and Greed Analysis",
    "Derivatives Intelligence",
    "Blockchain Intelligence",
    "Global Macroeconomics",
    "Government and Geopolitics",
    "Financial Crisis Laboratory",
    "Portfolio Risk Analytics",
    "Market Regime Analysis",
    "Research Indices",
    LAB,
    "AI Market Intelligence",
    "Data Sources and Methodology",
)
WORKSPACE_ROUTES = {
    "Technical and Price Action Analysis": "Technical Analysis",
    "Portfolio Risk Analytics": "Portfolio",
    "Retail versus Institutional Intelligence": "Market Participation Intelligence",
    "Derivatives Intelligence": "Market Participation Intelligence",
    "Fear and Greed Analysis": "Investor Psychology",
    "AI Market Intelligence": "CryptoRisk AI Assistant",
}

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


def render_charts(candles, demo, pair="BTC/USD", volume_unit="BTC"):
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
            name=f"Synthetic {pair}" if demo else pair,
        )
    )
    volume = base_figure(220, volume_unit)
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


@st.cache_resource
def coinlore_evaluation(directory, spacing_seconds):
    return CoinLoreEvaluation(directory, spacing_seconds=spacing_seconds)


@st.cache_resource
def binance_vision_evaluation(directory):
    return BinanceVision(directory)


@st.cache_resource
def alternative_me_evaluation(directory):
    return AlternativeMe(directory)


def display_number(value, format_spec, suffix=""):
    return f"{value:{format_spec}}{suffix}" if value is not None else "—"


@st.fragment(run_every=POLL_SECONDS)
def quote_panel(service):
    st.button("Check quotes", help="Uses the shared provider budget.")
    view = service.current_quotes()
    if view.error:
        st.warning(f"CoinLore refresh failed ({view.error.value}). Any displayed batch is cached.")
    batch = view.batch
    if batch is None:
        st.info("Waiting for a validated CoinLore quote batch.")
        if view.next_request_at:
            st.caption(f"Next provider request: {format_time(view.next_request_at)}")
        return
    now = utc_now()
    age = max(0, round((now - batch.sourced_at).total_seconds()))
    st.caption(
        f"Connection: {'Degraded' if view.error else 'Response verified'} · "
        f"Provider snapshot: {batch.sourced_at.isoformat()} · "
        f"Last acquisition: {format_time(batch.retrieved_at)} · Source age: {age}s"
    )
    if batch.stale(now):
        st.warning("Provider quotes are stale.")
    if len(batch.rows) != len(KNOWN_ASSETS):
        st.warning("CoinLore returned a partial asset list. Missing quotes remain unavailable.")
    st.table(
        [
            {
                "Asset": row.symbol,
                "Price (USD)": display_number(row.price, ",.6g"),
                "24h change": display_number(row.change_24h, "+.2f", "%"),
                "24h volume (USD)": display_number(row.volume_usd_24h, ",.0f"),
                "Market cap (USD)": display_number(row.market_cap_usd, ",.0f"),
                "Instrument": row.instrument,
            }
            for row in batch.rows
        ]
    )


@st.fragment(run_every=30)
def history_panel(service, period):
    st.subheader("Closed daily history", anchor=False)
    asset_id = st.selectbox(
        "Historical asset", HISTORY_IDS, format_func=lambda k: KNOWN_ASSETS[k][0]
    )
    snapshot, error = service.history_snapshot(asset_id, period)
    if error:
        st.warning(f"Historical acquisition: {error.value.replace('_', ' ')}.")
    if not snapshot:
        st.info("Waiting for an eligible history acquisition.")
        return
    st.caption(
        f"Coverage: {snapshot.eligible_count}/{snapshot.expected_count} · "
        f"Missing: {len(snapshot.missing)} · Quarantined: {len(snapshot.quarantined)} · "
        f"Last successful acquisition: {format_time(snapshot.last_successful_acquisition)}"
    )
    if snapshot.candles:
        render_charts(snapshot.candles, False, f"{KNOWN_ASSETS[asset_id][0]}/USD reference", "USD")


def show_coinlore(settings, period):
    if st.get_option("server.address") not in {"127.0.0.1", "::1", "localhost"}:
        st.error("CoinLore evaluation requires a loopback-only Streamlit server.")
        return
    st.title("Live Market Overview", anchor=False)
    st.caption("CoinLore reference prices · Fiat USD · Near-real-time polling every 3 minutes")
    st.info("Local evaluation. Streaming and production use await approval.")
    st.markdown(f"Data provided by [CoinLore]({ATTRIBUTION}).")
    try:
        spacing = int(os.environ.get("CRYPTORISK_COINLORE_SPACING_SECONDS", "2"))
        service = coinlore_evaluation(settings.data_dir, spacing)
    except (ValueError, OSError):
        st.error(
            "Could not configure the local CoinLore service. Use request spacing of 2–60 seconds."
        )
        return
    quote_panel(service)
    history_panel(service, period)


@st.cache_resource
def kraken_evaluation():
    return start_kraken_stream()


@st.fragment(run_every=1)
def kraken_panel(service):
    if st.button("Reconnect ticker"):
        service.reconnect()
    status, ticks = service.view()
    st.write(f"Connection: {status}")
    if not ticks:
        st.info("Waiting for BTC/USD and ETH/USD ticker messages.")
    now = utc_now()
    render_rows = []
    for tick, confirmed in ticks:
        stale = not confirmed or tick.stale(now)
        if stale:
            st.warning(f"{tick.symbol} last price is stale or awaiting reconnection.")
        render_rows.append(
            {
                "Kraken spot pair": tick.symbol,
                "Last price (fiat USD)": str(tick.price),
                "Provider UTC": tick.source.isoformat(timespec="milliseconds"),
                "Receipt UTC": tick.received.isoformat(timespec="milliseconds"),
                "Status": "Stale" if stale else "Current",
            }
        )
    if render_rows:
        st.table(render_rows)


def show_kraken():
    if st.get_option("server.address") not in {"127.0.0.1", "::1", "localhost"}:
        st.error("Kraken evaluation requires a loopback-only Streamlit server.")
        return
    st.title("Kraken Streaming Ticker", anchor=False)
    st.caption("Kraken spot · BTC/USD and ETH/USD · Public WebSocket ticker")
    st.markdown("Local evaluation · Source: [Kraken](https://www.kraken.com/)")
    kraken_panel(kraken_evaluation())


def main():
    maintain_public()
    try:
        settings = Settings.from_env()
    except ValidationError:
        st.error("Invalid application settings. Choose coinbase or kraken and check local paths.")
        return
    with st.sidebar:
        st.title("CryptoRisk AI", anchor=False)
        st.caption(f"Market research workspace · v{version('cryptorisk-ai')}")
        modes = [
            *WORKSPACES,
            WORKSPACE,
            "Live",
            "Offline demo",
            "Portfolio",
            "Technical Analysis",
            "Market Participation Intelligence",
            "CryptoRisk AI Assistant",
            "Historical data acquisition",
        ]
        if os.environ.get("CRYPTORISK_COINLORE_LOCAL") == "1":
            modes.insert(0, "CoinLore live evaluation")
        if os.environ.get("CRYPTORISK_KRAKEN_LOCAL") == "1":
            modes.insert(0, "Kraken streaming evaluation")
        default_mode = modes[0] if modes[0].endswith("evaluation") else "Live"
        chosen = st.radio("Data mode", modes, index=modes.index(default_mode))
        mode = WORKSPACE_ROUTES.get(chosen, chosen)
        demo = mode == "Offline demo"
        if mode not in {
            "Kraken streaming evaluation",
            "Portfolio",
            "Technical Analysis",
            "Investor Psychology",
            "Market Participation Intelligence",
            "Blockchain Intelligence",
            "Global Macroeconomics",
            "Government and Geopolitics",
            "Financial Crisis Laboratory",
            *SECTIONS,
            LAB,
            "Historical data acquisition",
            "Data Sources and Methodology",
            WORKSPACE,
        }:
            period = st.selectbox(
                "Date range", [7, 30, 90, 365], index=1, format_func=lambda n: f"{n} days"
            )
        st.divider()
        if mode == "Kraken streaming evaluation":
            st.caption("Kraken spot ticker · USD · UTC")
        elif mode == "CoinLore live evaluation":
            st.caption("Aggregate reference market · Daily candles · UTC")
        elif mode not in {
            "Portfolio",
            "Technical Analysis",
            "Investor Psychology",
            "Market Participation Intelligence",
            "Blockchain Intelligence",
            "Global Macroeconomics",
            "Government and Geopolitics",
            "Financial Crisis Laboratory",
            *SECTIONS,
            LAB,
            "Historical data acquisition",
            "Data Sources and Methodology",
            WORKSPACE,
        }:
            st.caption("Spot market · Daily candles · UTC")
    if mode == WORKSPACE:
        show_operations(settings.data_dir)
        return
    if mode == "Data Sources and Methodology":
        st.title(mode, anchor=False)
        st.caption(
            "Review research methods, original publisher attribution and local permission scopes."
        )
        st.link_button(
            "Financial methodology",
            "https://github.com/074076/crypto-risk-ai/blob/main/METHODOLOGY.md",
        )
        st.link_button(
            "Data coverage and permissions",
            "https://github.com/074076/crypto-risk-ai/blob/main/DATA_SOURCES.md",
        )
        show_acquisition()
        return
    if mode == "Historical data acquisition":
        show_acquisition()
        return
    if mode == LAB:
        show_lab(settings.data_dir)
        return
    if mode in SECTIONS:
        service = None
        if os.environ.get("CRYPTORISK_COINLORE_LOCAL") == "1":
            try:
                spacing = int(os.environ.get("CRYPTORISK_COINLORE_SPACING_SECONDS", "2"))
                service = coinlore_evaluation(settings.data_dir, spacing)
            except (ValueError, OSError):
                st.info("CoinLore reference quotes are unavailable with the current settings.")
        show_intelligence(settings.data_dir, service, initial=mode, title=chosen)
        return
    if mode == "Financial Crisis Laboratory":
        show_crisis(settings.data_dir)
        return
    if mode == "Global Macroeconomics":
        show_macro(settings.data_dir)
        return
    if mode == "Government and Geopolitics":
        show_geopolitics(settings.data_dir)
        return
    if mode == "Blockchain Intelligence":
        service = None
        if os.environ.get("CRYPTORISK_COINLORE_LOCAL") == "1":
            try:
                spacing = int(os.environ.get("CRYPTORISK_COINLORE_SPACING_SECONDS", "2"))
                service = coinlore_evaluation(settings.data_dir, spacing)
            except (ValueError, OSError):
                st.warning("CoinLore cross-phase context is unavailable.")
        show_onchain(settings.data_dir, service)
        return
    if mode == "Market Participation Intelligence":
        show_participation(
            settings.data_dir,
            initial="Participation comparison"
            if chosen == "Retail versus Institutional Intelligence"
            else "Derivatives",
            title=chosen,
        )
        return
    if mode in {"Portfolio", "Technical Analysis", "Investor Psychology"}:
        service = None
        if os.environ.get("CRYPTORISK_COINLORE_LOCAL") == "1":
            try:
                spacing = int(os.environ.get("CRYPTORISK_COINLORE_SPACING_SECONDS", "2"))
                service = coinlore_evaluation(settings.data_dir, spacing)
            except (ValueError, OSError):
                st.error("CoinLore local settings unavailable.")
        if mode == "Portfolio":
            show_portfolio(service)
        elif mode == "Investor Psychology":
            sentiment = (
                alternative_me_evaluation(settings.data_dir)
                if os.environ.get("CRYPTORISK_ALTERNATIVE_ME_LOCAL") == "1"
                else None
            )
            show_behaviour(service, sentiment, title=chosen)
        else:
            use_vision = os.environ.get("CRYPTORISK_BINANCE_VISION_LOCAL") == "1"
            vision = binance_vision_evaluation(settings.data_dir) if use_vision else None
            show_technical(service, vision)
        return
    if mode == "Kraken streaming evaluation":
        show_kraken()
        return
    if mode == "CoinLore live evaluation":
        show_coinlore(settings, period)
        return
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
            latest_event = snapshot.latest_displayed_event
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
