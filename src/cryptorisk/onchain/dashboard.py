"""Local Streamlit workspace for genuine, attributed on-chain research."""

import csv
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.live import HISTORY_IDS, KNOWN_ASSETS
from cryptorisk.onchain.bitcoin import BTC, realized_value, subsidy
from cryptorisk.onchain.context import (
    coinlore_technical,
    derivatives_context,
    market_context,
    sentiment_context,
)
from cryptorisk.onchain.contracts import DAY, LICENSE, STABLES, Metric
from cryptorisk.onchain.economics import peg_deviation, peg_episodes
from cryptorisk.onchain.evidence import (
    REGISTRY,
    ResearchCollection,
    assess,
    cohort_from_activity,
    construct,
    event_study,
    rule,
)
from cryptorisk.onchain.network import ethereum_fee, utilization
from cryptorisk.onchain.sources import (
    ATTRIBUTION,
    MAX_BYTES,
    SPECS,
    ArchiveService,
    coverage,
    metric_window,
    read_archive,
)
from cryptorisk.predictive import public_scope
from cryptorisk.technical.inputs import from_coinlore

WINDOWS = {"30 days": 30, "90 days": 90, "1 year": 365, "All eligible history": 10_000}
NETWORK = (
    Metric.TRANSACTIONS,
    Metric.ACTIVE,
    Metric.FEES,
    Metric.TRANSFERS,
    Metric.BALANCES,
    Metric.BLOCKS,
    Metric.SUPPLY,
    Metric.PRICE,
)
TABS = (
    "Network",
    "Whales and exchanges",
    "Stablecoins",
    "DeFi",
    "Mining",
    "Holder metrics",
    "Evidence",
    "Historical research",
    "Provenance",
)
NO_SOL = "The Coin Metrics SOL file has no daily network, fee or address columns. Only a limited USD reference series is eligible."


@st.cache_resource
def archive_service(directory: Path):
    return ArchiveService(directory)


def _observations():
    return st.session_state.get("onchain-collection", ResearchCollection())


def _rights():
    if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
        st.info("Observed Coin Metrics archives require local loopback access.")
        return False
    st.markdown(f"Source [Coin Metrics Community]({ATTRIBUTION}) · [CC BY-NC 4.0]({LICENSE})")
    allowed = st.checkbox(
        "Enable attributed local noncommercial research",
        key="onchain-rights",
        value=st.session_state.get("onchain-scope-granted", False),
    )
    if not allowed and st.session_state.get("onchain-scope-granted"):
        public_scope.mark_revocation(st.session_state)
    st.session_state["onchain-scope-granted"] = allowed
    if allowed:
        st.session_state["onchain-shared-scope-started"] = True
    if not allowed:
        for key in tuple(st.session_state):
            if key.startswith(
                (
                    "onchain-collection",
                    "onchain-attempt",
                    "onchain-file",
                    "onchain-attest",
                    "onchain-checksum",
                    "onchain-context",
                )
            ):
                del st.session_state[key]
    return allowed or bool(public_scope.chain(st.session_state).archives)


def _acquire(code, mode, service):
    spec = SPECS[code]
    if mode == "Direct archive":
        if st.button("Read official archive", key=f"onchain-fetch-{code}"):
            archive, reason = service.get(code, permitted=True)
            st.session_state[f"onchain-attempt-{code}"] = reason
            if archive:
                _remember(archive)
        reason = st.session_state.get(f"onchain-attempt-{code}")
        if reason:
            st.warning(reason)
        return
    st.markdown(f"[Download {spec.filename}]({spec.url})")
    upload = st.file_uploader(
        f"Official {spec.filename}", type="csv", max_upload_size=5, key=f"onchain-file-{code}"
    )
    proof = st.file_uploader(
        "Optional SHA-256 companion", max_upload_size=1, key=f"onchain-checksum-{code}"
    )
    attested = st.checkbox(
        "I obtained this file from the named official archive", key=f"onchain-attest-{code}"
    )
    if not st.button(
        "Admit archive", disabled=not (upload and attested), key=f"onchain-import-{code}"
    ):
        return
    if upload.size > MAX_BYTES or (proof and proof.size > 256):
        st.error("Archive or checksum exceeds the upload limit.")
        return
    try:
        archive = read_archive(
            upload.getvalue(),
            code,
            datetime.now(UTC),
            permitted=True,
            filename=upload.name,
            attested=attested,
            checksum=proof.getvalue() if proof else None,
        )
    except (ValueError, UnicodeError, csv.Error) as exc:
        st.error(f"Archive rejected · {exc}")
        return
    _remember(archive)


def _remember(archive):
    try:
        st.session_state["onchain-collection"] = _observations().add(archive, permitted=True)
    except ValueError as exc:
        st.warning(str(exc))


def _chart(rows, metric, period, now):
    first, last = period
    window = metric_window(rows, metric, first, last, now)
    st.caption(
        f"{first:%Y-%m-%d} to {last:%Y-%m-%d} UTC · "
        f"{window.coverage.eligible:,}/{window.coverage.expected:,} eligible days"
    )
    if window.latest:
        st.caption(f"Last measured {window.latest.start:%Y-%m-%d} UTC · {window.freshness}")
    else:
        st.info(f"{metric} is unavailable in the admitted source scope.")
    selected = [item for _, item in window.points if item is not None]
    if not selected:
        if window.latest:
            st.info("No eligible observations in the selected calendar window.")
        return
    last_value = selected[-1]
    st.metric(str(metric), f"{last_value.value:,.6g} {last_value.unit}")
    line = go.Scattergl(
        x=[day for day, _ in window.points],
        y=[float(row.value) if row is not None else None for _, row in window.points],
        mode="lines+markers" if len(selected) == 1 else "lines",
        name=str(metric),
        connectgaps=False,
        line={"color": "#64e5b5", "width": 2},
    )
    fig = go.Figure(line)
    fig.update_layout(
        height=300,
        yaxis_title=last_value.unit,
        margin={"l": 12, "r": 12, "t": 15, "b": 32},
        xaxis={"range": [first.isoformat(), (last + DAY).isoformat()]},
    )
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def _evidence(rows, asset, anchor, now):
    default = (
        "Stablecoin supply expansion" if asset.kind != "native" else "Network activity expansion"
    )
    names = [h.name for h in REGISTRY]
    choice = st.selectbox(
        "Hypothesis", names, index=names.index(default), key=f"onchain-evidence-{asset.symbol}"
    )
    definition = next(h for h in REGISTRY if h.name == choice)
    result = assess(definition, rows, asset, anchor, now)
    st.subheader(result.state)
    st.caption(f"{result.version} · measurement window ends {anchor:%Y-%m-%d} 00:00 UTC")
    st.table(
        [
            {
                "Required metric": r.metric,
                "Window operation": r.change,
                "Direction": "up" if r.direction > 0 else "down",
                "Threshold": str(r.threshold),
            }
            for r in definition.requirements
        ]
    )
    for label, features in (("Supports", result.supports), ("Contradicts", result.contradictions)):
        for feature in features:
            formatted = (
                f"{feature.value:.2%}"
                if feature.rule.change in {"mean change", "endpoint change", "percentile"}
                else f"{feature.value:.6g}"
            )
            st.write(f"{label} · {feature.rule.metric} {formatted}")
            st.caption(
                f"{len(feature.revisions)} eligible UTC days · {feature.start:%Y-%m-%d} to "
                f"{feature.end:%Y-%m-%d} · feature revision {feature.revision[:16]}"
            )
    if result.missing:
        st.info("Missing evidence · " + " / ".join(result.missing))
    st.caption("Alternative explanations · " + " / ".join(definition.alternatives))
    if definition.optional:
        st.caption(
            "Optional corroboration · "
            + " / ".join(
                f"{m} {'available' if m in result.optional_observed else 'unavailable'}"
                for m in definition.optional
            )
        )
    if result.confirmed:
        st.caption(
            f"Available locally {result.confirmed:%Y-%m-%d %H:%M:%S} UTC · revised historical snapshot"
        )


def _mining(rows, asset, period, now):
    if asset != BTC:
        st.info("Mining is specific to Bitcoin. Select BTC to inspect issuance and fee revenue.")
        return
    issuance = [
        r for r in rows if r.metric == Metric.SUBSIDY and period[0] <= r.start.date() <= period[1]
    ]
    fees = {r.end: r.value for r in rows if r.metric == Metric.FEES}
    if issuance and issuance[-1].end in fees:
        row = issuance[-1]
        total = row.value + fees[row.end]
        st.metric("Reported issuance plus network fees", f"{total:,.8f} BTC")
        if total:
            st.caption(
                f"Fee share {fees[row.end] / total:.2%} · measured {row.start.date():%Y-%m-%d} UTC"
            )
    _chart(rows, Metric.SUBSIDY, period, now)
    st.caption(
        "Issuance plus transaction fees measures potential block revenue. Miner profitability requires costs."
    )
    _chart(rows, Metric.HASHRATE, period, now)
    st.caption("Coin Metrics daily BTC hash-rate estimate, normalized from TH/s to hash/s.")
    st.info("Direct difficulty and mining pool distribution are unavailable from this archive.")


def _historical(rows, asset, anchor, now, market):
    st.caption("Retrospective study · predeclared 10% transaction expansion · 365 candidate dates")
    horizon = st.selectbox("Forward horizon in days", (7, 30, 90, 180), key="onchain-horizon")
    if st.button("Evaluate complete historical paths", key="onchain-study"):
        events = cohort_from_activity(rows, asset, anchor, now)
        result = event_study(events, rows, asset, now, horizon=horizon)
        st.session_state["onchain-context-study"] = (
            (asset, anchor, horizon, _study_key(rows)),
            result,
        )
    previous = st.session_state.get("onchain-context-study")
    if previous and previous[0] == (asset, anchor, horizon, _study_key(rows)):
        _study_summary(previous[1])
    with st.expander("Earlier-phase comparisons"):
        st.caption(
            "CoinLore fiat-USD reference marks and Coin Metrics transaction counts use separate sources."
        )
        if market is None or asset.symbol not in ("BTC", "ETH") or asset.kind != "native":
            st.info("A compatible CoinLore daily price scope is unavailable.")
        elif st.button("Compare with CoinLore prices"):
            asset_id = next(i for i in HISTORY_IDS if KNOWN_ASSETS[i][0] == asset.symbol)
            snapshot, reason = market.history_snapshot(asset_id, 365)
            if snapshot is None:
                st.info(f"CoinLore comparison unavailable · {reason}")
            else:
                try:
                    cutoff = datetime.now(UTC)
                    series = from_coinlore(snapshot, cutoff)
                    result = market_context(rows, series, asset, anchor, cutoff)
                    technical = coinlore_technical(series, anchor, cutoff) if result else None
                except ValueError as exc:
                    st.info(f"CoinLore comparison unavailable · {exc}")
                else:
                    if result and result.association is not None:
                        st.metric("Change correlation", f"{result.association:.3f}")
                        st.caption(
                            f"{result.pairs} paired UTC days · {len(result.revisions)} input revisions · association only"
                        )
                        if technical:
                            _render_context(technical)
                    else:
                        st.info(
                            "Thirty contiguous aligned returns and nonconstant changes are required."
                        )
        sentiment = sentiment_context(
            public_scope.sentiment(st.session_state),
            asset,
            anchor,
            now,
        )
        if sentiment:
            _render_context(sentiment)
        else:
            st.info(
                "No already admitted Bitcoin-oriented sentiment release matches this UTC boundary."
            )
        try:
            derivatives = derivatives_context(
                public_scope.derivatives(st.session_state),
                asset,
                anchor,
                now,
                permitted=True,
            )
        except ValueError:
            derivatives = None
        if derivatives:
            _render_context(derivatives)
        else:
            st.info("No eligible Phase 05 funding history aligns to this asset and UTC boundary.")
        st.caption("Historical portfolio-risk context requires a consented local snapshot.")


def _render_context(item):
    display = f"{item.value:.4%}" if item.unit == "fraction" else f"{item.value:.2f} {item.unit}"
    st.metric(item.name, display)
    st.caption(
        f"{len(item.revisions)} revisions · locally acquired by {item.available:%Y-%m-%d %H:%M:%S} UTC"
    )


def _study_key(rows):
    return tuple(sorted({(r.receipt.fingerprint, r.receipt.acquired) for r in rows}))


def _study_summary(result):
    st.caption(result.scope)
    st.write(
        f"{result.candidate_dates} candidate dates · {result.missing_feature_windows} missing feature windows · "
        f"{result.nonqualifying} nonqualifying · {result.qualifying} qualifying"
    )
    _study_arm("Qualifying cohort", result)
    benchmark = result.benchmark
    if benchmark is not None:
        _study_arm("Unconditional benchmark · all feature-eligible dates", benchmark)
        if result.benchmark_relative_mean is not None:
            excess = result.benchmark_relative_mean * 100
            st.metric("Cohort minus benchmark mean", f"{excess:+.4f} pp")
    if result.exploratory_mean is not None:
        st.caption(
            f"Median cohort drawdown {median(r.drawdown for r in result.outcomes):.2%} · "
            f"median annualized volatility {median(r.annualized_volatility for r in result.outcomes):.2%}"
        )
    st.caption(
        "Outcome paths overlap and the benchmark includes qualifying dates. Nonoverlap is a count. "
        "These descriptive differences do not support statistical inference."
    )


def _study_arm(title, arm):
    st.subheader(title)
    st.write(
        f"{len(arm.outcomes)} complete · {arm.nonoverlapping} nonoverlapping · "
        f"{arm.censored} right-censored · {arm.incomplete} incomplete paths · "
        f"{arm.missing_entry} missing entry · {arm.incompatible} incompatible"
    )
    if arm.exploratory_mean is not None:
        st.metric("Descriptive mean forward return", f"{arm.exploratory_mean:.2%}")
    else:
        st.info("At least 30 complete outcomes are required to report the descriptive mean.")


def _provenance(collection, code, rows):
    for archive in collection.archives:
        if archive.spec.code == code:
            st.markdown(f"[Exact official CSV source]({archive.receipt.source})")
            st.write(
                f"{archive.receipt.origin.title()} archived data · received "
                f"{archive.receipt.acquired:%Y-%m-%d %H:%M:%S} UTC"
            )
            st.code(archive.receipt.fingerprint, language=None)
            if archive.receipt.attested:
                st.caption(
                    "User-attested source. A companion hash match verifies the supplied pair."
                )
            last = max((r.end for r in rows if r.receipt == archive.receipt), default=None)
            st.caption(
                f"{archive.delivered:,} delivered CSV rows · latest eligible boundary "
                f"{last:%Y-%m-%d}"
                if last
                else f"{archive.delivered:,} delivered CSV rows"
            )
    if rows:
        metrics = sorted({r.metric for r in rows})
        first, final = min(r.start for r in rows).date(), max(r.start for r in rows).date()
        st.dataframe(
            [
                {
                    "Metric": metric,
                    "Expected in archive window": c.expected,
                    "Eligible": c.eligible,
                    "Missing": len(c.missing),
                    "First": c.first,
                    "Last": c.last,
                }
                for metric in metrics
                for c in [coverage(rows, metric, first, final)]
            ],
            hide_index=True,
        )
    st.caption(
        "Provider completion is distinct from publication and local receipt. Per-block finality is unverified for these daily aggregates."
    )
    st.caption("Restricted payloads are held in memory. Revoking local scope clears this session.")


def _synthetic():
    from decimal import Decimal as D

    from cryptorisk.onchain.bitcoin import Output

    st.warning("Synthetic demonstration · educational calculations")
    st.metric(
        "Bitcoin block-weight utilization",
        f"{utilization(BTC.chain, 3_000_000, 4_000_000, basis='block weight'):.0%}",
    )
    st.metric("Ethereum execution fee", f"{ethereum_fee(21_000, 30_000_000_000)[0]:f} ETH")
    end = datetime(2026, 1, 1, tzinfo=UTC)
    created = end - 155 * DAY
    outputs = (
        Output("one:0", BTC, 100_000_000, created, D("20000"), created, end),
        Output("two:0", BTC, 50_000_000, created, D("40000"), created, end),
    )
    value = realized_value(
        outputs,
        end,
        universe="educational-btc-utxo",
        complete=True,
        expected_supply="1.5",
        market_price="50000",
        market_universe="educational-btc-utxo",
    )
    st.metric("Educational realized capitalization", f"{value.realized_cap:,.0f} USD")
    st.metric("Educational MVRV", str(value.mvrv))
    st.caption(f"Bitcoin subsidy at height 840,000 · {subsidy(840_000):f} BTC")


def show_onchain(directory, market=None):
    st.title("Blockchain Intelligence", anchor=False)
    mode = st.radio(
        "Data source",
        ("Direct archive", "Official CSV import", "Synthetic demonstration"),
        horizontal=True,
    )
    if mode == "Synthetic demonstration":
        _synthetic()
        return
    if not _rights():
        return
    asset_name = st.selectbox(
        "Asset / network",
        tuple(SPECS),
        format_func=lambda k: f"{SPECS[k].asset.symbol} · {SPECS[k].asset.chain}",
    )
    spec = SPECS[asset_name]
    if st.session_state.get("onchain-scope-granted"):
        _acquire(asset_name, mode, archive_service(directory))
    now = datetime.now(UTC)
    collection = public_scope.chain(st.session_state)
    try:
        view = collection.snapshot(asset_name, now, permitted=True)
        rows = view.rows
    except ValueError as exc:
        st.error(f"Dataset conflict · {exc}")
        return
    selected = [a for a in collection.archives if a.spec == spec]
    if not selected:
        st.info("Load an official dataset to research this network.")
    if selected and view.issues:
        omitted = sum(issue.reason.startswith("ambiguous") for issue in view.issues)
        st.warning(
            f"{omitted:,} ambiguous omissions quarantined · "
            f"{len(view.issues) - omitted:,} explicitly withdrawn."
        )
    if asset_name == "sol":
        st.info(NO_SOL)
    section = st.selectbox("Research section", TABS)
    period = None
    if section in {"Network", "Stablecoins", "Mining", "Holder metrics"}:
        days = WINDOWS[st.selectbox("Chart history", tuple(WINDOWS), index=1)]
        yesterday = now.date() - DAY
        latest_export = max(selected, key=lambda archive: archive.receipt.acquired, default=None)
        default = min(latest_export.last_date, yesterday) if latest_export else yesterday
        last = st.date_input(
            "Chart end day (UTC)",
            value=default,
            max_value=yesterday,
            min_value=datetime(2009, 1, 3).date(),
            key=f"onchain-period-{asset_name}-{default}",
        )
        first = (
            min((a.first_date for a in selected), default=last)
            if days == 10_000
            else last - (days - 1) * DAY
        )
        period = min(last, first), last
    end = max((r.end for r in rows), default=now.replace(hour=0, minute=0, second=0, microsecond=0))
    if rows and section in {"Evidence", "Historical research"}:
        anchors = sorted(
            {r.end for r in rows if section == "Evidence" or r.metric == Metric.TRANSACTIONS},
            reverse=True,
        )[:365]
        if not anchors:
            st.info("This archive has no transaction history for the study.")
            return
        end = st.selectbox(
            "Measurement end (UTC)",
            anchors,
            format_func=lambda stamp: f"{stamp:%Y-%m-%d} 00:00",
            key=f"onchain-anchor-{asset_name}",
        )
    if section == "Network":
        st.caption(
            "Addresses count on-chain identifiers. Transaction activity can reflect batching and automation."
        )
        metric = st.selectbox("Network metric", NETWORK)
        _chart(rows, metric, period, now)
        last = max(
            (
                r.end
                for r in rows
                if r.metric == metric and period[0] <= r.start.date() <= period[1]
            ),
            default=None,
        )
        if last is not None:
            change = construct(rows, spec.asset, rule(metric, "mean change", 1, "0"), last, now)
            rank = construct(rows, spec.asset, rule(metric, "percentile", 1, "0"), last, now)
            if change:
                st.caption(f"Latest weekly mean vs prior week {change.value:+.2%}")
            if rank:
                st.caption(
                    f"Latest day percentile against 30 earlier eligible days {rank.value:.2%}"
                )
        if metric == Metric.FEES:
            st.caption(
                "Daily aggregate fees in native units. Transaction-level dispersion and usage by component require receipts."
            )
    elif section == "Whales and exchanges":
        st.info(
            "Transaction-level coverage, historical prices and verified labels are unavailable. Transfer size does not identify ownership or trades."
        )
    elif section == "Stablecoins":
        if asset_name in STABLES:
            stable = STABLES[asset_name]
            st.markdown(f"[Issuer or protocol]({stable.source}) · {stable.supply_definition}")
            st.code(stable.asset.address, language=None)
            _chart(rows, Metric.SUPPLY, period, now)
            mark = next(
                (
                    r
                    for r in reversed(rows)
                    if r.metric == Metric.PRICE and period[0] <= r.start.date() <= period[1]
                ),
                None,
            )
            if mark:
                st.metric("Archived USD peg deviation", f"{peg_deviation(mark.value):+.4%}")
                episodes = peg_episodes(
                    tuple(r for r in rows if r.start.date() <= period[1]), stable.asset, now
                )
                if episodes:
                    episode = episodes[-1]
                    st.caption(
                        f"Latest daily deviation episode at the 1% threshold · {episode.days} day(s) · "
                        f"extreme {episode.extreme:+.2%} · {episode.state}"
                    )
            st.caption(
                "Supply describes the archive's reporting universe. Mint, redeem, treasury and bridge receipts require separate evidence."
            )
        else:
            st.info(
                "Select an Ethereum USDT, USDC or DAI contract to inspect chain-specific supply."
            )
    elif section == "DeFi":
        st.info(
            "No approved observed TVL or token-level collateral feed is admitted. Economic TVL requires verified lineage."
        )
    elif section == "Mining":
        _mining(rows, spec.asset, period, now)
    elif section == "Holder metrics":
        if spec.asset == BTC:
            _chart(rows, Metric.MVRV, period, now)
            st.caption(
                "Provider-reported BTC market capitalization divided by provider realized capitalization."
            )
        st.info(
            "A standalone realized-cap series, SOPR and holder-age observations are unavailable. "
            "The BTC reference calculations are available in Synthetic demonstration."
        )
    elif section == "Evidence":
        _evidence(rows, spec.asset, end, now)
    elif section == "Historical research":
        _historical(rows, spec.asset, end, now, market)
    else:
        _provenance(collection, asset_name, rows)
        if view.issues:
            with st.expander("Quarantined omissions and explicit withdrawals"):
                st.dataframe(
                    [
                        {
                            "Day": issue.day,
                            "Metric": issue.metric,
                            "Status": issue.reason,
                            "Receipt": issue.receipt.acquired,
                            "Prior revision": issue.prior_revision,
                        }
                        for issue in view.issues
                    ],
                    hide_index=True,
                )
