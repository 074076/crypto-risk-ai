"""Streamlit participation research. Data-source modes remain isolated."""

import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.participation.activity import small_trade_activity
from cryptorisk.participation.collection import ResearchCollection
from cryptorisk.participation.contracts import DAY, Clock, Observation, Receipt
from cryptorisk.participation.derivatives import (
    cumulative,
    funding_summary,
    normalize_funding,
    open_interest_change,
    percentile,
    taker_volume,
)
from cryptorisk.participation.disclosures import COT_DOCS, COT_EXPORT, cot_asof, cot_import
from cryptorisk.participation.evidence import REGISTRY, evaluate
from cryptorisk.participation.features import construct
from cryptorisk.participation.institutional import PRODUCTS, estimated_flow, share_flow
from cryptorisk.participation.sources import (
    LICENSE,
    MAX_FILE,
    VisionResearch,
    archive_sample,
    archive_url,
    instrument,
)
from cryptorisk.predictive import public_scope
from cryptorisk.technical.binance_vision import TERMS

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
FUTURES_MODES = {
    "Settled funding": "funding",
    "Open interest and positioning": "positioning",
    "Daily futures activity": "futures daily",
}


@st.cache_resource
def market_service(directory):
    return VisionResearch(directory)


def _clock(value):
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _percent(value):
    return f"{value:.2%}" if value is not None else "Unavailable"


def _chart(rows, unit, *, label, gaps=False):
    fig = go.Figure(
        go.Scatter(
            name=label,
            x=[stamp for stamp, _ in rows],
            y=[float(value) if value is not None else None for _, value in rows],
            mode="lines+markers",
            marker={"size": 4},
            connectgaps=False,
        )
    )
    fig.update_layout(height=265, margin={"l": 8, "r": 8, "t": 20, "b": 28}, yaxis_title=unit)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    if gaps:
        st.caption("Missing settlements and interval changes break the chart line.")


def _series(rows, unit, label, *, interval=None):
    points = []
    previous = None
    for stamp, value in rows:
        if previous is not None and interval is not None and stamp - previous != interval:
            points.append((previous + interval, None))
        points.append((stamp, value))
        previous = stamp
    _chart(points, unit, label=label)


def _rights():
    if st.get_option("server.address") not in LOOPBACK:
        st.info("Binance Vision data is available in a local loopback session.")
        return False
    st.markdown(
        f"Source [Binance Vision]({TERMS}) · [CC BY-NC-SA 4.0]({LICENSE}) · noncommercial research"
    )
    enabled = st.checkbox(
        "Enable attributed local noncommercial Binance Vision research",
        value=st.session_state.get("participant-authorized", False),
        key="participant-rights",
    )
    if not enabled and st.session_state.get("participant-authorized"):
        public_scope.mark_revocation(st.session_state)
    st.session_state["participant-authorized"] = enabled
    if not enabled:
        for key in tuple(st.session_state):
            if key.startswith("participant-request-") or key in {
                "participant-collection",
                "participant-spot",
                "participant-import-receipt",
            }:
                del st.session_state[key]
    return enabled or bool(public_scope.derivatives(st.session_state).available)


def _remember(sample):
    if sample is None:
        return None
    collection = st.session_state.get("participant-collection", ResearchCollection())
    try:
        st.session_state["participant-collection"] = collection.add(sample, permitted=True)
    except ValueError as exc:
        st.warning(str(exc))
        return None
    return sample


def _source(sample, now):
    st.caption(
        f"{sample.instrument.symbol} · {sample.instrument.kind} · {sample.instrument.quote} · "
        f"{sample.receipt.origin.title()} acquisition {_clock(sample.receipt.retrieved)}"
    )
    if sample.start and sample.end:
        st.caption(f"Observation window {_clock(sample.start)} to {_clock(sample.end)}")
    st.caption(
        f"Fingerprint {sample.receipt.fingerprint[:16]} · {sample.identity} · {sample.receipt.permission}"
    )
    st.caption(
        "User-attested historical snapshot"
        if sample.receipt.origin == "imported"
        else f"Source receipt age {max(0, int((now - sample.receipt.retrieved).total_seconds()))}s"
    )
    for item in sample.limitations:
        st.caption(item)


def _coverage(sample, rows):
    count = len(rows)
    if sample.expected:
        st.caption(
            f"{count} eligible / {sample.expected} expected · "
            f"{max(0, sample.expected - count)} missing · {count / sample.expected:.1%} coverage"
        )
    else:
        st.caption(
            f"{count} eligible observations · Expected count unavailable for this sample or interval mix"
        )


def _direct(service, asset, feed, period="", *, key, label="Fetch approved source"):
    state = f"participant-request-{key}"
    target = (asset, feed, period)
    if st.button(label, key=f"participant-fetch-{key}"):
        st.session_state[state] = (target, *service.read(asset, feed, period, permitted=True))
    stored = st.session_state.get(state)
    if stored is None or stored[0] != target:
        return None
    _, sample, error = stored
    if error:
        st.warning(f"Acquisition status · {error.value}")
    if sample:
        lifetime = timedelta(minutes=2) if feed == "spot trades" else timedelta(hours=1)
        if datetime.now(UTC) - sample.receipt.retrieved >= lifetime:
            st.warning("This receipt is stale. Fetch again before using it as recent context.")
    return _remember(sample)


def _period(feed, now):
    if feed == "positioning":
        return st.date_input(
            "Archive UTC date", value=(now - 2 * DAY).date(), max_value=(now - DAY).date()
        ).isoformat()
    month = (now.replace(day=1) - DAY).strftime("%Y-%m")
    return st.text_input("Archive month (YYYY-MM)", month, max_chars=7)


def _archive(service, asset, mode, now):
    feed = FUTURES_MODES[st.selectbox("Archive metric", list(FUTURES_MODES))]
    period = _period(feed, now)
    try:
        url, _ = archive_url(asset, feed, period)
    except ValueError as exc:
        st.warning(str(exc))
        return None
    st.markdown(f"[Selected official archive]({url})")
    if mode == "Direct source":
        return _direct(service, asset, feed, period, key="archive")
    slot = f"{asset}-{feed}-{period}"
    upload = st.file_uploader(
        "Official Binance Vision ZIP", type="zip", max_upload_size=4, key=f"zip-{slot}"
    )
    checksum = st.file_uploader(
        "Official companion CHECKSUM", max_upload_size=1, key=f"checksum-{slot}"
    )
    if not upload:
        collection = st.session_state.get("participant-collection", ResearchCollection())
        matches = [
            s for s in collection.samples if s.source == url and s.receipt.origin == "imported"
        ]
        if len(matches) == 1:
            return matches[0]
        if matches:
            st.warning("Multiple versions of this archive are retained. Select a file to inspect.")
        return None
    if not st.checkbox(
        "These files were obtained from the selected official archive", key=f"attest-{slot}"
    ):
        return None
    if upload.size > MAX_FILE or (checksum and checksum.size > 512):
        st.error("Archive or checksum exceeds the upload limit.")
        return None
    body = upload.getvalue()
    witness = checksum.getvalue() if checksum else None
    key = (asset, feed, period, sha256(body).hexdigest(), witness)
    old = st.session_state.get("participant-import-receipt")
    if old and old[0] == key:
        return _remember(old[1])
    try:
        sample = archive_sample(
            body, datetime.now(UTC), asset, feed, period, origin="imported", checksum=witness
        )
    except (ValueError, UnicodeError, csv.Error) as exc:
        st.error(f"Archive rejected · {exc}")
        return None
    st.session_state["participant-import-receipt"] = (key, sample)
    return _remember(sample)


def _funding(sample, now):
    rows = sample.metric("settled funding")
    _coverage(sample, rows)
    summary = funding_summary(rows, now)
    if not summary:
        st.info("Eligible settled funding observations are unavailable.")
        return
    latest, mean, middle, count, runs, changes = summary
    daily, year = normalize_funding(latest.value, latest.interval)
    st.metric("Latest settled funding in sample", f"{latest.value:.6%}")
    st.caption(
        f"Settlement {_clock(latest.clock.observed)} · {latest.interval} interval · "
        f"daily {daily:.6%} · simple annualized {_percent(year)}"
    )
    st.caption(
        f"Latest contiguous segment · {count} events, mean {mean:.6%}, median {middle:.6%} "
        f"· {runs} segments · {changes} direct sign changes in the latest segment"
    )
    rank = percentile(latest, rows, now)
    st.caption(f"Prior comparable percentile {_percent(rank)} · 20-event minimum")
    points = []
    previous = None
    for row in rows:
        if previous is not None and (
            row.interval != previous.interval
            or row.clock.observed - previous.clock.observed != row.interval
        ):
            points.append((previous.clock.observed + timedelta(seconds=1), None))
        points.append((row.clock.observed, 100 * row.value))
        previous = row
    _chart(points, "%", label="Settled funding", gaps=True)
    totals = cumulative(rows, now)
    st.caption(f"Last segment settled-rate sum {totals[-1][1]:.6%} · simple rate accumulation")
    st.info(
        "Predicted funding and the next settlement require a separately verified current endpoint."
    )


def _volume(sample, now):
    rows = sample.metric("turnover")
    _coverage(sample, rows)
    buys = {
        r.clock.observed: r.value
        for r in sample.metric("taker buy")
        if r.unit == sample.instrument.quote
    }
    sells = {
        r.clock.observed: r.value
        for r in sample.metric("taker sell")
        if r.unit == sample.instrument.quote
    }
    if not rows:
        st.info("Closed daily turnover is unavailable.")
        return
    last = rows[-1]
    quantity = taker_volume(buys[last.clock.observed], sells[last.clock.observed])
    st.metric(f"Latest closed quote turnover ({last.unit})", f"{last.value:,.0f}")
    st.caption(
        f"Close {_clock(last.clock.observed)} · Taker buy {quantity.buy:,.0f} · "
        f"Taker sell {quantity.sell:,.0f} · signed imbalance {_percent(quantity.imbalance)}"
    )
    if len(rows) >= 20 and all(
        b.clock.observed - a.clock.observed == DAY for a, b in zip(rows, rows[1:], strict=False)
    ):
        _series(
            [(r.clock.observed, r.value) for r in rows], last.unit, "Daily turnover", interval=DAY
        )
        cvd = cumulative(
            tuple(r for r in sample.metric("signed taker volume") if r.unit == last.unit), now
        )
        _series(
            [(r.clock.observed, value) for r, value in cvd],
            last.unit,
            "Cumulative quote volume delta",
            interval=DAY,
        )
        st.caption(
            "Cumulative quote volume delta starts at this window’s first eligible bar and resets at gaps."
        )
    else:
        st.info(
            "Historical turnover and CVD require at least 20 contiguous closed daily observations."
        )
    st.caption(
        "Taker direction identifies the aggressor side of executed volume. Position and owner identity require separate evidence."
    )


def _positioning(sample):
    views = (
        "reported open interest quantity",
        "reported open interest notional",
        "market account ratio",
        "top-trader account ratio",
        "top-trader position ratio",
        "reported taker ratio",
    )
    choice = st.selectbox("Reported series", views)
    rows = sample.metric(choice)
    _coverage(sample, rows)
    if not rows:
        st.info("The selected metric is missing in this archive window.")
        return
    latest = rows[-1]
    st.metric(choice.title(), f"{latest.value:,.4f}")
    st.caption(
        f"{latest.unit} · {_clock(latest.clock.observed)} · Population {latest.population or 'outstanding exposure'}"
    )
    if len(rows) > 1:
        before = rows[-2]
        pct = (latest.value / before.value - 1) if before.value else None
        st.caption(
            f"Change since {_clock(before.clock.observed)} · {latest.value - before.value:+,.4f} · {_percent(pct)}"
        )
        _series(
            [(r.clock.observed, r.value) for r in rows],
            latest.unit,
            choice,
            interval=latest.interval,
        )
    st.caption(
        "Account ratios and position ratios describe different populations. OI has both a long and short side."
    )
    st.info(
        "Valuation decomposition requires compatible contemporaneous marks. The reported notional and quantity are shown separately."
    )


def _derivatives(service, asset, mode, now):
    sample = _archive(service, asset, mode, now)
    now = datetime.now(UTC)
    if sample:
        _source(sample, now)
        if sample.feed == "funding":
            _funding(sample, now)
        elif sample.feed == "positioning":
            _positioning(sample)
        else:
            _volume(sample, now)
    else:
        st.info(
            "Funding, open interest and derivatives positioning require a verified archive receipt for this instrument."
        )
    st.info(
        "Matched mark/reference prices and dated-futures curves are unavailable from this archived source selection."
    )
    st.info(
        "Verified liquidation executions, market-wide leverage distributions and liquidation levels are unavailable."
    )


def _retail(service, asset, now):
    sample = _direct(service, asset, "spot trades", key="trades")
    now = datetime.now(UTC)
    if sample:
        _source(sample, now)
        st.caption(
            f"Returned execution sample duration · {(sample.end - sample.start).total_seconds():.3f} seconds"
        )
    if sample and sample.current(now):
        threshold = st.select_slider(
            "Small trade threshold (USDT)", options=[10, 50, 100, 250, 1000], value=100
        )
        upper = min(now, sample.end + timedelta(microseconds=1))
        if sample.start < upper:
            stats = small_trade_activity(sample.trades, now, sample.start, upper, threshold)
            if stats:
                st.metric(
                    "Small executions in supplied sample",
                    f"{stats['small trades']} / {stats['trades']}",
                )
                st.caption(
                    f"Median execution {stats['median quote size']:,.2f} USDT · "
                    f"small-execution turnover {stats['small quote turnover']:,.2f} USDT"
                )
                st.dataframe(
                    [
                        {
                            "UTC": _clock(t.clock.observed),
                            "Taker": t.side,
                            "Quote size (USDT)": float(t.price * t.quantity),
                        }
                        for t in sample.trades[-20:]
                    ],
                    hide_index=True,
                )
    st.caption(
        "Execution size is an activity proxy. Split orders, market making and algorithmic execution can also produce small trades."
    )
    history = public_scope.sentiment(st.session_state)
    if history is not None:
        latest = history.latest
        st.caption(
            f"Phase 04 archived Alternative.me Bitcoin-oriented index · {latest.day} · {latest.classification}"
        )
        st.caption(
            "The index incorporates market inputs and supplies historical context without independent search or social attention."
        )
    st.info(
        "Search time series, social activity and point-in-time speculative-sector membership lack an eligible feed."
    )


def _institutional(asset, now):
    st.subheader("Institutional disclosures")
    st.caption("Product candidates and source references")
    for item in PRODUCTS:
        if item.asset == asset:
            st.markdown(
                f"{item.ticker} · {item.exposure} · {item.currency} · [{item.name}]({item.source})"
            )
    st.info(
        "Official fund AUM, flows and issuer publication calendars remain unverified. SEC holdings, treasury disclosures and CME price data are unavailable in this scope."
    )
    if asset != "BTC":
        st.info("The CFTC import is limited to the CME Bitcoin futures-only market code.")
        return
    st.markdown(
        f"[CFTC official Bitcoin TFF futures-only export]({COT_EXPORT}) · [COT documentation]({COT_DOCS})"
    )
    if st.get_option("server.address") not in LOOPBACK:
        return
    file = st.file_uploader("Official CFTC futures-only JSON", type="json", max_upload_size=2)
    if not file or not st.checkbox(
        "I obtained this JSON from the linked official futures-only dataset"
    ):
        st.session_state.pop("participant-cot", None)
        return
    if file.size > 2_000_000:
        st.error("CFTC response exceeds the upload limit.")
        return
    body = file.getvalue()
    digest = sha256(body).hexdigest()
    old = st.session_state.get("participant-cot")
    try:
        rows = (
            old[1]
            if old and old[0] == digest
            else cot_import(body, datetime.now(UTC), official_futures_only=True)
        )
    except ValueError as exc:
        st.error(f"Official response rejected · {exc}")
        return
    st.session_state["participant-cot"] = (digest, rows)
    latest = cot_asof(rows, datetime.now(UTC))
    st.caption(
        f"User-attested import · retrieved {_clock(rows[-1].clock.receipt.retrieved)} · fingerprint {digest[:16]} "
        f"· {len({r.clock.observed for r in rows})} report dates"
    )
    st.caption(
        "As-of dates identify the measurement date. Historical publication instants are unavailable."
    )
    if not latest:
        st.info(
            "The newest supplied report falls outside the 14-day recency limit for the latest-position view."
        )
    st.dataframe(
        [
            {
                "As of UTC": row.clock.observed.date(),
                "Class": row.classification,
                "Long contracts": int(row.long),
                "Short contracts": int(row.short),
                "Net": int(row.net),
                "Net / OI": _percent(row.relative_oi),
            }
            for row in (latest or rows[-5:])
        ],
        hide_index=True,
    )


def _comparison(service, asset, now):
    st.subheader("Spot and participation comparison")
    sample = _direct(service, asset, "spot daily", key="spot")
    now = datetime.now(UTC)
    if sample:
        _source(sample, now)
        if not sample.current(now):
            st.warning(
                "The selected Spot sample is historical. Current features require the latest completed UTC close and fresh acquisition."
            )
        _volume(sample, now)
    _integrated(asset, now)


def _integrated(asset, now):
    collection = public_scope.derivatives(st.session_state)
    samples = tuple(item for item in collection.samples if item.instrument.asset == asset)
    if samples:
        with st.expander("Admitted data coverage", expanded=True):
            st.dataframe(
                [
                    {
                        "Feed": s.feed,
                        "Source": s.source,
                        "Origin": s.receipt.origin,
                        "Earliest": _clock(s.start) if s.start else "Unknown",
                        "Latest": _clock(s.end) if s.end else "Unknown",
                        "Metrics": len(s.rows),
                        "Expected grid": s.expected,
                        "Admission": s.identity,
                    }
                    for s in samples
                ],
                hide_index=True,
            )
            if st.button("Clear participation market collection"):
                st.session_state.pop("participant-collection", None)
                st.session_state.pop("participant-import-receipt", None)
                for key in tuple(st.session_state):
                    if key.startswith("participant-request-"):
                        del st.session_state[key]
                st.rerun()
    partitions = tuple(p for p in collection.partitions if p.asset == asset)
    if partitions:
        st.caption(
            f"{len(partitions)} verified archive receipts. Integrated observations load the recent 31-day window."
        )
    rows, conflicts = collection.view(asset, now, permitted=True)
    if conflicts:
        st.warning(f"Conflicting overlapping revisions withheld · {', '.join(conflicts[:4])}")
    window = st.radio(
        "Evidence window",
        ("Daily close", "Five-minute position", "Native funding interval"),
        horizontal=True,
    )
    if window == "Daily close":
        anchors = sorted({r.clock.observed for r in rows if r.interval == DAY}, reverse=True)
        if not anchors:
            anchors = sorted(
                {
                    r.clock.observed
                    for r in rows
                    if r.clock.observed.hour == r.clock.observed.minute == 0
                },
                reverse=True,
            )
        interval = DAY
    elif window == "Five-minute position":
        interval = timedelta(minutes=5)
        anchors = sorted({r.clock.observed for r in rows if r.interval == interval}, reverse=True)
    else:
        funding = [r for r in rows if r.metric == "settled funding"]
        anchors = sorted({r.clock.observed for r in funding}, reverse=True)
        interval = None
    if not anchors:
        st.info("Acquire or admit an eligible dataset for the selected evidence window.")
        _evidence((), now)
        return
    anchor = st.selectbox("Observation window end (UTC)", anchors[:288], format_func=_clock)
    if interval is None:
        interval = next(r.interval for r in funding if r.clock.observed == anchor)
    try:
        result = construct(rows, asset=asset, end=anchor, interval=interval, cutoff=now)
    except ValueError as exc:
        st.warning(f"Aligned evidence unavailable · {exc}")
        return
    st.caption(
        "Revised research snapshot using currently acquired records. Archive receipt times are not historical decision times."
    )
    turnover = next((r for r in result.facts if r.metric == "derivatives/spot turnover"), None)
    if turnover:
        st.metric("Same-window futures / Spot turnover", f"{turnover.value:.2f}×")
    if result.facts:
        with st.expander("Feature inputs and provenance"):
            st.dataframe(
                [
                    {
                        "Metric": r.metric,
                        "Value": str(r.value),
                        "Units": r.unit,
                        "Instrument": r.instrument.symbol,
                        "Venue": r.instrument.venue,
                        "Window end": _clock(r.clock.observed),
                        "Actual receipt": _clock(r.clock.available),
                        "Origin": r.clock.receipt.origin,
                        "Permissions": r.clock.receipt.permission,
                        "Inputs": len(r.revisions),
                    }
                    for r in result.facts
                ],
                hide_index=True,
            )
    _evidence(result.facts, now, historical_anchor=anchor)


def _evidence(facts, now, *, historical_anchor=None):
    choice = st.selectbox("Research hypothesis", [x.name for x in REGISTRY])
    definition = next(d for d in REGISTRY if d.name == choice)
    result = evaluate(definition, facts, now, historical_anchor=historical_anchor)
    st.write(result.state)
    st.caption(
        "Attention scores measure intensity. Their direction alone cannot establish sentiment, trading or ownership."
    )
    for title, values in (
        ("Supporting observations", result.supported),
        ("Contradictions", result.contradictory),
        ("Missing evidence", result.missing),
        ("Potential corroboration", result.corroboration),
        ("Alternative explanations", result.alternatives),
        ("Contributing scopes", result.coverage),
    ):
        if values:
            st.caption(f"{title} · {', '.join(values)}")
    if result.confirmation:
        st.caption(f"Information confirmed {_clock(result.confirmation)} · {result.version}")


def _fixture(asset, now):
    st.warning("Synthetic demonstration. Values below are deterministic fixtures.")
    contract = instrument(asset, futures=True)
    changes = open_interest_change(contract, 100, 50_000, 100, 55_000)
    st.metric(
        "Funding annualized reference", _percent(normalize_funding("0.0001", timedelta(hours=8))[1])
    )
    st.metric("OI notional change · quantity unchanged", _percent(changes.quote_pct))
    st.metric(
        "Estimated net fund flow", f"{estimated_flow(100_000_000, 115_000_000, '0.10'):,.0f} USD"
    )
    st.caption(
        f"Split-adjusted creations fixture · {share_flow(100, 210, 20, split_factor=2):,.0f} USD"
    )
    receipt = Receipt("Deterministic fixture", "synthetic", "fixture", now, "fixture-1")
    clock = Clock(now - DAY, receipt, "fixture-1")
    facts = tuple(
        Observation(name, contract, clock, Decimal(value), "fraction", DAY)
        for name, value in (
            ("daily funding", ".0004"),
            ("derivatives price return", ".03"),
            ("OI quantity change", ".04"),
        )
    )
    _evidence(facts, now)


def show_participation(
    directory, *, initial="Derivatives", title="Market Participation Intelligence"
):
    st.title(title)
    st.caption("Derivatives, institutional disclosures and observable participation research")
    asset = st.radio("Research asset", ("BTC", "ETH"), horizontal=True)
    mode = st.radio(
        "Research data",
        ("Direct source", "Official response import", "Synthetic demonstration"),
        horizontal=True,
    )
    now = datetime.now(UTC)
    if mode == "Synthetic demonstration":
        _fixture(asset, now)
        return
    views = ("Derivatives", "Institutional", "Retail", "Participation comparison")
    view = st.radio(
        "Research workspace",
        views,
        index=views.index(initial),
        horizontal=True,
        key=f"participation-view-{title}",
    )
    if view == "Institutional":
        _institutional(asset, now)
        return
    if not _rights():
        st.info("Select the attributed local research scope to access observed data.")
        return
    service = market_service(directory)
    if not st.session_state.get("participant-authorized"):
        _integrated(asset, now)
        return
    if view == "Derivatives":
        _derivatives(service, asset, mode, now)
        with st.expander("Positioning and leverage hypotheses", expanded=True):
            st.caption("Optional matching Spot closes and turnover for same-window comparisons.")
            _direct(service, asset, "spot daily", key="evidence-spot", label="Fetch matching Spot")
            _integrated(asset, datetime.now(UTC))
    elif mode == "Official response import":
        st.info(
            "The official import supports futures archives and CFTC disclosures. Spot activity uses the fixed public endpoint."
        )
    elif view == "Retail":
        _retail(service, asset, now)
    else:
        _comparison(service, asset, now)
