"""Loopback-only operator interface for a bounded acquisition batch."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread

import streamlit as st

from cryptorisk.macro.contracts import Book
from cryptorisk.onchain.evidence import ResearchCollection as ChainCollection
from cryptorisk.participation.collection import ResearchCollection as DerivativeCollection
from cryptorisk.predictive.acquisition import FEEDS, TERMS, acquire, batch_plan, load_saved
from cryptorisk.predictive.alfred import SERIES

STATE = "research-acquisition-job"


class AcquisitionJob:
    def __init__(self, items, root, authorization, alfred_key):
        self.items, self.root, self.authorization = items, root, authorization
        self.paused = Event()
        self.events = Queue()
        self.status = {}
        self.worker = Thread(
            target=self._run, args=(alfred_key,), name="local-acquisition-batch", daemon=True
        )
        self.worker.start()

    def _run(self, alfred_key):
        try:
            results = acquire(
                self.items,
                self.root,
                authorization=self.authorization,
                alfred_key=alfred_key,
                retries=2,
                progress=lambda name, state: self.events.put((name, state)),
                paused=self.paused.is_set,
            )
            for result in results:
                self.events.put(result)
        except (ValueError, OSError):
            self.events.put(
                ("Batch", "Unavailable: check authorization and the private storage folder")
            )

    def drain(self):
        while True:
            try:
                name, state = self.events.get_nowait()
            except Empty:
                return
            self.status[name] = state


def _admit(job, ready):
    provider = job.authorization
    if provider == "coin-metrics":
        key, cls = "onchain-collection", ChainCollection
    elif provider == "alfred":
        key, cls = "macro-data-book", Book
    else:
        key, cls = "participant-collection", DerivativeCollection
    collection = st.session_state.get(key, cls())
    coverage = []
    for item in ready:
        try:
            record, dataset = load_saved(job.root, item, authorization=provider)
            if isinstance(dataset, tuple):
                stored = st.session_state.get("predictive-sol-history", ())
                by_revision = {price.witness.revision: price for price in (*stored, *dataset)}
                if len(by_revision) > 6500:
                    raise ValueError("SOL local history budget exceeded")
                st.session_state["predictive-sol-history"] = tuple(
                    sorted(
                        by_revision.values(), key=lambda price: (price.end, price.witness.acquired)
                    )
                )
            elif dataset is not None:
                collection = collection.add(dataset, permitted=True)
            coverage.append(
                {
                    "Dataset": item.filename,
                    "First": record["actual_first"],
                    "Last": record["actual_last"],
                    "Eligible rows": record["eligible_records"],
                    "Missing": len(record["missing_periods"])
                    if isinstance(record["missing_periods"], list)
                    else record["missing_periods"],
                    "Admission": "Admitted" if dataset is not None else "Verified archive on disk",
                }
            )
        except (ValueError, OSError):
            coverage.append(
                {"Dataset": item.filename, "Admission": "Unavailable or collection limit reached"}
            )
    st.session_state[key] = collection
    if provider == "coin-metrics":
        st.session_state["onchain-shared-scope-started"] = True
        st.session_state["onchain-scope-granted"] = True
    elif provider == "alfred":
        st.session_state["macro-scope-granted"] = True
    elif any(item.feed in {"funding", "positioning", "futures daily"} for item in ready):
        st.session_state["participant-authorized"] = True
    return coverage


@st.fragment(run_every=1)
def _progress():
    job = st.session_state.get(STATE)
    if job is None:
        return
    job.drain()
    ready = tuple(
        item
        for item in job.items
        if job.status.get(item.filename) in {"Downloaded and validated", "Verified existing file"}
    )
    st.progress(
        len(ready) / len(job.items), text=f"{len(ready)} of {len(job.items)} files verified"
    )
    if job.status:
        st.dataframe(
            [{"File": name, "Status": state} for name, state in job.status.items()],
            hide_index=True,
            width="stretch",
        )
    if job.worker.is_alive():
        if st.button("Pause after current file"):
            job.paused.set()
        if job.paused.is_set():
            st.info("Pause requested. The current file will finish or reach its timeout.")
        return
    admit = st.checkbox(
        "Authorize these verified files for the current research session",
        key=f"admit-batch-{job.authorization}",
    )
    if st.button("Read coverage and admit eligible files", disabled=not admit or not ready):
        st.session_state["research-acquisition-coverage"] = _admit(job, ready)
    coverage = st.session_state.get("research-acquisition-coverage")
    if coverage and admit:
        st.dataframe(coverage, hide_index=True, width="stretch")


def show_acquisition(*, standalone=False):
    if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
        st.info("Open the acquisition manager on a local loopback server.")
        return
    st.header("Historical data acquisition")
    provider = st.selectbox(
        "Source",
        tuple(TERMS),
        index=tuple(TERMS).index("coin-metrics"),
        format_func={
            "coin-metrics": "Coin Metrics Community",
            "binance-vision": "Binance Vision archives",
            "alfred": "ALFRED original vintages",
        }.get,
    )
    st.markdown(f"[Review publisher terms]({TERMS[provider]})")
    if provider == "alfred":
        assets = st.multiselect("Economic series", SERIES, default=["UNRATE"])
        feeds = ("vintages",)
        # Remove the widget's retained copy on the next full rerun. The running
        # worker alone keeps the key until its bounded request batch ends.
        if st.session_state.pop("clear-acquisition-alfred-key", False):
            st.session_state.pop("acquisition-alfred-key", None)
        key = st.text_input(
            "Free FRED API key · local session only", type="password", key="acquisition-alfred-key"
        )
    else:
        assets = st.multiselect("Assets", ("BTC", "ETH", "SOL"), default=["BTC"])
        feeds = (
            st.multiselect("Datasets", FEEDS, default=["spot daily"])
            if provider == "binance-vision"
            else ("community",)
        )
        key = None
    left = right = None
    if provider == "binance-vision":
        today = datetime.now(UTC).date()
        previous = today.replace(day=1) - timedelta(days=1)
        start = st.date_input("First date", previous.replace(day=1))
        end = st.date_input("Last date", previous)
        left, right = start.isoformat(), end.isoformat()
    root = Path(st.text_input("Private folder outside Git", str(Path.home() / "CryptoRisk-Data")))
    grant = st.checkbox(
        "I reviewed the terms and authorize this source for private local storage",
        key=f"acquisition-storage-{provider}",
    )
    try:
        items = batch_plan(provider, assets, feeds, left, right)
    except ValueError as exc:
        st.info(str(exc))
        items = ()
    if items:
        st.caption(
            f"{len(items)} files · maximum payload {sum(item.limit for item in items) / 1e6:.1f} MB"
        )
    job = st.session_state.get(STATE)
    active = job is not None and job.worker.is_alive()
    if active and job.authorization == provider and not grant:
        job.paused.set()
    if st.button(
        "Start or resume selected batch",
        disabled=active or not grant or not items or provider == "alfred" and not key,
    ):
        st.session_state.pop("research-acquisition-coverage", None)
        st.session_state[STATE] = AcquisitionJob(items, root, provider, key)
        st.session_state["clear-acquisition-alfred-key"] = True
        st.rerun()
    if standalone:
        st.caption(
            "Open this workspace from the Backtesting Laboratory to share imports with the research dashboard."
        )
    _progress()
