"""Isolated private mobile companion for operational health and local consent."""

import os
import re
from datetime import UTC, datetime

import streamlit as st

from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.operations.dashboard import operation_store
from cryptorisk.operations.mobile import authorized
from cryptorisk.operations.report import monitored_publications
from cryptorisk.operations.store import SOURCES
from cryptorisk.predictive.source_permissions import Use, allows
from cryptorisk.quant.research import sensitivity
from cryptorisk.settings import Settings

st.set_page_config(page_title="CryptoRisk AI Mobile", layout="centered")
if st.get_option("server.address") != "127.0.0.1" or not authorized(
    st.context.headers,
    os.environ.get("CRYPTORISK_MOBILE_OPERATOR", ""),
    os.environ.get("CRYPTORISK_MOBILE_HOST", ""),
):
    st.error("Private access denied.")
    st.stop()

st.title("CryptoRisk AI Mobile")
store = operation_store(Settings.from_env().data_dir)
health, alerts, assistant, portfolio, permissions = st.tabs(
    ("Status", "Alerts", "Assistant", "Portfolio", "Permissions")
)


@st.fragment(run_every=15)
def status():
    heartbeat = store.last_heartbeat()
    online = heartbeat is not None and datetime.now(UTC).timestamp() - heartbeat <= 40
    st.write("Local collector online" if online else "Local collector offline or reconnecting")
    st.caption(
        "This secure companion is available while the Windows terminal and Tailscale are running."
    )


with health:
    status()
with alerts:
    st.write("Local alert history")
    entries = store.inbox()
    for alert in entries:
        stage = "Available on desktop" if alert["status"] == "issued" else "Withdrawn"
        day = datetime.fromtimestamp(alert["created"], UTC).strftime("%Y-%m-%d %H:%M UTC")
        if alert["status"] == "issued" and allows(SOURCES[alert["source"]][0], Use.PRIVATE_DISPLAY):
            st.write(f"{day} · {alert['reason']}")
            st.link_button("Original release", alert["url"], key=f"notice-{alert['id']}")
        else:
            st.write(f"{day} · {stage}")
    if not entries:
        st.info("No local alerts recorded.")
    st.caption("Market prices and derived returns are available in the local desktop terminal.")
with assistant:
    st.caption("Ask about recent Federal Reserve or BLS publications from the enabled sources.")
    with st.form("private-mobile-question"):
        question = st.text_input("Question", max_chars=300)
        st.form_submit_button("Check publisher evidence")
    if question:
        requests = {
            "fed-monetary": r"federal reserve|fomc|monetary|central bank",
            "bls-bulletin": r"bls|inflation|unemployment|employment|indicator",
        }
        requested = [
            source
            for source, pattern in requests.items()
            if re.search(rf"\b(?:{pattern})\b", question.casefold())
            and allows(SOURCES[source][0], Use.PRIVATE_DISPLAY)
        ]
        now = datetime.now(UTC)
        events = list(monitored_publications(store, Cutoff(now, now, Basis.RECORDED)))
        if not requested:
            st.info("Ask about a Federal Reserve or BLS publication.")
        for source in requested:
            prefix = "fed:" if source == "fed-monetary" else "bls:"
            match = max(
                (event for event, _ in events if event.identity.startswith(prefix)),
                key=lambda item: item.public,
                default=None,
            )
            if match is None:
                st.info(f"No eligible publication for {source} under current consent.")
            else:
                st.write(match.description)
                st.caption(
                    f"Publisher time {match.public:%Y-%m-%d %H:%M UTC} · Receipt {match.received:%Y-%m-%d %H:%M UTC}"
                )
                st.link_button("Publisher evidence", match.source)
        st.caption("Asset effects and portfolio forecasts require separate evidence.")
with portfolio:
    st.write("Hypothetical single-position scenario")
    weight = st.slider("Position weight (%)", 0, 100, 25)
    move = st.slider("Hypothetical asset move (%)", -100, 300, -20)
    st.metric("Illustrative portfolio change", f"{sensitivity(weight / 100, move / 100):+.2%}")
    st.caption("This is based on the inputs shown here. Desktop holdings are isolated.")
with permissions:
    st.write("Revoke local source consent")
    sources = [row["source"] for row in store.status() if row["enabled"]]
    if sources:
        source = st.selectbox("Active source", sources)
        if st.button("Revoke selected source"):
            store.permission(source, False)
            st.rerun()
    else:
        st.info("No collection sources are enabled.")
    st.caption("Grant new collection permissions from the desktop after reviewing publisher terms.")
