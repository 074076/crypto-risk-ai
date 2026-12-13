"""Local Financial Crisis Laboratory with explicit research and scenario scopes."""

from datetime import UTC, datetime
from decimal import Decimal

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.crisis import FROZEN_KEY
from cryptorisk.crisis.catalogue import CASES, MILESTONES, chronology
from cryptorisk.crisis.contagion import CHANNELS, CreditEdge, propagate
from cryptorisk.crisis.evidence import assess, comparisons
from cryptorisk.crisis.history import ASSET_START, replay, study
from cryptorisk.crisis.stress import (
    Custody,
    Shock,
    duration_loss,
    linear_equity,
    stress,
    stressed_volatility,
)
from cryptorisk.macro.contracts import Basis, Book
from cryptorisk.macro.markets import crypto_marks
from cryptorisk.onchain.contracts import DAY, LICENSE, midnight
from cryptorisk.onchain.dashboard import archive_service
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.quant.portfolio import FIAT, Holding, Mark, MarkBook, value_portfolio

SCENARIOS = (
    "BTC price shock",
    "Broad altcoin crash",
    "Stablecoin depeg",
    "Exchange failure",
    "Interest-rate shock",
    "Liquidity contraction",
    "Inflation surprise",
    "Severe recession",
    "Global risk-off",
    "Combined multi-factor",
    "Historical price replay",
)
ASSETS = ("BTC", "ETH", "SOL")


def _pct(value):
    return Decimal(str(value)) / 100


def _demo():
    now = datetime.now(UTC)
    marks = {
        asset: Mark(
            asset=asset,
            currency="USD",
            price=Decimal(value),
            timestamp=now,
            source="Hypothetical reference fixture",
            basis="scenario",
            origin="synthetic",
        )
        for asset, value in (("bitcoin", 40000), ("ethereum", 30000), ("solana", 20000))
    }
    holdings = tuple(
        Holding(account="independent", asset=asset, quantity=Decimal(1)) for asset in marks
    )
    return value_portfolio(
        holdings, {("independent", "USD"): Decimal(10000)}, "USD", now, MarkBook(marks)
    )


def _catalogue(case, records, cutoff, recorded):
    st.subheader(case.name)
    st.caption(f"{case.classification} · {case.affected}")
    st.caption(
        f"Declared research close window {case.start} through {case.end} UTC. "
        "Dates delimit research and do not establish a first public disclosure."
    )
    for name, value in (
        ("Vulnerability", case.vulnerability),
        ("Trigger and escalation", case.trigger),
        ("Transmission", case.transmission),
        ("Response", case.response),
        ("Uncertainty and recovery limits", case.uncertainty),
    ):
        st.markdown(f"**{name}**")
        st.write(value)
    st.caption(
        "Case-specific institutional positioning and exact creditor amounts remain unavailable unless supported by a separately admitted disclosure."
    )
    st.markdown("**Primary-source chronology**")
    selected = [row for row in records if row.case == case.key]
    if not selected:
        st.info(
            "No independently admitted milestone in this information view. Cited historical background remains descriptive."
        )
    else:
        st.dataframe(
            [
                {
                    "Day": m.day,
                    "Event": m.description,
                    "Kind": m.kind,
                    "Public boundary UTC": m.public,
                    "Actual receipt UTC": m.witness.acquired,
                    "Revision": m.version[:16],
                }
                for m in selected
            ],
            hide_index=True,
        )
        for m in selected:
            st.markdown(f"[Admitted milestone source]({m.witness.source})")
            st.caption(f"{m.witness.origin} · SHA-256 {m.witness.digest}")
    if selected:
        fig = go.Figure(
            go.Scatter(
                x=[m.public for m in selected],
                y=[m.kind for m in selected],
                text=[m.description for m in selected],
                mode="markers",
                marker={"size": 11, "color": "#4edeb2"},
            )
        )
        fig.update_layout(height=225, margin={"l": 8, "r": 8, "t": 12, "b": 28})
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    for source in case.sources:
        st.markdown(f"[{source.institution}]({source.url})")
        st.caption(source.permissions)
    st.caption(
        f"{'Recorded acquisition' if recorded else 'Retrospective public chronology'} · cutoff {cutoff:%Y-%m-%d %H:%M} UTC"
    )


def _historic(case, directory, cutoff, recorded):
    st.subheader("Historical drawdown and recovery")
    asset = st.selectbox("Crypto asset", ASSETS)
    if case.traditional:
        st.info(
            "This case requires separately licensed traditional-market marks for its financial outcomes. The crypto study is a separate contemporaneous comparison, where the asset existed."
        )
    if case.start < ASSET_START[asset]:
        st.info("Asset not eligible at crisis-window start.")
        return
    st.markdown(
        f"[Coin Metrics Community](https://github.com/coinmetrics/data) · [CC BY-NC 4.0]({LICENSE})"
    )
    if st.button(f"Read {asset} historical closes"):
        archive, err = archive_service(directory).get(asset.lower(), permitted=True)
        if archive:
            st.session_state[f"crisis-archive-{asset}"] = archive
        elif err:
            st.warning(err)
    archive = st.session_state.get(f"crisis-archive-{asset}")
    if archive is None:
        st.info("Load an eligible archive to measure the selected path.")
        return
    effective = cutoff or datetime.now(UTC)
    marks = crypto_marks(archive.rows, asset, effective)
    result = study(case, asset, marks, effective, permitted=True, recorded=recorded)
    st.caption(
        f"{asset}/USD exact daily closes · {archive.receipt.origin} · receipt {archive.receipt.acquired:%Y-%m-%d %H:%M} UTC"
    )
    if result.reason:
        st.info(f"{result.reason}. {result.window_missing} required closes unavailable.")
        return
    recovery = result.recovery
    assert recovery is not None
    st.metric("Event-window price return", f"{result.event_return:.2%}")
    st.metric("Maximum drawdown within window", f"{result.maximum_drawdown:.2%}")
    st.caption(
        f"Peak {recovery.peak.date()} · trough {recovery.trough.date()} · "
        f"{recovery.to_trough_days} days to trough · underwater {recovery.underwater_days} days"
    )
    if recovery.recovery:
        st.write(
            f"Recovered to event-window peak on {recovery.recovery.date()}, "
            f"{recovery.from_trough_days} days after the trough."
        )
    elif result.maximum_drawdown:
        st.write(
            f"Peak recovery not observed by {result.recovery_end.date()} in the eligible contiguous follow-up."
        )
    if recovery.gain_required is not None and result.maximum_drawdown:
        st.caption(
            f"Recovery gain required from trough {recovery.gain_required:.2%}. Rebound at assessment {recovery.gain_since_trough:.2%}."
        )
    if result.pre_event_mark:
        st.caption(
            f"Pre-window close {result.pre_event_mark.close.date()} · USD {result.pre_event_mark.value:,.2f}"
        )
    if result.pre_price_recovery:
        st.caption(
            f"First later close at or above pre-window reference {result.pre_price_recovery.date()}."
        )
    if result.benchmark is not None:
        st.caption(
            f"Prior-window benchmark {result.benchmark:.2%} · {result.benchmark_start.date()} to {result.benchmark_end.date()} · {len(result.path) - 1} daily return intervals. Event excess {result.event_return - result.benchmark:+.2%}."
        )
    else:
        st.caption(
            f"Prior-window comparison unavailable · {result.baseline_missing} missing closes."
        )
    if result.prior_volatility is not None and result.subsequent_volatility is not None:
        st.caption(
            f"14-return annualized volatility before and after window "
            f"{result.prior_volatility:.1%} to {result.subsequent_volatility:.1%}."
        )
    st.caption(
        "Returns are descriptive. The benchmark is the same asset's prior window. "
        "Other events can overlap this period or its recovery."
    )
    fig = go.Figure(
        go.Scatter(
            x=[p.close for p in result.path],
            y=[float(p.value) for p in result.path],
            mode="lines",
            name=f"{asset}/USD",
            line={"color": "#4edeb2"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[recovery.peak, recovery.trough],
            y=[
                float(next(p.value for p in result.path if p.close == day))
                for day in (recovery.peak, recovery.trough)
            ],
            mode="markers",
            name="Peak and trough",
            marker={"color": "#ffb280", "size": 9},
        )
    )
    fig.update_layout(
        height=300,
        margin={"l": 8, "r": 8, "t": 14, "b": 34},
        yaxis_title="USD reference close",
        legend={"orientation": "h"},
    )
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})

    with st.expander("Compare another historical window"):
        choices = tuple(k for k in CASES if k != case.key)
        other_key = st.selectbox("Comparison case", choices, format_func=lambda k: CASES[k].name)
        other_case = CASES[other_key]
        other = study(other_case, asset, marks, effective, permitted=True, recorded=recorded)
        if other.event_return is None:
            st.info(f"{other_case.name}: {other.reason}.")
        else:
            st.write(
                f"{other_case.name} · {other.start.date()} to {other.end.date()} · return {other.event_return:.2%} · drawdown {other.maximum_drawdown:.2%}"
            )
            st.caption(
                "Each case keeps its own window and sample length. The comparison is descriptive."
            )
    overlaps = [
        c.name
        for c in CASES.values()
        if c.key != case.key and c.start <= case.end and c.end >= case.start
    ]
    if overlaps:
        st.caption("Catalogue windows that overlap: " + "; ".join(overlaps))


def _graph(case, records):
    st.subheader("Contagion channels")
    eligible = {item.version for item in records}
    edges = [
        e for e in CHANNELS if e.case == case.key and (e.witness is None or e.witness in eligible)
    ]
    if not edges:
        st.info("No admitted relationship graph for this case.")
    else:
        st.dataframe(
            [
                {"From": e.source, "To": e.destination, "Channel": e.channel, "Evidence": e.status}
                for e in edges
            ],
            hide_index=True,
        )
    if edges:
        locations = {n: i for i, n in enumerate(sorted({edge.destination for edge in edges}))}
        fig = go.Figure()
        drawn = set()
        for edge in edges:
            y = locations[edge.destination]
            if edge.source not in drawn:
                drawn.add(edge.source)
                fig.add_annotation(
                    x=0,
                    y=(len(locations) - 1) / 2,
                    text=edge.source,
                    showarrow=False,
                    xanchor="right",
                )
            fig.add_annotation(
                x=1,
                y=y,
                ax=0,
                ay=(len(locations) - 1) / 2,
                axref="x",
                ayref="y",
                showarrow=True,
                arrowhead=2,
                text="",
            )
            fig.add_annotation(x=1, y=y, text=edge.destination, showarrow=False, xanchor="left")
        fig.update_xaxes(range=[-0.65, 1.65], visible=False)
        fig.update_yaxes(range=[-1, len(locations)], visible=False)
        fig.update_layout(height=200, margin={"l": 5, "r": 5, "t": 8, "b": 8})
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    st.caption(
        "Recorded relationships do not supply exposure amounts. Hypotheses indicate possible channels."
    )
    with st.expander("Hypothetical two-counterparty propagation"):
        loss = st.number_input(
            "Net unsecured claim (USD)", min_value=0, max_value=10_000_000, value=20000
        )
        capital = st.number_input(
            "Creditor capital (USD)", min_value=1, max_value=10_000_000, value=12000
        )
        recovery = st.slider("Debtor recovery (%)", 0, 100, 30)
        output = propagate(
            {"Debtor": Decimal(1), "Creditor": Decimal(capital)},
            {"Debtor": _pct(recovery), "Creditor": Decimal(0)},
            frozenset({"Debtor"}),
            (CreditEdge("Debtor", "Creditor", Decimal(loss)),),
        )
        st.write(
            f"Assumed impairment USD {output.impairment['Creditor']:,.2f} · default rounds {len(output.defaults)}"
        )
        st.caption(
            "Scenario only. Exposure is net of any assumed collateral and cannot be linked to historical loss totals."
        )


def _evidence(case, directory, cutoff, recorded):
    st.subheader("Crisis evidence and comparisons")
    book = (
        st.session_state.get("macro-data-book", Book())
        if st.session_state.get("macro-scope-granted")
        else Book()
    )
    chain = (
        st.session_state.get("onchain-collection", ResearchCollection())
        if st.session_state.get("onchain-scope-granted")
        else None
    )
    shared_precedence = st.session_state.get("onchain-shared-scope-started", False)
    if st.button("Read USDC contract price archive", disabled=shared_precedence):
        archive, error = archive_service(directory).get("usdc_eth", permitted=True)
        if archive:
            local = st.session_state.get("crisis-archive-USDC", ResearchCollection())
            st.session_state["crisis-archive-USDC"] = local.add(archive, permitted=True)
        elif error:
            st.warning(error)
    # Once Phase 06 has supplied the shared series, there is no empty-view fallback
    # to an older independent copy after a correction, withdrawal or revocation.
    local = st.session_state.get("crisis-archive-USDC", ResearchCollection())
    peg = chain if shared_precedence else local
    if shared_precedence:
        st.caption(
            "Manage the shared USDC archive and its permission in Blockchain and On-Chain Intelligence."
        )
    sources = dict(
        sentiment=st.session_state.get("behaviour-import")
        or st.session_state.get("automatic-public-sentiment"),
        derivatives=st.session_state.get("participant-collection"),
        derivative_permission=st.session_state.get("participant-authorized", False),
        peg_collection=peg,
        peg_permission=peg is not None,
    )
    basis = Basis.RECORDED if recorded else Basis.LATEST
    historical = {}
    if midnight(case.start) <= cutoff:
        report = comparisons(
            book,
            historical_cutoff=midnight(case.start),
            current_cutoff=cutoff,
            current_basis=basis,
            permitted=True,
            **sources,
        )
        after = report.current
        historical = {finding.rule.name: finding for finding in report.historical}
        comparable = dict(report.states)
    else:
        after = assess(book, cutoff, basis=basis, permitted=True, **sources)
        comparable = dict.fromkeys((result.rule.name for result in after), "Unavailable")
    st.caption(
        f"Current source cutoff {cutoff:%Y-%m-%d %H:%M} UTC. Historical comparison requires receipts "
        "already available at crisis-window start. A missing input leaves the comparison unavailable."
    )
    st.dataframe(
        [
            {
                "Indicator": v.rule.name,
                "State": v.state,
                "Historical comparison": comparable[v.rule.name],
                "Historical state": historical[v.rule.name].state if historical else "Unavailable",
                "Required input": v.rule.needed,
                "Actual": str(v.observation.value) if v.observation else "Unavailable",
                "Threshold": str(v.rule.threshold),
                "Unit": v.rule.unit,
                "Observation UTC": v.observation.measured if v.observation else None,
                "Information UTC": v.observation.known if v.observation else None,
                "Alternative explanation": v.comparison_limit,
            }
            for v in after
        ],
        hide_index=True,
    )
    with st.expander("Evidence witness revisions"):
        witnesses = [
            (label, finding)
            for label, findings in (("Historical", historical.values()), ("Current", after))
            for finding in findings
            if finding.observation
        ]
        if not witnesses:
            st.info("No source witnesses admitted at this cutoff.")
        for label, finding in witnesses:
            observation = finding.observation
            st.write(
                f"{label} · {finding.rule.name} · {observation.identity[:16]} "
                f"· received or published {observation.known.isoformat()}"
            )
            st.code("\n".join(observation.inputs), language=None)


def _stress(case, cutoff, recorded):
    st.subheader("Portfolio stress scenarios")
    frozen = st.session_state.get(FROZEN_KEY)
    options = (
        ("Hypothetical $100,000 fixture", "Frozen Phase 02 portfolio")
        if frozen
        else ("Hypothetical $100,000 fixture",)
    )
    choice = st.radio("Starting valuation", options)
    valuation = frozen if choice == "Frozen Phase 02 portfolio" else _demo()
    st.caption(
        f"Starting anchor {valuation.anchor.isoformat()} · base {valuation.currency}. Results are hypothetical economic marks."
    )
    if frozen is None:
        st.caption(
            "Use “Freeze valuation for crisis stress” in Portfolio to carry your own session valuation here."
        )
    if valuation.nav is None:
        st.warning("Starting NAV is incomplete. Missing marks or FX will stay unavailable.")
    kind = st.selectbox("Scenario", SCENARIOS, index=9)
    assets = tuple(
        sorted({p.holding.asset for p in valuation.positions if p.holding.asset not in FIAT})
    )
    custody = {}
    shocks = []
    try:
        if kind == "BTC price shock":
            fall = st.selectbox("BTC decline (%)", (10, 20, 30, 50))
            if "bitcoin" in assets:
                shocks.append(Shock("bitcoin", (-_pct(fall),)))
            else:
                st.info("No exactly mapped BTC exposure in this portfolio.")
        elif kind == "Exchange failure":
            account = st.selectbox(
                "Affected custody account", sorted({p.holding.account for p in valuation.positions})
            )
            portion = st.slider("Affected portion of account (%)", 0, 100, 100)
            recovery = st.slider("Assumed economic recovery (%)", 0, 100, 30)
            delay = st.number_input("Assumed recovery delay (days)", 0, 36500, 90)
            custody[account] = Custody(_pct(portion), _pct(recovery), delay, True)
        elif kind == "Stablecoin depeg":
            if not assets:
                st.info("No position is available for an explicit depeg mark.")
                return
            asset = st.selectbox("User-identified stablecoin holding", assets)
            if choice.startswith("Hypothetical"):
                st.info(
                    "The demonstration portfolio has no stablecoin. Use the separate depeg fixture below or freeze a Phase 02 position."
                )
                return
            currencies = (
                valuation.currency,
                *sorted(
                    {m.asset for m in valuation.fx_witnesses if m.currency == valuation.currency}
                    - {valuation.currency}
                ),
            )
            currency = st.selectbox("Stressed quote currency", currencies)
            mark = st.number_input(f"Stressed {currency} per token", 0.0, 10000.0, 0.85, step=0.01)
            shocks.append(Shock(asset, target_price=Decimal(str(mark)), target_currency=currency))
        elif kind == "Historical price replay":
            if recorded:
                st.info(
                    "Historical price shock replay uses the retrospective archive. It is withheld in the recorded-acquisition view."
                )
                return
            if choice.startswith("Hypothetical"):
                st.info(
                    "Freeze your current Phase 02 portfolio for historical shock replay. Load asset histories in the research workspace."
                )
                return
            histories = {
                asset: crypto_marks(archive.rows, asset, cutoff)
                for asset in ASSETS
                if (archive := st.session_state.get(f"crisis-archive-{asset}"))
            }
            _render_stress(replay(valuation, case, histories, cutoff, permitted=True))
            return
        else:
            if kind == "Interest-rate shock":
                bps = st.number_input("Rate shock (basis points)", -1500, 1500, 100)
                st.caption(
                    f"Rate shock of {bps:+} bp. Enter asset price assumptions explicitly. No automatic crypto sensitivity applies."
                )
            for asset in assets:
                default = (
                    {"bitcoin": -20, "ethereum": -30, "solana": -40}.get(asset, 0)
                    if (choice.startswith("Hypothetical") and kind == "Combined multi-factor")
                    else 0
                )
                first = st.number_input(
                    f"{asset} first price shock (%)", -100.0, 1000.0, float(default)
                )
                second = (
                    st.number_input(f"{asset} subsequent price shock (%)", -100.0, 1000.0, 0.0)
                    if kind == "Combined multi-factor"
                    else 0
                )
                cost = (
                    st.number_input(
                        f"{asset} execution cost on remaining accessible value (%)", 0.0, 100.0, 0.0
                    )
                    if kind in {"Combined multi-factor", "Liquidity contraction", "Global risk-off"}
                    else 0
                )
                shocks.append(Shock(asset, (_pct(first), _pct(second)), _pct(cost)))
            if kind == "Combined multi-factor" and st.checkbox("Add an affected custody account"):
                accounts = sorted({p.holding.account for p in valuation.positions})
                account = st.selectbox("Combined affected account", accounts)
                recovered = st.slider("Combined custody recovery (%)", 0, 100, 30)
                custody[account] = Custody(Decimal(1), _pct(recovered), 90, True)
        if st.button("Calculate scenario"):
            _render_stress(stress(valuation, tuple(shocks), custody))
    except ValueError as exc:
        st.warning(str(exc))


def _render_stress(result):
    st.write(result.mode)
    st.metric(
        "Stressed portfolio value",
        f"{result.currency} {result.final:,.2f}" if result.final is not None else "Unavailable",
    )
    st.metric(
        "Scenario loss",
        f"{result.currency} {result.loss:,.2f}" if result.loss is not None else "Unavailable",
    )
    if result.loss_fraction is not None:
        st.metric("Starting-value drawdown", f"{result.loss_fraction:.2%}")
    st.caption(
        f"Mapped starting value {result.covered_value:,.2f} {result.currency} · "
        f"unmapped starting value {result.unmapped_value:,.2f} · unavailable marks {result.missing_marks}"
    )
    st.dataframe(
        [
            {
                "Asset": r.asset,
                "Account": r.account,
                "Starting": r.initial,
                "Stressed": r.final,
                "Market loss": r.market_loss,
                "Exit cost": r.execution_loss,
                "Custody loss": r.custody_loss,
                "Restricted recovery": r.delayed_recovery,
                "Accessible modeled value": r.accessible_value,
                "Assumed delay days": r.delay_days,
                "Eligibility": r.reason or "Mapped",
            }
            for r in result.rows
        ],
        hide_index=True,
    )
    st.caption(
        "Market shocks compound in order. Custody applies to the post-market affected share. Pending recovery is an economic claim and is excluded from executable value."
    )


def _references():
    st.subheader("Reference calculators")
    with st.expander("Stablecoin depeg and exchange recovery examples"):
        tokens = st.number_input("Hypothetical stablecoin units", 1, 10_000_000, 20000)
        initial = st.number_input("Initial USD per token", 0.01, 1000.0, 1.0)
        stressed = st.number_input("Stressed USD per token", 0.0, 1000.0, 0.85)
        initial_d, stressed_d = Decimal(str(initial)), Decimal(str(stressed))
        st.write(
            f"Stressed USD {tokens * stressed_d:,.2f} · loss USD {tokens * (initial_d - stressed_d):,.2f}"
        )
        balance = st.number_input("Hypothetical custody balance (USD)", 1, 10_000_000, 20000)
        recovery = _pct(st.slider("Custody recovery example (%)", 0, 100, 30))
        st.write(
            f"Recoverable USD {balance * recovery:,.2f} · economic loss USD {balance * (1 - recovery):,.2f}"
        )
    with st.expander("Interest-rate and correlation stress"):
        value = st.number_input("Hypothetical bond value (USD)", 1, 10_000_000, 100000)
        duration = st.number_input("Modified bond duration", 0.0, 50.0, 5.0)
        bps = st.number_input("Bond yield increase (bp)", -2000, 2000, 100)
        loss = duration_loss(Decimal(value), Decimal(str(duration)), Decimal(bps))
        st.write(f"Approximate bond price loss before convexity USD {loss:,.2f}.")
        correlation = st.slider("Two-asset stressed correlation", -1.0, 1.0, 1.0)
        sigma = stressed_volatility((0.5, 0.5), (0.2, 0.2), ((1, correlation), (correlation, 1)))
        st.write(
            f"Equal-weight two-asset scenario with 20% volatility per asset: portfolio volatility {sigma:.3%}."
        )
        st.caption("The bond calculation does not price crypto. Volatility is not a realized loss.")
    with st.expander("Supported linear-contract reference"):
        if st.checkbox("Use a hypothetical verified linear contract specification"):
            quantity = st.number_input("Signed contract count", -100000, 100000, 2)
            price = st.number_input("Reference price in settlement currency", 1, 10_000_000, 50000)
            multiplier = st.number_input("Base units per contract", 0.01, 1000.0, 0.1)
            change = _pct(st.number_input("Underlying mark move (%)", -100, 1000, -20))
            collateral = st.number_input("Starting collateral", 0, 10_000_000, 3000)
            funding = st.number_input("Funding cost", 0, 10_000_000, 50)
            haircut = _pct(st.slider("Collateral haircut (%)", 0, 100, 0))
            try:
                signed, equity = linear_equity(
                    Decimal(collateral),
                    Decimal(quantity),
                    Decimal(price),
                    Decimal(str(multiplier)),
                    change,
                    Decimal(funding),
                    haircut,
                    verified_linear=True,
                )
                st.write(f"Signed notional {signed:,.2f} · post-shock equity {equity:,.2f}")
            except ValueError as exc:
                st.warning(str(exc))
        st.caption(
            "Only explicit linear exposure is covered. Inverse contracts, netting and liquidation thresholds require venue specifications."
        )


def _scope_granted():
    if st.get_option("server.address") not in {"localhost", "127.0.0.1", "::1"}:
        st.info("Crisis research requires a local session.")
        return False
    previously_granted = st.session_state.get("crisis-scope-granted", False)
    granted = st.checkbox(
        "Enable attributed local crisis research",
        key="crisis-permitted",
        value=previously_granted,
    )
    st.session_state["crisis-scope-granted"] = granted
    if previously_granted and not granted:
        for name in tuple(st.session_state):
            if name.startswith("crisis-archive-") or name == FROZEN_KEY:
                del st.session_state[name]
    return granted


def show_crisis(directory):
    st.title("Financial Crisis Laboratory", anchor=False)
    if not _scope_granted():
        return
    section = st.selectbox(
        "Crisis workspace",
        (
            "Historical catalogue",
            "Drawdown and recovery",
            "Contagion relationships",
            "Evidence comparisons",
            "Portfolio stress",
            "Reference calculators",
        ),
    )
    now = datetime.now(UTC)
    key = st.selectbox("Crisis case", tuple(CASES), index=10, format_func=lambda k: CASES[k].name)
    case = CASES[key]
    cutoff_day = st.date_input("Research cutoff date (UTC)", value=now.date(), max_value=now.date())
    cutoff = None if cutoff_day == now.date() else midnight(cutoff_day + DAY)
    recorded = (
        st.radio("Information scope", ("Retrospective", "Recorded acquisition"), horizontal=True)
        == "Recorded acquisition"
    )
    records = chronology(MILESTONES, cutoff or now, recorded=recorded, permitted=True)
    try:
        if section == "Historical catalogue":
            _catalogue(case, records, cutoff or now, recorded)
        elif section == "Drawdown and recovery":
            _historic(case, directory, cutoff, recorded)
        elif section == "Contagion relationships":
            _graph(case, records)
        elif section == "Evidence comparisons":
            _evidence(case, directory, cutoff or now, recorded)
        elif section == "Portfolio stress":
            _stress(case, cutoff or now, recorded)
        else:
            _references()
    except ValueError as exc:
        st.warning(f"Research withheld · {exc}")
