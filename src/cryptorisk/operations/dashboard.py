"""Single-operator monitoring UI. Portfolio session data is never collected here."""

import os
from datetime import UTC, datetime
from decimal import Decimal

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.predictive.source_permissions import POLICIES

from .prospective import FEE_BPS
from .report import briefing
from .store import ASSETS, SOURCES, Store

WORKSPACE = "Continuous intelligence"


def _time(value):
    return datetime.fromtimestamp(value, UTC).strftime("%Y-%m-%d %H:%M:%S UTC") if value else "—"


@st.cache_resource
def operation_store(directory):
    return Store(directory)


@st.fragment(run_every=15)
def _health(store):
    now = datetime.now(UTC).timestamp()
    last = store.last_heartbeat()
    st.caption(f"Collector heartbeat · {_time(last)}")
    if last is None or now - last > 40:
        st.warning(
            "The collector is stopped or unreachable. Restart using the local product launcher."
        )
    rows = []
    for entry in store.status():
        source, success = entry["source"], entry["success"]
        freshness = (
            "Disabled"
            if not entry["enabled"]
            else "Awaiting validated receipt"
            if success is None
            else "Last acquisition stale"
            if now - success > SOURCES[source][2]
            else "Recent acquisition"
        )
        rows.append(
            {
                "Source": source,
                "Acquisition health": freshness,
                "Status": entry["status"] or "—",
                "Last success": _time(success),
                "Last failure": _time(entry["failure"]),
                "Next eligible attempt": _time(entry["due"]) if entry["enabled"] else "—",
                "Cycle time, s": round(entry["elapsed"], 3)
                if entry["elapsed"] is not None
                else None,
            }
        )
    st.dataframe(rows, hide_index=True)
    st.caption(f"Local research ledger · {store.path.stat().st_size / 1024:.0f} KiB")


def _preferences(store):
    st.subheader("Collection permission")
    with st.form("continuous-source-scopes"):
        flags = {}
        for entry in store.status():
            source = entry["source"]
            policy = POLICIES[SOURCES[source][0]]
            flags[source] = st.checkbox(
                f"Allow {source} for local noncommercial research", value=bool(entry["enabled"])
            )
            st.caption(policy.attribution)
            st.link_button(f"Review terms for {source}", policy.terms)
        if st.form_submit_button("Save source permissions"):
            for source, allowed in flags.items():
                store.permission(source, allowed)
            st.success("Permissions saved. Revoking a source withdraws its dependent alerts.")
    with st.form("continuous-prospective-consent"):
        enroll = st.checkbox(
            "Record prospective abstentions for permitted Spot instruments",
            value=store.prospective_enabled(),
        )
        if st.form_submit_button("Save prospective research consent"):
            store.prospective_consent(enroll)
            st.success("Prospective research preference saved.")
    st.subheader("In-application alerts")
    st.caption(
        "Alerts evaluate consecutive completed Binance Spot bars. Quiet hours use UTC. "
        "The inbox issues at most 12 updates per rolling 24 hours."
    )
    with st.form("continuous-alert-rule"):
        asset = st.selectbox("Price alert asset", ASSETS)
        interval = st.selectbox("Alert interval", ("Daily archive", "One-minute Spot polling"))
        minute = interval == "One-minute Spot polling"
        limit = st.number_input("Absolute close-to-close change (%)", 0.1, 100.0, 5.0)
        start = st.number_input("Quiet hours start (UTC)", 0, 23, 0)
        end = st.number_input(
            "Quiet hours end (UTC)", 0, 23, 0, help="Matching start and end means no quiet hours."
        )
        save, remove = st.columns(2)
        if save.form_submit_button("Authorize asset alert"):
            store.alert_rule(asset, limit, start, end, intraday=minute)
            st.success(f"Authorized local alerts for {asset}/USDT.")
        if remove.form_submit_button("Stop asset alerts"):
            store.remove_rule(asset, intraday=minute)
            st.success(f"Stopped future alerts for {asset}/USDT.")

    with st.form("local-sentiment-alert"):
        points = st.number_input("Bitcoin-oriented sentiment change (index points)", 1, 100, 10)
        enable, disable = st.columns(2)
        if enable.form_submit_button("Authorize sentiment alert"):
            store.sentiment_rule(points)
        if disable.form_submit_button("Stop sentiment alerts"):
            store.sentiment_rule(None)

    with st.form("local-publisher-alert"):
        source = st.selectbox("Official publication alert", ("fed-monetary", "bls-bulletin"))
        start = st.number_input("Publication quiet hours start (UTC)", 0, 23, 0)
        end = st.number_input("Publication quiet hours end (UTC)", 0, 23, 0)
        enable, disable = st.columns(2)
        if enable.form_submit_button("Authorize publication alert"):
            store.publication_rule(source, True, start, end)
        if disable.form_submit_button("Stop publication alerts"):
            store.publication_rule(source, False)


@st.fragment(run_every=15)
def _inbox(store):
    alerts = store.inbox()
    if not alerts:
        st.info("No alerts have been issued.")
    for item in alerts:
        if item["status"] == "issued" and item["change"] is None:
            st.write(f"{item['reason']} · {_time(item['measured'])}.")
            st.link_button("Original publisher", item["url"], key=f"alert-source-{item['id']}")
        elif item["status"] == "issued" and item["kind"] == "Fear and Greed":
            st.write(
                f"Bitcoin-oriented Fear and Greed changed {item['change']:+.0f} index points "
                f"by {_time(item['measured'])}."
            )
            st.link_button("Alternative.me", item["url"], key=f"alert-source-{item['id']}")
        elif item["status"] == "issued":
            st.write(
                f"{item['instrument']} moved {item['change']:+.2f}% between consecutive "
                f"completed closes ending {_time(item['measured'])}."
            )
            st.caption(
                "The move exceeded your local monitoring threshold. Its cause is unknown. "
                + (
                    "Data from one-minute Spot polling."
                    if item["kind"] == "Completed intraday spot close"
                    else "This archive measures completed daily trading only."
                )
            )
            st.link_button("Publisher evidence", item["url"], key=f"alert-source-{item['id']}")
        else:
            st.write(f"Alert {item['id']} {item['status']}.")
        st.caption(f"Issued {_time(item['created'])} · Acknowledged {_time(item['acknowledged'])}")
        if item["acknowledged"] is None and st.button("Acknowledge", key=f"ack-{item['id']}"):
            store.acknowledge(item["id"], datetime.now(UTC))
            st.rerun(scope="fragment")


def _report(store):
    now = datetime.now(UTC)
    st.caption("Daily briefings use the date evidence was first admitted or revised in UTC.")
    day = st.date_input("Research receipt date", now.date(), max_value=now.date())
    rows = briefing(store, day, now)
    if day == now.date():
        _market(store, now)
    if not rows:
        st.info("No new or revised evidence was admitted on this date under current permissions.")
        return
    st.caption(f"{len(rows)} source records received or revised on {day:%Y-%m-%d} UTC.")
    for row in rows:
        value = f" · {Decimal(str(row['value'])):g}" if row["value"] is not None else ""
        with st.expander(f"{row['instrument']} · {row['kind']}{value}"):
            st.write(row["description"])
            st.caption(
                f"Observation {_time(row['measured'])} · Publication {_time(row['published'])} "
                f"({row['precision']}) · Receipt {_time(row['received'])}"
            )
            st.caption(f"SHA-256 {row['digest']}")
            policy = POLICIES[SOURCES[row["source"]][0]]
            st.link_button(policy.attribution, row["url"], key=f"brief-source-{row['seq']}")
    st.caption(
        "Market changes describe observed evidence. Exposure assessment and forecasts retain their consent and scientific requirements."
    )


def _market(store, now):
    st.subheader("Market assessment")
    for row in store.assessments(now):
        minute = row["source"].startswith("live-")
        freshness = 180 if minute else 52 * 3600
        age = now.timestamp() - row["measured"]
        sample = "Completed one-minute Spot data" if minute else "Delayed daily archive"
        st.markdown(f"**{row['instrument']}** · {sample}")
        if age > freshness:
            st.info(
                f"Last measurement {_time(row['measured'])}. A fresh assessment is unavailable."
            )
            continue
        if row["change"] is None:
            st.caption("A consecutive previous close is needed to calculate the return.")
        else:
            st.write(f"Close-to-close change {Decimal(row['change']):+.2%}.")
        if row["volume"] is not None:
            st.caption(f"Completed bar volume {Decimal(row['volume']):g} base units.")
        if row["volatility"] is not None:
            st.caption(
                f"Sample volatility per bar {Decimal(row['volatility']):.2%} across 90 consecutive returns."
            )
        if row["score"] is None:
            st.caption(
                "The 90-return robust baseline is incomplete or lacks measurable dispersion."
            )
        else:
            score = Decimal(row["score"])
            finding = (
                "Anomaly threshold crossed" if abs(score) >= 4 else "Within the anomaly threshold"
            )
            st.caption(f"{finding} · robust score {score:+.2f}.")
        st.caption(
            f"Measurement {_time(row['measured'])} · Receipt {_time(row['received'])} "
            f"· Worker assessment {_time(row['completed'])}"
        )

        if minute:
            bars = store.minute_bars(row["source"].removeprefix("live-spot-"), now)
            if bars:
                with st.expander(f"One-minute candles · {row['instrument']}"):
                    fig = go.Figure(
                        go.Candlestick(
                            x=[bar["time"] for bar in bars],
                            open=[float(bar["open"]) for bar in bars],
                            high=[float(bar["high"]) for bar in bars],
                            low=[float(bar["low"]) for bar in bars],
                            close=[float(bar["close"]) for bar in bars],
                            name=row["instrument"],
                        )
                    )
                    fig.update_layout(
                        height=340,
                        xaxis_rangeslider_visible=False,
                        yaxis_title="USDT",
                        margin=dict(l=8, r=8, t=8, b=8),
                    )
                    st.plotly_chart(fig, key="minute-candles-" + row["source"])


def _prospective(store):
    st.caption(
        "The journal records no forecast probabilities. Matured outcomes measure a separate "
        f"reference path from the first following UTC close, with {FEE_BPS} bps per side."
    )
    rows = store.prospective_history()
    if not rows:
        st.info("No eligible prospective decisions are recorded under current source permissions.")
        return
    st.dataframe(
        [
            {
                "Source": row["source"],
                "Horizon (days)": row["horizon"],
                "Actual decision": _time(row["recorded"]),
                "Decision": "Abstained",
                "Reference net return": f"{Decimal(row['net']):.2%}"
                if row["net"] is not None
                else None,
                "Outcome receipt": _time(row["outcome_recorded"]),
            }
            for row in rows
        ],
        hide_index=True,
    )


def show_operations(directory):
    st.title(WORKSPACE)
    if os.environ.get("CRYPTORISK_LOCAL_OPERATIONS") != "1" or st.get_option(
        "server.address"
    ) not in {"127.0.0.1", "::1", "localhost"}:
        st.info("Start the product with the private local launcher to enable this workspace.")
        return
    st.caption("Private local research · collection continues while the launcher is running")
    store = operation_store(directory)
    report, inbox, journal, health, permission = st.tabs(
        (
            "Daily briefing",
            "Alert history",
            "Prospective research",
            "System health",
            "Permissions and alerts",
        )
    )
    with report:
        _report(store)
    with inbox:
        _inbox(store)
    with journal:
        _prospective(store)
    with health:
        _health(store)
    with permission:
        _preferences(store)
