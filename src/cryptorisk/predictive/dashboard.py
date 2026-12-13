"""Local exploratory Backtesting Laboratory. No trading or model file uploads."""

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.crisis import FROZEN_KEY
from cryptorisk.crisis.stress import Shock, stress
from cryptorisk.intelligence.dashboard import archive_scope
from cryptorisk.intelligence.integrations import DERIVATIVE_PERMISSION, MACRO_PERMISSION
from cryptorisk.intelligence.research import SENTIMENT_SCOPE, Research
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.intelligence.venue import SPOT_SCOPE
from cryptorisk.macro.events import GPO_RIGHTS
from cryptorisk.onchain.contracts import DAY, PERMISSION, midnight
from cryptorisk.predictive import public_scope
from cryptorisk.predictive.ablation import evaluate_families
from cryptorisk.predictive.authentication import Protocol, reconstruct_fit
from cryptorisk.predictive.backtest import (
    STRATEGIES,
    Costs,
    deployment_cohort,
    financial_statistics,
    simulate,
)
from cryptorisk.predictive.diagnostics import assess_families, detect, source_series
from cryptorisk.predictive.evaluate import (
    START,
    artifact_fingerprint,
    release_packet,
)
from cryptorisk.predictive.events import (
    EVENT_SCOPE,
    anomalies,
    events,
    incident_matches,
    legislative_actions,
    study,
)
from cryptorisk.predictive.history import (
    ASSETS,
    FEATURES,
    HORIZONS,
    TRAIN_SCOPE,
    VENUE_SCOPE,
    reference_prices,
)
from cryptorisk.predictive.release_events import admit_releases, endpoint
from cryptorisk.predictive.venue import sol_daily
from cryptorisk.providers import ProviderError

D = Decimal
LAB = "Backtesting Laboratory"


def present(value, form):
    return "Unavailable" if value is None else format(value, form)


def show_models(research, asset, end, venue):
    st.caption(
        "Archived reference observations support exploratory local evaluation. Predictive release is withheld."
    )
    horizon = st.selectbox("Outcome horizon (days)", HORIZONS, index=2)
    fee = st.number_input("Per-side proportional cost (basis points)", 0, 500, 20)
    approved = st.checkbox("Enable attributed local noncommercial experimental fitting")
    rolling = st.checkbox("Use rolling three-year selection training windows")
    if not st.button("Evaluate fixed chronological protocol", disabled=not approved or end is None):
        return
    fit_scope = replace(research, permissions=research.permissions | {TRAIN_SCOPE})
    start = (
        START
        if (end - START).days > 366 and research.cutoff.basis == Basis.LATEST
        else end - 365 * DAY
    )
    with st.spinner("Reconstructing features and separate outcomes"):
        protocol = Protocol(
            asset,
            venue[0].end if venue else start,
            end,
            horizon,
            D(fee),
            1095 if rolling else None,
        )
        if venue:
            fit_scope = replace(fit_scope, permissions=fit_scope.permissions | {VENUE_SCOPE})
        sample, result = reconstruct_fit(fit_scope, protocol, venue=venue)
    st.caption(
        f"Price closes {sample.marks:,}/{sample.expected:,} · Complete decisions and outcomes {len(sample.examples):,} ({sample.coverage:.1%})"
    )
    st.write(", ".join(f"{k} {v}" for k, v in sample.exclusions))
    st.caption(f"{sample.instrument} · Features " + ", ".join(FEATURES))
    packet = release_packet(asset, horizon, result, sample.permissions)
    st.info("Prediction unavailable. " + " ".join(packet.blockers))
    st.dataframe(
        [
            {"Selection year": y, "Training rows": t, "Independent outcomes": e, "Purged": p}
            for y, t, e, p in result.folds
        ],
        hide_index=True,
    )
    st.write(
        f"Final fit {result.train:,} · Calibration candidates {result.validation:,} · Held-out independent outcomes {result.holdout:,}"
    )
    if not result.rows:
        return
    st.write(
        f"Selected on earlier folds: {result.selected} · Held-out net positive prevalence {result.prevalence:.1%}"
    )
    st.dataframe(
        [
            {
                "Model": r.name,
                "Accuracy": present(r.classification.accuracy, ".1%"),
                "Balanced accuracy": present(r.classification.balanced, ".1%"),
                "Precision": present(r.classification.precision, ".1%"),
                "Recall": present(r.classification.recall, ".1%"),
                "F1": present(r.classification.f1, ".1%"),
                "False positives": present(r.classification.fpr, ".1%"),
                "Brier": round(r.brier, 4),
                "Log loss": round(r.loss, 4),
                "Selective accuracy": present(r.selective.accuracy, ".1%"),
                "Selected coverage": present(r.selective.coverage, ".1%"),
                "Hypothetical net": f"{r.cumulative_signal_return:+.2%}",
            }
            for r in result.rows
        ],
        hide_index=True,
    )
    selected = next(r for r in result.rows if r.name == result.selected)
    fig = go.Figure()
    fig.add_scatter(x=(0, 1), y=(0, 1), mode="lines", name="Equal forecast / observed")
    fig.add_scatter(
        x=[r.mean_probability for r in selected.calibration],
        y=[r.observed_frequency for r in selected.calibration],
        mode="markers",
        name=selected.name,
        customdata=[r.count for r in selected.calibration],
        hovertemplate="Mean estimate %{x:.2f}<br>Observed %{y:.2f}<br>n=%{customdata}<extra></extra>",
    )
    fig.update_layout(
        height=335, xaxis_title="Historical forecast bin mean", yaxis_title="Observed frequency"
    )
    st.plotly_chart(fig, width="stretch")
    with st.expander("Evaluation detail and model identity"):
        st.write("Confusion matrix counts")
        st.json({name: getattr(selected.classification, name) for name in ("tp", "fp", "tn", "fn")})
        st.write("Predeclared trend-proxy cohorts")
        st.dataframe(
            [
                {"Regime proxy": k, "Independent outcomes": n, "Accuracy": present(a, ".1%")}
                for k, n, a in selected.by_regime
            ],
            hide_index=True,
        )
        st.dataframe([asdict(r) for r in result.returns], hide_index=True)
        if result.paired_brier_interval is not None:
            st.write(
                f"Paired Brier difference versus prevalence, descriptive 90% block interval {result.paired_brier_interval[0]:+.4f} to {result.paired_brier_interval[1]:+.4f}."
            )
        st.write("Validation Brier scores")
        st.dataframe(result.validation_scores)
        if result.model.coefficients:
            st.write("Model association coefficients")
            st.dataframe(
                list(zip(("Intercept", *FEATURES), result.model.coefficients, strict=True))
            )
        st.code(artifact_fingerprint(result))


def show_backtest(research, asset, end, venue):
    currency = "USDT" if venue else "USD"
    if end is None:
        st.info("Read an eligible USD history to test a reference scenario.")
        return
    horizon = st.selectbox("Simulation length (days)", (90, 180, 365, 730), index=2)
    strategy = st.selectbox("Strategy", STRATEGIES)
    capital = st.number_input(f"Capital initially available ({currency})", 1, 1_000_000, 10000)
    fees = st.number_input("Fee per fill (basis points)", 0, 500, 10)
    spread = st.number_input("Half-spread per fill (basis points)", 0, 500, 5)
    slippage = st.number_input("Slippage per fill (basis points)", 0, 500, 5)
    st.caption(
        "Theoretical reference-close simulation. A decision can fill at the next close only. Unallocated cash earns zero. Ending holdings are marked."
    )
    selected = st.date_input("Simulation ending close (UTC)", end.date(), max_value=end.date())
    end = midnight(selected)
    if not st.button("Compare strategies"):
        return
    available = venue or reference_prices(research, asset)
    prices = tuple(p for p in available if end - horizon * DAY <= p.end <= end)
    if len(prices) != horizon + 1:
        st.warning(
            f"Complete calculation withheld. {len(prices)}/{horizon + 1} exact daily reference marks."
        )
        return
    costs = Costs(D(fees), D(spread), D(slippage))
    examples = tuple(
        simulate(prices, name, D(capital), costs)
        for name in dict.fromkeys((strategy, *STRATEGIES[:4]))
    )
    chart = go.Figure()
    for result in examples:
        chart.add_scatter(
            x=[t for t, _ in result.nav],
            y=[float(v) for _, v in result.nav],
            mode="lines",
            name=result.strategy,
        )
    chart.update_layout(yaxis_title=f"Hypothetical equity ({currency})", height=360)
    st.plotly_chart(chart, width="stretch")
    st.dataframe(
        [
            {
                "Strategy": r.strategy,
                f"Net ending {currency}": f"{r.terminal:,.2f}",
                "Net return": f"{r.performance:+.2%}",
                "Zero-cost return": f"{simulate(prices, r.strategy, D(capital), Costs(D(0))).performance:+.2%}",
                "Max drawdown": f"{r.drawdown:.2%}",
                f"Costs {currency}": f"{r.total_cost:,.2f}",
                "Turnover": f"{r.turnover:.2f}×",
            }
            for r in examples
        ],
        hide_index=True,
    )
    st.dataframe(
        [
            {"Risk measure": key, "Value": present(value, ".4f")}
            for key, value in financial_statistics(
                examples[0], currency, research.cutoff.recorded
            ).items()
        ],
        hide_index=True,
    )
    cohort = deployment_cohort(
        tuple(p for p in available if p.end <= end), D(capital), costs, days=180
    )
    if cohort:
        st.dataframe(
            [
                {
                    "180-day comparison": series[0].strategy,
                    "Episodes": len(series),
                    f"Median terminal {currency}": f"{median(r.terminal for r in series):,.2f}",
                }
                for series in zip(*cohort, strict=True)
            ],
            hide_index=True,
        )
    with st.expander("Recent reference fills"):
        st.dataframe(
            [
                {
                    "Decision UTC": row.decision,
                    "Reference fill UTC": row.end,
                    "Units": f"{row.delta:+.8f}",
                    "Price": str(row.price),
                    "Cost": f"{row.cost:.2f}",
                    "Cash": f"{row.cash:.2f}",
                }
                for row in examples[0].fills[-40:]
            ],
            hide_index=True,
        )


def show_incidents(research, asset, venue=()):
    if research.cutoff.basis != Basis.LATEST:
        st.info(
            "These historical outcomes use the retrospective archive view. No verified historic price-acquisition clock is available."
        )
        return
    approved = st.session_state.get("crisis-scope-granted", False)
    if not approved:
        st.info(
            "Enable local crisis research in Financial Crisis Laboratory to use admitted incident sources."
        )
    releases = (
        public_scope.releases(st.session_state, research.cutoff) if asset == "SOL" and venue else ()
    )
    if releases:
        st.caption(
            f"{len(releases)} automatically admitted official SOL client publications. "
            "Software publications are grouped by release line and do not establish network incidents."
        )
    if asset == "SOL" and venue:
        if st.checkbox("Use founder-attested official SOL client release metadata"):
            series = st.selectbox("Release publisher", ("legacy", "agave"))
            st.markdown(f"[Official release listing]({endpoint(series)})")
            upload = st.file_uploader("Official release listing JSON", type="json")
            if upload is not None:
                try:
                    imported = admit_releases(
                        upload.getvalue(), series, datetime.now(UTC), permitted=True
                    )
                    releases = tuple({row.identity: row for row in (*releases, *imported)}.values())
                except (ValueError, TypeError, RecursionError):
                    st.warning("The supplied release listing could not be validated.")
                else:
                    st.caption(
                        f"{len(releases)} stable client releases from a founder-attested listing. Software releases do not establish network outages."
                    )
    if not st.button("Study archived incidents and return anomalies"):
        return
    marks = venue or reference_prices(research, asset)
    alerts = anomalies(marks)
    legislative = legislative_actions(
        public_scope.bills(st.session_state),
        research.cutoff,
        {GPO_RIGHTS},
    )
    verified_incidents = events(research.cutoff, {EVENT_SCOPE} if approved else set())
    supported = (*verified_incidents, *releases, *legislative)
    st.caption(
        f"{len(legislative)} legislative actions available as grouped context. First-publication times can be unknown."
    )
    if marks:
        close = marks[-1].end
        beginning = max(marks[0].end, close - 365 * DAY)
        statistics = []
        permission = research.permissions | ({VENUE_SCOPE} if venue else set())
        for name, series in source_series(research, asset, marks, beginning, close).items():
            output = detect(series, beginning, close, research.cutoff, permission)
            audit = assess_families(verified_incidents, output, research.cutoff)
            statistics.append(
                {
                    "Series": name,
                    "Assessed days": sum(row.score is not None for row in output),
                    "Unassessed days": sum(row.score is None for row in output),
                    "Alerts": sum(row.state == "alert" for row in output),
                    "Matched families": audit.alerted_families,
                    "Unlabelled alerts": audit.unlabelled_alerts,
                }
            )
        st.dataframe(statistics, hide_index=True)

    benchmark = () if venue else reference_prices(research, "ETH" if asset == "BTC" else "BTC")
    cutoff = replace(
        research.cutoff,
        recorded=max((r.received for r in releases), default=research.cutoff.recorded),
    )
    impacts = tuple(
        i for event in supported if (i := study(event, asset, marks, benchmark, cutoff))
    )
    st.dataframe(
        [
            {
                "Event": row.event.identity,
                "Family": row.event.family,
                "Source": row.event.source,
                "Publication UTC": row.event.public,
                "Timing precision": row.event.precision,
                "7-day return": f"{row.outcome.gross:+.2%}",
                "Relative": present(row.relative, "+.2%"),
                "Pre-event control median": present(row.control_median, "+.2%"),
                "Controls": row.controls,
            }
            for row in impacts
        ],
        hide_index=True,
    )
    from cryptorisk.predictive.events import similar_incidents

    if impacts and not similar_incidents(impacts[-1], impacts[:-1]):
        st.caption(
            "Outcomes are available for selected publications. Fewer than five earlier compatible incident families prevents an analogue ranking."
        )
    families, hit, matched, unmatched = incident_matches(verified_incidents, alerts)
    st.write(
        f"{len(alerts)} retrospective alerts · {hit}/{families} eligible incident families matched · {matched} near events · {unmatched} unclassified"
    )
    st.caption(
        "Matched alerts are proximity diagnostics. Unmatched alerts lack labels and do not establish false alarms. The archive does not verify real-time detection or lead time."
    )
    if alerts:
        st.dataframe(
            [
                {
                    "Close UTC": r.end,
                    "Daily return": f"{r.change:+.2%}",
                    "Robust score": float(r.score),
                }
                for r in alerts[-40:]
            ],
            hide_index=True,
        )


def show_ablation(research, asset, end, venue):
    advanced = st.checkbox("Include reconstructed indices, regimes and macro features")
    if research.cutoff.basis != Basis.LATEST:
        st.caption(
            "Decision-time replay requires eligible historical price receipts and source publication dates."
        )
        advanced = True
        end = end or replace(research, cutoff=replace(research.cutoff, basis=Basis.LATEST)).end(
            asset
        )
    st.caption(
        "Exploratory comparison on matched dates. Prior holdout outcomes have been inspected. "
        "Latest-revised data support retrospective research only."
    )
    horizon = st.selectbox("Matched outcome horizon (days)", HORIZONS, index=2)
    consent = st.checkbox(
        "Authorize attributed local noncommercial fitting for these selected sources"
    )
    if not st.button(
        "Run matched feature comparisons",
        disabled=not consent or end is None,
    ):
        return
    scope = research.permissions | ({TRAIN_SCOPE, VENUE_SCOPE} if venue else {TRAIN_SCOPE})
    start = min(p.end for p in venue) if venue else START
    if research.cutoff.basis != Basis.LATEST:
        start = max(start, end - 365 * DAY)
    protocol = Protocol(asset, start, end, horizon, D(20))
    if protocol.start >= end:
        st.info("The admitted reference history has insufficient chronological coverage.")
        return
    with st.spinner("Reconstructing admitted features and matching chronological cohorts"):
        identity, panel, results = evaluate_families(
            replace(research, permissions=scope), protocol, venue=venue, advanced=advanced
        )
    st.caption(
        f"Experiment {identity[:16]} · {len(panel.sample.examples):,} complete price-path decisions"
    )
    if panel.training_blocked:
        st.info("Publisher fitting permission unavailable for " + ", ".join(panel.training_blocked))
    if not panel.sample.examples:
        st.warning("No complete eligible decision and outcome windows for this information view.")
    st.download_button(
        "Export local comparison report",
        json.dumps(
            {
                "experiment": identity,
                "asset": asset,
                "instrument": panel.sample.instrument,
                "horizon_days": horizon,
                "information_view": research.cutoff.basis.value,
                "retrospective": research.cutoff.basis == Basis.LATEST,
                "release_eligible": False,
                "comparisons": [asdict(row) for row in results],
            },
            indent=2,
            allow_nan=False,
        ),
        file_name=f"{asset.lower()}-exploratory-feature-comparisons.json",
        mime="application/json",
    )
    for result in results:
        name = " + ".join(result.families)
        with st.expander(name):
            st.write(
                f"{result.matched:,} matched dates. Train, validation and test cohorts in chronological order."
            )
            st.dataframe(
                [{"Count": n, "First": first, "Last": last} for n, first, last in result.cohorts],
                hide_index=True,
            )
            if advanced:
                st.caption(
                    f"Calendar availability {result.eligible_fraction:.1%} · C5 requires at least 95% and the separate release gates."
                )
            if result.familywise_pvalue is not None:
                st.caption(
                    f"Exploratory family-wise adjusted p-value {result.familywise_pvalue:.3f}"
                )
            if result.blocker:
                st.info(result.blocker)
                continue
            st.dataframe(
                [
                    {
                        "Model": row.name,
                        "Accuracy": row.classification.accuracy,
                        "Balanced accuracy": row.classification.balanced,
                        "Brier": row.brier,
                        "Log loss": row.log_loss,
                        "Selective coverage": row.test_at_frozen_threshold.stats.coverage,
                        "Net selected return": row.test_at_frozen_threshold.net,
                        "Daily equity drawdown": row.test_at_frozen_threshold.drawdown,
                    }
                    for row in result.models
                ],
                hide_index=True,
            )
            if advanced and len(result.models) > 1:
                selected = next(
                    (model for model in result.models if model.name == "expanded"), None
                )
                if selected is not None:
                    st.dataframe(
                        [asdict(item) for item in selected.by_regime if item.count], hide_index=True
                    )
    st.info("Predictive release remains unavailable.")


def show_lab(directory):
    if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
        st.info("Open this research lab only in its local loopback session.")
        return
    st.title(LAB, anchor=False)
    collection = archive_scope(directory)
    asset = st.selectbox("Research asset", ASSETS)
    view = st.selectbox("Information view", tuple(Basis), format_func=lambda item: item.value)
    now = datetime.now(UTC)
    sources = {PERMISSION} if collection.archives else set()
    sentiment = public_scope.sentiment(st.session_state)
    if sentiment is not None and st.checkbox("Include admitted Bitcoin-oriented sentiment"):
        sources.add(SENTIMENT_SCOPE)
        st.caption(
            "Bitcoin-oriented Fear & Greed data from [Alternative.me](https://alternative.me/crypto/fear-and-greed-index/#api)."
        )
    macro = public_scope.macro(st.session_state)
    derivatives = public_scope.derivatives(st.session_state)
    if macro.snapshots:
        sources.add(MACRO_PERMISSION)
    if derivatives.available:
        sources.add(DERIVATIVE_PERMISSION)
    spot = public_scope.spot(st.session_state)
    if spot:
        sources.add(SPOT_SCOPE)
    research = Research(
        collection, frozenset(sources), Cutoff(now, now, view), sentiment, macro, derivatives, spot
    )
    venue = ()
    if asset == "SOL":
        st.caption(
            f"Coin Metrics SOL/USD eligible closes: {len(reference_prices(research, asset))}."
        )
        enabled = st.checkbox(
            "Enable Binance Vision local noncommercial SOL/USDT research",
            key="predictive-sol-grant",
        )
        venue = public_scope.venue(st.session_state)
        if not enabled:
            st.session_state.pop("predictive-sol-history", None)
        if enabled:
            st.markdown(
                "[Binance Vision market data and terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md)"
            )
            if st.button("Read SOL/USDT daily spot history"):
                try:
                    with st.spinner("Checking the complete SOL venue archive"):
                        st.session_state["predictive-sol-history"] = sol_daily(
                            directory, {VENUE_SCOPE}
                        )
                except (OSError, ProviderError, ValueError):
                    st.session_state.pop("predictive-sol-history", None)
                    st.warning("The approved SOL venue history could not be admitted.")
            venue = st.session_state.get("predictive-sol-history", ()) or venue
    end = max(p.end for p in venue) if venue else research.end(asset)
    scope = "Binance Vision SOL/USDT spot daily" if venue else f"Coin Metrics {asset}/USD reference"
    st.caption(f"{scope} · Latest eligible close {end.date() if end else 'unavailable'}")
    tab = st.radio(
        "Research workspace",
        (
            "Model evaluation",
            "Feature comparisons",
            "Reference strategies",
            "Historical incidents",
            "Private exposure",
            "Data acquisition",
        ),
        horizontal=True,
    )
    if tab == "Model evaluation":
        show_models(research, asset, end, venue)
    elif tab == "Feature comparisons":
        show_ablation(research, asset, end, venue)
    elif tab == "Reference strategies":
        show_backtest(research, asset, end, venue)
    elif tab == "Historical incidents":
        show_incidents(research, asset, venue)
    elif tab == "Data acquisition":
        from cryptorisk.predictive.acquisition_ui import show_acquisition

        show_acquisition()
    elif st.checkbox("Use my frozen valuation in this local scenario"):
        valuation = st.session_state.get(FROZEN_KEY)
        if valuation is None or valuation.nav is None:
            st.info("Freeze a complete valuation in Portfolio to use this scenario.")
        else:
            symbol = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}[asset]
            shock = st.slider("Hypothetical directional shock (%)", -90, 90, -20)
            if st.button("Evaluate private scenario"):
                try:
                    result = stress(valuation, (Shock(symbol, (D(shock) / 100,)),))
                except (ArithmeticError, ValueError) as exc:
                    st.info(str(exc))
                else:
                    st.metric("Hypothetical ending value", f"{result.currency} {result.final:,.2f}")
                    st.caption(
                        f"Private frozen valuation anchor {valuation.anchor.isoformat()}. Scenario assumption supplied by you."
                    )
