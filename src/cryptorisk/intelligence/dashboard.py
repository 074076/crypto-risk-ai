"""Local-only Streamlit interface for Phase 09 market research."""

import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from os import environ

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.crisis import FROZEN_KEY
from cryptorisk.intelligence.assistant import (
    MAX_QUESTION,
    MAX_TURNS,
    Conversation,
)
from cryptorisk.intelligence.blockers import missing_requirements
from cryptorisk.intelligence.briefing import Report, build_report, comparison_followup, interpret
from cryptorisk.intelligence.dependencies import evidence_packet
from cryptorisk.intelligence.event_review import admitted_events
from cryptorisk.intelligence.indices import DEFINITIONS, METHODS, UNAVAILABLE, VERSION, WINDOWS
from cryptorisk.intelligence.integrations import DERIVATIVE_PERMISSION, MACRO_PERMISSION
from cryptorisk.intelligence.local_order import ollama_order, reorder
from cryptorisk.intelligence.regimes import analogues, transition
from cryptorisk.intelligence.research import CODES, SENTIMENT_SCOPE, Research, market_report
from cryptorisk.intelligence.universe import Basis, Cutoff, sectors
from cryptorisk.intelligence.venue import SPOT_SCOPE
from cryptorisk.onchain.contracts import DAY, PERMISSION, midnight
from cryptorisk.onchain.dashboard import archive_service
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.onchain.sources import ATTRIBUTION
from cryptorisk.operations.dashboard import operation_store
from cryptorisk.operations.publications import BLS_SCOPE, FED_SCOPE
from cryptorisk.operations.report import (
    CONTINUOUS_RELEASE_SCOPE,
    eligible_releases,
    monitored_publications,
)
from cryptorisk.predictive import public_scope
from cryptorisk.predictive.terra_events import TerraPublication

SECTIONS = (
    "Global Market Overview",
    "Market Regime Analysis",
    "Research Indices",
    "CryptoRisk AI Assistant",
)
SUGGESTIONS = (
    "Why might Bitcoin be falling?",
    "Are macroeconomic conditions supportive of cryptocurrency prices?",
    "Show historical conditions similar to Bitcoin today.",
    "Which eligible SOL software release was published recently?",
    "Is the market bullish or bearish?",
    "What does the Market Risk Index mean?",
    "Compare BTC, ETH and SOL over the past 90 days.",
    "What happened during the Terra crisis?",
    "What happens if BTC declines by 30% in my portfolio?",
    "What is the outlook for SOL?",
)


def archive_scope(directory):
    was_allowed = st.session_state.get("intelligence-permitted-v1", False)
    granted = st.checkbox(
        "Enable attributed local noncommercial archive research",
        value=was_allowed,
        key="intelligence-scope-widget",
    )
    st.session_state["intelligence-permitted-v1"] = granted
    if not granted:
        if was_allowed:
            st.session_state.pop("intelligence-turns", None)
        st.session_state.pop("intelligence-archives", None)
        return public_scope.chain(st.session_state, ResearchCollection())
    st.markdown(
        f"[Coin Metrics Community]({ATTRIBUTION}) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)"
    )
    shared_used = st.session_state.get("onchain-shared-scope-started", False)
    if shared_used:
        withdrawn = not st.session_state.get("onchain-scope-granted", False)
        if withdrawn:
            st.session_state.pop("intelligence-turns", None)
            st.info(
                "Shared Coin Metrics access was revoked. Re-enable the source in Blockchain Intelligence."
            )
        st.session_state.pop("intelligence-archives", None)
        return public_scope.chain(st.session_state)
    collection = st.session_state.get("intelligence-archives", ResearchCollection())
    choose = st.selectbox("Approved archive", tuple(CODES))
    if st.button("Read selected archive"):
        archive, error = archive_service(directory).get(CODES[choose], permitted=True)
        if archive:
            try:
                collection = collection.add(archive, permitted=True)
                st.session_state["intelligence-archives"] = collection
            except ValueError as exc:
                st.warning(str(exc))
        elif error:
            st.info(error)
    st.caption(
        "Loaded archives "
        + (", ".join(sorted({a.spec.code for a in collection.archives})) or "none")
    )
    return public_scope.chain(st.session_state, collection)


def display_number(value, template):
    return "Unavailable" if value is None else format(value, template)


def show_market(research, anchor, service):
    if service and st.button("Refresh approved CoinLore reference quotes"):
        result = service.current_quotes()
        if result.batch and not result.batch.stale(datetime.now(UTC)):
            st.markdown("Source [CoinLore](https://www.coinlore.com/cryptocurrency-data-api)")
            st.caption(
                f"Approved named quote subset · USD · {result.batch.sourced_at.isoformat()} UTC · {result.batch.digest[:16]}"
            )
            st.dataframe(
                [
                    {
                        "Asset": row.symbol,
                        "Price USD": str(row.price),
                        "Market cap USD": display_number(row.market_cap_usd, ",.0f"),
                        "24h reported turnover USD": display_number(row.volume_usd_24h, ",.0f"),
                    }
                    for row in result.batch.rows
                ],
                hide_index=True,
            )
        else:
            st.info("Fresh CoinLore quotes unavailable at the requested refresh.")
    if anchor is None:
        st.info("Read an approved archive to calculate a covered-universe snapshot.")
        return
    report, rows = market_report(research, anchor)
    st.subheader("Covered reference universe")
    st.caption(
        f"{anchor.date()} UTC close · {report.caps}/{report.expected} aligned price and supply pairs. Contract-level stablecoin supply and native reported current supply. Global coverage is unverified."
    )
    st.metric("Covered capitalization proxy · USD", display_number(report.total, ",.0f"))
    for label, value in (
        ("BTC share of covered capitalization", report.btc),
        ("ETH share of covered capitalization", report.eth),
        ("Stablecoin share", report.stable_share),
        ("Top asset share", report.top_share),
        ("Advancing share", report.advancing_share),
        ("Net breadth", report.net),
    ):
        st.metric(label, display_number(value, ".2%"))
    st.write(
        f"{report.advances} advancing · {report.declines} declining · {report.unchanged} unchanged"
    )
    st.dataframe(
        [
            {"Measure": name, "Value": display_number(value, form)}
            for name, value, form in (
                ("Cap excluding BTC and ETH · USD", report.ex_btc_eth, ",.0f"),
                ("Non-stablecoin alternative cap · USD", report.alt, ",.0f"),
                ("Stablecoin cap · USD", report.stable, ",.0f"),
                ("Turnover · USD", report.turnover, ",.0f"),
                ("Advance / decline ratio", report.ratio, ".3f"),
                ("HHI", report.hhi, ".4f"),
                ("Effective asset count", report.effective, ".3f"),
                ("Equal-weight return", report.equal_weight, "+.3%"),
                ("Beginning-cap-weighted return", report.weighted, "+.3%"),
                ("Return dispersion", report.dispersion, ".3%"),
                ("Above prior 20-close average", report.above_share, ".2%"),
                ("New highs", report.highs, "d"),
                ("New lows", report.lows, "d"),
                ("Mean asset annualized volatility", report.volatility, ".2%"),
            )
        ],
        hide_index=True,
    )
    st.dataframe(
        [
            {
                "Asset": row.listing.asset,
                "Sector": row.listing.sector,
                "Cap USD": display_number(row.cap, ",.0f"),
                "Return": display_number(row.change, "+.2%"),
            }
            for row in rows
        ],
        hide_index=True,
    )
    st.dataframe(
        [
            {
                "Sector": name,
                "Named assets": item.expected,
                "Covered cap USD": display_number(item.total, ",.0f"),
                "Equal-weight return": display_number(item.equal_weight, "+.2%"),
            }
            for name, item in sectors(rows).items()
        ],
        hide_index=True,
    )


def show_regimes(research, asset, end):
    if end is None:
        st.info("An eligible asset close path is required for regime and analogue research.")
        return
    snapshot = research.snapshot(asset, end)
    st.dataframe(
        [
            {
                "Regime": row.name,
                "State": "Partial match" if row.state == "Mixed" else row.state,
                "Supports": ", ".join(dict.fromkeys(x.feature for x in row.supporting)),
                "Contradicts": ", ".join(dict.fromkeys(x.feature for x in row.contradictory)),
                "Missing": ", ".join(dict.fromkeys(x.feature for x in row.missing)),
            }
            for row in snapshot.regimes
        ],
        hide_index=True,
    )
    st.caption(
        "Partial matches are not market transitions. Multiple supported dimensions can coexist."
    )
    if st.button("Compare directional regime with previous close"):
        previous = research.snapshot(asset, end - DAY)
        st.write(transition(previous.regimes, snapshot.regimes))
    horizon = st.selectbox("Analogue outcome horizon", (7, 14, 30), index=1)
    if st.button("Compare historical analogues"):
        result = analogues(research, asset, end, horizon=horizon)
        st.caption(
            f"{result.examined} dates · {result.missing} ineligible · {result.excluded_overlap} overlapping candidates skipped"
        )
        if result.episodes:
            dist = result.selected_outcomes
            st.write(
                f"Selected {dist.count}/{result.examined - result.missing} eligible episodes. "
                f"Mean {dist.mean:+.2%}, median {dist.median:+.2%}, sample SD "
                f"{display_number(dist.sample_sd, '.2%')}, range {dist.minimum:+.2%} to "
                f"{dist.maximum:+.2%}, positive historical outcomes {dist.positive_share:.0%}."
            )
            st.caption(
                "Selected negative outcomes · "
                + ", ".join(f"{x:.2%}" for x in dist.negative_outcomes)
            )
            st.dataframe(
                [
                    {
                        "Past close": item.reference.date(),
                        "Outcome end": item.exit.date(),
                        "Calibration input revisions": len(
                            {
                                w.revision
                                for n in item.feature_witnesses
                                for f in (n.feature, *n.calibration)
                                for w in f.witnesses
                            }
                        ),
                        "Mean absolute percentile distance": float(item.distance),
                        "Forward return": f"{item.performance:+.2%}",
                        "Maximum drawdown": f"{item.drawdown:.2%}",
                        "Annualized volatility": f"{item.volatility:.2%}",
                        "Differences": ", ".join(
                            f"{name} {value:+.1f}" for name, value in item.differences
                        ),
                    }
                    for item in result.episodes
                ],
                hide_index=True,
            )
            st.caption(
                f"Unconditional mean {display_number(result.benchmark, '+.2%')} ({result.nonoverlapping_benchmark} episodes) · Momentum-sign matched mean {display_number(result.matched_benchmark, '+.2%')} ({result.matched_count} episodes). Retrospective observations with dependence and selection limits."
            )
        else:
            st.info(result.reason)


def show_indices(research, asset, end):
    selected = st.selectbox(
        "Research index", DEFINITIONS, format_func=lambda d: f"{d.code} · {d.name}"
    )
    window = st.selectbox("Calibration window (days)", WINDOWS, index=1)
    transform = st.radio("Normalization", ("percentile", "robust"), horizontal=True)
    weights = {p.name: Decimal(p.weight) for p in selected.parts}
    if not selected.divergence:
        with st.expander("Experimental component weights"):
            method = st.selectbox(
                "Weighting",
                ("Registry weights", "Equal components", "Equal evidence families", "Custom"),
            )
            if method == "Equal components":
                weights = {part.name: Decimal(1) for part in selected.parts}
            elif method == "Equal evidence families":
                counts = Counter(METHODS[part.name].family for part in selected.parts)
                weights = {
                    part.name: Decimal(1) / counts[METHODS[part.name].family]
                    for part in selected.parts
                }
            elif method == "Custom":
                weights = {
                    part.name: Decimal(
                        st.slider(
                            part.name,
                            int(part.required),
                            100,
                            part.weight,
                            key=f"intelligence-{selected.code}-{part.name}",
                        )
                    )
                    for part in selected.parts
                }
    snapshot = (
        research.snapshot(asset, end, window, weights={selected.code: weights}, transform=transform)
        if end
        else None
    )
    report = (
        next((v for v in snapshot.scores if v.definition == selected), None) if snapshot else None
    )
    st.metric(selected.name, display_number(report.value if report else None, ".2f"))
    st.caption(
        f"{VERSION} · Descriptive points out of 100 · Use the selected archive date to interpret freshness."
    )
    if not report:
        st.info("Read a close history to evaluate this index.")
        return
    st.write(
        f"{report.scope.capitalize()} · Original eligible weight {report.coverage:.1%} · minimum {selected.floor:.0%}"
    )
    if report.sensitivity:
        st.write(
            f"Weight perturbation range {report.sensitivity[0]:.2f}–{report.sensitivity[1]:.2f} points"
        )
    if report.signed is not None:
        st.write(f"Signed price-minus-sentiment gap {report.signed:+.2f} points")
    if report.dependence:
        st.caption("Shared evidence: " + ", ".join(report.dependence))
    st.dataframe(
        [
            {
                "Component": row.name,
                "Original weight": f"{row.original_weight:.2%}",
                "Directed points": display_number(row.directed, ".2f"),
                "Contribution": display_number(row.contribution, ".2f"),
                "Calibration observations": len(row.evidence.calibration) if row.evidence else None,
                "Expected observations": row.evidence.expected if row.evidence else None,
                "Reference variation": row.evidence.variation if row.evidence else None,
                "Measurement UTC": row.evidence.feature.end if row.evidence else None,
                "Latest input receipt UTC": max(w.acquired for w in row.evidence.feature.witnesses)
                if row.evidence
                else None,
                "Required data": UNAVAILABLE.get(
                    row.name, f"Fresh {METHODS[row.name].unit} series and required history"
                )
                if row.evidence is None
                else "",
            }
            for row in report.inputs
        ],
        hide_index=True,
    )
    with st.expander("Research snapshot"):
        st.code(snapshot.identity)
        st.write(
            f"{len(snapshot.revisions)} distinct input revisions · Predictive eligibility unavailable"
        )
        for item in report.inputs:
            if item.evidence:
                w = item.evidence.feature.witnesses[-1]
                st.write(f"{item.name} · {w.dataset} · {w.permission} · {w.revision[:16]}")
    with st.expander("Evidence across indices and regimes"):
        packet = evidence_packet(snapshot)
        st.caption(
            f"{packet.version} · {packet.instrument} · {packet.cutoff.basis.value} · "
            "Shared inputs link to one source observation. This packet does not measure causation."
        )
        st.dataframe(
            [
                {
                    "Index": code,
                    "Score": display_number(value, ".2f"),
                    "Eligible weight": f"{coverage:.1%}",
                    "Missing": ", ".join(missing),
                }
                for code, value, coverage, missing in packet.scores
            ],
            hide_index=True,
        )
        st.dataframe(
            [
                {
                    "Regime": name,
                    "Supports": ", ".join(support),
                    "Contradicts": ", ".join(conflict),
                    "Missing": ", ".join(missing),
                }
                for name, support, conflict, missing in packet.regimes
            ],
            hide_index=True,
        )
        st.dataframe(
            [
                {
                    "Missing variable": name,
                    "Measurement": req.measurement,
                    "Unit": method.unit,
                    "Cadence": method.cadence,
                    "Minimum observations": method.minimum,
                    "Freshness in days": method.days,
                    "Routes": ", ".join(req.candidates),
                    "Eligibility": req.gate,
                }
                for name, req, method in missing_requirements(packet)
            ],
            hide_index=True,
        )
    if st.button("Compare alternative calibrations and weights"):
        st.dataframe(
            [
                {
                    "Variant": label,
                    "Score": display_number(candidate.value, ".2f"),
                    "Eligible weight": f"{candidate.coverage:.1%}",
                    "Missing": ", ".join(candidate.missing),
                }
                for label, candidate in research.sensitivity(
                    asset, end, selected.code, window, weights=weights, transform=transform
                )
            ],
            hide_index=True,
        )
        st.caption(
            "These variants measure sensitivity to research choices. They are not confidence intervals."
        )
    if st.button("Plot prior archive scores"):
        dates = tuple(end - offset * DAY for offset in range(77, -1, -7))
        values = []
        for date in dates:
            scored, _ = research.score(
                asset, date, window, weights={selected.code: weights}, transform=transform
            )
            value = next(row.value for row in scored if row.definition.code == selected.code)
            values.append(float(value) if value is not None else None)
        if any(v is not None for v in values):
            fig = go.Figure(go.Scatter(x=dates, y=values, mode="lines+markers", connectgaps=False))
            fig.update_layout(yaxis={"title": "Research points", "range": [0, 100]}, height=340)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No eligible score in the chart window.")


@dataclass(frozen=True)
class Turn:
    question: str
    context: Conversation
    boundary: datetime | None
    cutoff: Cutoff
    signature: tuple
    answer: Report
    used_crisis: bool
    valuation_signature: str | None


def source_signature(research):
    return (
        research.permissions,
        tuple((day.source, day.fingerprint, day.received) for day in research.depth),
        tuple((a.spec.code, a.receipt) for a in research.archives.archives)
        if PERMISSION in research.permissions
        else (),
        research.sentiment.digest
        if research.sentiment and SENTIMENT_SCOPE in research.permissions
        else None,
        tuple(s.receipt for s in research.macro.snapshots)
        if research.macro and MACRO_PERMISSION in research.permissions
        else (),
        (tuple(s.receipt for s in research.derivatives.samples), research.derivatives.partitions)
        if research.derivatives and DERIVATIVE_PERMISSION in research.permissions
        else (),
    )


def capture_question():
    st.session_state["intelligence-pending-question"] = st.session_state.get(
        "intelligence-chat-input"
    )


def _render_report(report, *, detailed, key):
    sources = {w: ref for ref, w in enumerate(report.evidence, 1)}
    for index, (title, claims) in enumerate(report.sections):
        target = st if detailed or index == 0 else st.expander(title)
        with target.container():
            if detailed or index == 0:
                st.subheader(title, anchor=False)
            for claim in claims:
                st.text(claim.text)
                if claim.inputs:
                    refs = tuple(sources[w] for w in claim.inputs)
                    sample = ", ".join(str(x) for x in refs[:8])
                    st.caption(
                        f"Evidence {sample}"
                        + (f" and {len(refs) - 8} more" if len(refs) > 8 else "")
                    )
            if index == 8 and sources:
                st.dataframe(
                    [
                        {
                            "ID": ref,
                            "Dataset": w.dataset,
                            "Source": w.source,
                            "Observed UTC": w.measured,
                            "Publication UTC": w.public,
                            "Received UTC": w.acquired,
                            "Permission": w.permission,
                            "Method": w.methodology,
                            "Revision": w.revision,
                        }
                        for w, ref in tuple(sources.items())[:100]
                    ],
                    hide_index=True,
                )
                if len(sources) > 100:
                    st.caption("The local export contains the full evidence list.")
    if any(
        w.permission in {CONTINUOUS_RELEASE_SCOPE, FED_SCOPE, BLS_SCOPE} for w in report.evidence
    ):
        st.caption(
            "This monitored source is available for local viewing. Report export is withheld."
        )
        return
    st.download_button(
        "Export this report locally",
        report.export(),
        "cryptorisk-report.txt",
        "text/plain",
        key=key,
    )


def _change_private_scope():
    key = "assistant-private-authorization-generation"
    st.session_state[key] = st.session_state.get(key, 0) + 1


def show_assistant(research, asset, end, *, directory=None):
    st.caption(
        "Local financial research with evidence, competing explanations and historical context."
    )
    detailed = st.radio("Response detail", ("Concise", "Detailed"), horizontal=True) == "Detailed"
    private = st.toggle(
        "Use my frozen portfolio for this answer",
        value=False,
        key="assistant-private-consent",
        on_change=_change_private_scope,
    )
    valuation = st.session_state.get(FROZEN_KEY) if private else None
    generation = st.session_state.get("assistant-private-authorization-generation", 0)
    private_signature = (
        sha256(repr((valuation, generation)).encode()).hexdigest()
        if valuation is not None
        else None
    )
    crisis = st.session_state.get("crisis-scope-granted", False)
    venue = public_scope.spot(st.session_state)
    sol_venue = public_scope.venue(st.session_state)
    bills = public_scope.bills(st.session_state)
    releases = public_scope.releases(st.session_state, research.cutoff)
    interventions = public_scope.releases(st.session_state, research.cutoff, kind=TerraPublication)
    monitor = (
        operation_store(directory)
        if directory is not None and environ.get("CRYPTORISK_LOCAL_OPERATIONS") == "1"
        else None
    )
    monitored = eligible_releases(monitor, research.cutoff) if monitor else ()
    notices = tuple(monitored_publications(monitor, research.cutoff)) if monitor else ()
    if monitored:
        st.caption(
            "Eligible original Solana/Anza publication metadata is available to this workspace."
        )
    signature = (
        st.session_state.get("research-source-authorization-generation", 0),
        source_signature(research),
        research.cutoff.basis,
        research.cutoff.decision,
        tuple((p.asset, p.fingerprint, p.bars[0].retrieved) for p in venue),
        tuple(item.receipt for item in bills),
        tuple(price.witness.revision for price in sol_venue),
        tuple(
            (item.revision, item.received)
            for item in (*releases, *interventions, *monitored, *(row for row, _ in notices))
        ),
        crisis,
    )
    local_model = environ.get("CRYPTORISK_LOCAL_ORDER_MODEL")
    optional_order = bool(local_model) and st.toggle(
        "Allow local explanation ordering", value=False
    )
    if st.button("Reset conversation"):
        st.session_state.pop("intelligence-turns", None)
        st.session_state.pop("intelligence-pending-question", None)
    suggestion = st.selectbox("Example questions", ("Choose a question", *SUGGESTIONS))
    queued = (
        suggestion if st.button("Ask selected question") and suggestion in SUGGESTIONS else None
    )
    st.chat_input(
        "Ask CryptoRisk AI",
        max_chars=MAX_QUESTION,
        key="intelligence-chat-input",
        on_submit=capture_question,
    )
    q = st.session_state.pop("intelligence-pending-question", None) or queued
    turns = tuple(
        turn
        for turn in st.session_state.get("intelligence-turns", ())
        if isinstance(turn.answer, Report)
    )
    if q:
        prior = turns[-1] if turns else None
        if prior and (
            prior.signature != signature
            or (
                prior.valuation_signature is not None
                and prior.valuation_signature != private_signature
            )
        ):
            prior = None
        context = prior.context if prior else Conversation()
        context = replace(context, private_authorized=private)
        expanded = comparison_followup(q, prior.answer.question) if prior else q
        if (
            prior
            and prior.answer.question.route != "comparison"
            and re.fullmatch(
                r"(?i)(what contradicts that|what changed|what should i monitor|why)\??", q.strip()
            )
        ):
            expanded = f"{prior.question[: MAX_QUESTION - len(q) - 2]} {q}"
            asset = context.asset or asset
        purpose, updated = context.interpret(expanded, asset)
        intent = interpret(expanded, asset, context)
        updated = replace(updated, asset=intent.asset, private_authorized=private)
        followup = (
            prior
            and purpose == "decision"
            and context.topic == "decision"
            and updated.asset == context.asset
            and (updated.horizon, updated.risk, updated.capital)
            != (context.horizon, context.risk, context.capital)
        )
        boundary, cutoff = (prior.boundary, prior.cutoff) if followup else (end, research.cutoff)
        scoped = replace(research, cutoff=cutoff)
        try:
            events, event_permissions = admitted_events(
                scoped,
                bills,
                releases,
                crisis=crisis,
                interventions=interventions,
                monitored=eligible_releases(monitor, cutoff) if monitor else (),
                public_notices=tuple(monitored_publications(monitor, cutoff)) if monitor else (),
            )
            report = build_report(
                scoped,
                expanded,
                asset,
                boundary,
                context=updated,
                valuation=valuation,
                crisis=crisis,
                venue=venue,
                events=events,
                event_permissions=event_permissions,
                sol_venue=sol_venue,
            )
            if optional_order:
                report = reorder(report, lambda choices: ollama_order(local_model, choices))
        except (ArithmeticError, ValueError):
            st.info("The selected window cannot reconstruct eligible evidence for this question.")
            report = None
        if report is not None:
            if report.scenario:
                updated = replace(updated, scenario=report.scenario)
            turns = (
                *turns[-(MAX_TURNS - 1) :],
                Turn(
                    q,
                    updated,
                    boundary,
                    cutoff,
                    signature,
                    report,
                    crisis,
                    private_signature if report.private_anchor else None,
                ),
            )
            st.session_state["intelligence-turns"] = turns
    for index, turn in enumerate(turns):
        with st.chat_message("user"):
            st.text(
                turn.question
                if not turn.answer.private_anchor or turn.valuation_signature == private_signature
                else "Previous private portfolio question"
            )
        with st.chat_message("assistant"):
            if turn.signature != signature:
                st.info(
                    "Source scope, revisions or the research boundary changed. Ask again to recalculate."
                )
                continue
            if turn.answer.private_anchor is not None and (
                valuation is None
                or not turn.context.private_authorized
                or valuation.anchor != turn.answer.private_anchor
                or turn.valuation_signature != private_signature
            ):
                st.info(
                    "Private answer withheld without its original frozen valuation and active consent."
                )
                continue
            _render_report(turn.answer, detailed=detailed, key=f"briefing-{index}")


def show_intelligence(directory, service=None, *, initial="Global Market Overview", title=None):
    if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
        st.info("This workspace requires a local loopback-only application session.")
        return
    st.title(title or initial, anchor=False)
    collection = archive_scope(directory)
    now = datetime.now(UTC)
    sentiment = public_scope.sentiment(st.session_state)
    permissions = set()
    if collection.archives:
        permissions.add(PERMISSION)
    if sentiment is not None and st.checkbox("Include admitted Bitcoin-oriented sentiment"):
        permissions.add(SENTIMENT_SCOPE)
        st.caption(
            "Bitcoin-oriented Fear & Greed data from [Alternative.me](https://alternative.me/crypto/fear-and-greed-index/#api)."
        )
    asset = st.selectbox("Research asset", tuple(CODES))
    basis = st.selectbox("Information view", tuple(Basis), format_func=lambda value: value.value)
    use_archive_end = st.checkbox(
        "Use latest admitted archive close for retrospective study", value=True
    )
    if use_archive_end:
        decision = midnight(now.date())
    else:
        day = st.date_input("Decision date · UTC close", now.date(), max_value=now.date())
        decision = midnight(day)
    if basis == Basis.RECORDED and sentiment is not None:
        sentiment = public_scope.sentiment(st.session_state, decision)
    # Under a present-day decision, latest observed may stop months before the decision.
    # Only retrospective research steps back to the last admitted close.
    macro = public_scope.macro(st.session_state)
    derivatives = public_scope.derivatives(st.session_state)
    if macro.snapshots:
        permissions.add(MACRO_PERMISSION)
    depth = public_scope.depth(st.session_state)
    if derivatives.available or depth:
        permissions.add(DERIVATIVE_PERMISSION)
    spot = public_scope.spot(st.session_state)
    if spot:
        permissions.add(SPOT_SCOPE)
    research = Research(
        collection,
        frozenset(permissions),
        Cutoff(decision, now, basis),
        sentiment,
        macro,
        derivatives,
        spot,
        depth,
    )
    end = research.end(asset) if use_archive_end and basis == Basis.LATEST else decision
    if end is not None:
        st.caption(
            f"Research boundary {end.date()} UTC · Information cutoff {decision.date()} UTC · {basis.value}"
        )
        if use_archive_end and end < decision - DAY:
            st.caption(
                f"Archived observations end {(decision - end).days} days before the decision cutoff."
            )
    if initial == SECTIONS[0]:
        show_market(research, end, service)
    elif initial == SECTIONS[1]:
        show_regimes(research, asset, end)
    elif initial == SECTIONS[2]:
        show_indices(research, asset, end)
    else:
        show_assistant(research, asset, end, directory=directory)
