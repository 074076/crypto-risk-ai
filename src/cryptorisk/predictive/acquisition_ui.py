"""Loopback-only operator interface for a bounded acquisition batch."""

from datetime import UTC, datetime, timedelta
from itertools import groupby
from os import environ
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread

import streamlit as st

from cryptorisk.macro.contracts import Book
from cryptorisk.macro.events import snapshot_view
from cryptorisk.onchain.evidence import ResearchCollection as ChainCollection
from cryptorisk.participation.collection import ResearchCollection as DerivativeCollection
from cryptorisk.predictive.acquisition import FEEDS, TERMS, acquire, batch_plan, load_saved
from cryptorisk.predictive.alfred import SERIES
from cryptorisk.predictive.automatic import PUBLIC_GROUPS, REFRESH, discovery, refresh_public

STATE = "research-acquisition-job"


AUTO_JOB = "automatic-public-job"
AUTO_CHANGES = "automatic-public-changes"
AUTO_PERMISSIONS = "automatic-public-permissions"


class PublicJob:
    def __init__(self, root, permissions, now):
        self.started = now
        self.permissions = permissions
        self.cancel = Event()
        self.receipts = Queue()
        self.error = None
        self.worker = Thread(
            target=self._run, args=(root,), name="public-history-refresh", daemon=True
        )
        self.worker.start()

    def _run(self, root):
        try:
            refresh_public(
                root,
                permissions=self.permissions,
                cancel=self.cancel.is_set,
                progress=self.receipts.put,
            )
        except (ValueError, OSError):
            self.error = "Refresh unavailable. The private cache could not be opened or verified."


def _set_public(provider, key, value):
    changes = st.session_state.setdefault(AUTO_CHANGES, {}).setdefault(provider, {})
    original = changes[key][0] if key in changes else st.session_state.get(key)
    st.session_state[key] = value
    changes[key] = original, value


def _revoke(permissions):
    changes = st.session_state.get(AUTO_CHANGES, {})
    for provider in set(changes) - permissions:
        for key, (original, assigned) in changes.pop(provider).items():
            if st.session_state.get(key) is assigned:
                if original is None:
                    st.session_state.pop(key, None)
                else:
                    st.session_state[key] = original


def _admit_public(receipt):
    provider, data = receipt.item.provider, receipt.data
    if data is None:
        return "Verified on disk" if receipt.coverage else "Unavailable"
    state = st.session_state
    if provider == "coin-metrics":
        key = "onchain-collection"
        _set_public(provider, key, state.get(key, ChainCollection()).add(data, permitted=True))
        for flag in (
            "onchain-shared-scope-started",
            "onchain-scope-granted",
            "intelligence-permitted-v1",
        ):
            _set_public(provider, flag, True)
    elif provider == "fred":
        key = "macro-data-book"
        _set_public(provider, key, state.get(key, Book()).add(data, permitted=True))
        _set_public(provider, "macro-scope-granted", True)
    elif provider == "gpo":
        key = "macro-data-events"
        old = state.get(key, ())
        if len(old) >= 36 and data not in old:
            raise ValueError("Legislative archive limit reached")
        combined = old if data in old else (*old, data)
        snapshot_view(combined, datetime.now(UTC), permitted=True)
        _set_public(provider, key, combined)
    elif provider == "alternative-me":
        _set_public(provider, "automatic-public-sentiment", data)
    elif isinstance(data, tuple):
        key = "automatic-public-sol-history"
        stored = state.get(key, ())
        by_revision = {price.witness.revision: price for price in (*stored, *data)}
        ordered = sorted(by_revision.values(), key=lambda p: (p.end, p.witness.acquired))
        # Repartitioned bars can carry new file hashes with the same observation.
        # Keep the earliest unchanged receipt and preserve genuine corrections.
        distinct = []
        for _, group in groupby(ordered, key=lambda p: p.end):
            previous = None
            for price in group:
                if previous is None or price.bar.candle != previous.bar.candle:
                    distinct.append(price)
                previous = price
        if len(distinct) > 6500:
            raise ValueError("SOL local history budget exceeded")
        _set_public(provider, key, tuple(distinct))
    else:
        key = "participant-collection"
        added = state.get(key, DerivativeCollection()).add(data, permitted=True)
        _set_public(provider, key, added)
        _set_public(provider, "participant-authorized", True)
    return "Admitted to research"


@st.fragment(run_every=2)
def _automatic_progress(*, display=False):
    state = st.session_state
    permissions = state.get(AUTO_PERMISSIONS, frozenset())
    _revoke(permissions)
    job = state.get(AUTO_JOB)
    now = datetime.now(UTC)
    reports = state.setdefault("automatic-public-reports", {})
    registered = {item for lane in discovery(now.date()) for item in lane}
    for item in tuple(reports):
        if item.provider not in permissions or item not in registered:
            del reports[item]
    if job and job.permissions != permissions:
        job.cancel.set()
    if permissions and (
        job is None
        or (
            not job.worker.is_alive()
            and (job.permissions != permissions or now - job.started >= REFRESH)
        )
    ):
        root = Path(environ.get("CRYPTORISK_PUBLIC_DATA_ROOT", Path.home() / "CryptoRisk-Data"))
        state[AUTO_JOB] = job = PublicJob(root, permissions, now)
    if job:
        while True:
            try:
                receipt = job.receipts.get_nowait()
            except Empty:
                break
            if (
                job.cancel.is_set()
                or receipt.item.provider not in permissions
                or receipt.item not in registered
            ):
                continue
            try:
                admission = _admit_public(receipt)
            except ValueError:
                admission = "Verified file; production collection declined admission"
            details = dict(receipt.coverage or {})
            missing = details.pop("missing_periods", None)
            if details:
                details["Missing dates"] = len(missing) if isinstance(missing, list) else missing
            reports[receipt.item] = {
                "Dataset": receipt.item.filename,
                "Provider": receipt.item.provider,
                **details,
                "Acquisition": receipt.status,
                "Admission": admission,
            }
        if display and job.error and job.permissions == permissions:
            st.warning(job.error)
        if display and job.worker.is_alive():
            st.info("Checking approved provider coverage and admitting verified observations.")
    if display and reports:
        st.dataframe(list(reports.values()), hide_index=True, width="stretch")


def _change_permission(provider):
    state = st.session_state
    allowed = set(state.get(AUTO_PERMISSIONS, ()))
    if state[f"auto-allow-{provider}"]:
        allowed.add(provider)
    else:
        allowed.discard(provider)
        _revoke(allowed)
        job = state.get(AUTO_JOB)
        if job:
            job.cancel.set()
    state[AUTO_PERMISSIONS] = frozenset(allowed)


def _automatic():
    st.caption(
        "Approved public sources are discovered, checked, and admitted automatically. "
        "Active local sessions refresh at most once per source lane every 24 hours."
    )
    permissions = set()
    for provider in dict.fromkeys(provider for _, provider in PUBLIC_GROUPS):
        labels = ", ".join(label for label, source in PUBLIC_GROUPS if source == provider)
        st.markdown(f"[Terms and attribution]({TERMS[provider]})")
        if st.checkbox(
            f"Allow private local research · {labels}",
            value=provider in st.session_state.get(AUTO_PERMISSIONS, ()),
            key=f"auto-allow-{provider}",
            on_change=_change_permission,
            args=(provider,),
        ):
            permissions.add(provider)
    planned = [
        item
        for (_, provider), items in zip(
            PUBLIC_GROUPS, discovery(datetime.now(UTC).date()), strict=True
        )
        if provider in permissions
        for item in items
    ]
    if planned:
        st.caption(
            f"{len(planned)} registered files · up to "
            f"{sum(item.limit for item in planned) / 1e6:.1f} MB per refresh"
        )
    st.session_state[AUTO_PERMISSIONS] = frozenset(permissions)
    if not permissions:
        st.info("No automatic research sources are authorized in this session.")
    _automatic_progress(display=True)


def maintain_public():
    """Keep approved refresh and admission active while the local session is open."""
    if st.session_state.get(AUTO_PERMISSIONS) and st.get_option("server.address") in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        _automatic_progress()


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
    mode = st.radio("Acquisition mode", ("Automatic public data", "Advanced source tools"))
    if mode == "Automatic public data":
        _automatic()
        return
    active_public = st.session_state.get(AUTO_JOB)
    if active_public and active_public.worker.is_alive():
        st.caption("The approved automatic batch continues in the background.")
    provider = st.selectbox(
        "Source",
        ("coin-metrics", "binance-vision", "alfred"),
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
