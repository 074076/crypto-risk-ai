"""Local, attributed Investor Psychology workspace."""

from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.behaviour.descriptive import changes, episodes, percentile
from cryptorisk.behaviour.evidence import (
    REGISTRY,
    associations,
    classify,
    cycle_candidates,
    divergences,
    feature_history,
    stabilization_candidates,
)
from cryptorisk.behaviour.sentiment import CLASSES, DAY, History, Reading
from cryptorisk.behaviour.study import DEFAULT_COHORTS, HORIZONS, MIN_EVENTS, Prices, assess, report
from cryptorisk.live import HISTORY_IDS
from cryptorisk.technical.dashboard import synthetic
from cryptorisk.technical.inputs import from_coinlore


def demonstration() -> tuple[History, Prices]:
    btc, eth = (
        replace(series, scope=replace(series.scope, currency="USD"))
        for series in (synthetic("BTC"), synthetic("ETH"))
    )
    eth = replace(
        eth,
        bars=tuple(
            replace(
                bar,
                candle=bar.candle.model_copy(
                    update={
                        key: getattr(bar.candle, key) * (Decimal("0.8") + Decimal(i % 23) / 100)
                        for key in ("open", "high", "low", "close")
                    }
                ),
            )
            for i, bar in enumerate(eth.bars)
        ),
    )
    rows = tuple(
        Reading(
            bar.end.date(),
            12 + (i * 3) % 78,
            CLASSES[(i // 26) % 5],
            bar.end,
            btc.cutoff,
            sha256(str(i).encode()).hexdigest(),
            origin="synthetic",
        )
        for i, bar in enumerate(btc.bars)
    )
    return History(
        rows,
        btc.cutoff,
        "educational-fixture",
        (),
        (),
        provider="Educational fixture",
        attribution="",
    ), Prices(btc, eth)


@st.cache_data(max_entries=8, ttl=900, show_spinner=False)
def _features(history, prices, cutoff):
    return feature_history(history, prices, cutoff)


@st.cache_data(max_entries=24, ttl=900, show_spinner=False)
def _assess(history, prices, horizon, cutoff, delay, recorded):
    return assess(history, prices, horizon, cutoff, delay_days=delay, recorded=recorded)


def _prices(service):
    snapshots = []
    for key in HISTORY_IDS:
        snapshot, error = service.history_snapshot(key, 365)
        if error:
            st.warning(f"CoinLore reference status · {error.value}")
        snapshots.append(snapshot)
    if any(item is None for item in snapshots):
        return None
    now = datetime.now(UTC)
    sources = []
    for item in snapshots:
        cutoff = min(
            now,
            max(
                [
                    item.window.end,
                    *(event.receipt.retrieved_at for event in item.events),
                    *(event.revision.available_at for event in item.events),
                ]
            ),
        )
        sources.append(from_coinlore(item, cutoff))
    return Prices(*sources)


def _line(name, x, y, units):
    fig = go.Figure(
        go.Scatter(x=x, y=y, mode="lines+markers", name=name, connectgaps=False, marker={"size": 3})
    )
    fig.update_layout(height=280, margin={"l": 15, "r": 15, "t": 15, "b": 30}, yaxis_title=units)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def _overview(history, cutoff, prices):
    latest = history.latest
    st.subheader("Fear & Greed")
    st.metric(
        "Published index" if latest.origin == "observed" else "Fixture index",
        latest.value,
        help="Daily Bitcoin-oriented index on a 0–100 scale",
    )
    st.write(latest.classification)
    if history.attribution:
        st.markdown(f"Bitcoin-oriented market sentiment · [Alternative.me]({history.attribution})")
    st.caption(
        f"Provider date {latest.day} · Provider timestamp {latest.provider_at.isoformat()} · "
        f"Retrieved {history.retrieved_at.isoformat()} · Publication precision {latest.precision}"
    )
    st.caption(
        f"{len(history.readings):,} daily observations · {len(history.missing)} missing/conflicted "
        f"dates · {history.readings[0].day} to {latest.day} · history fingerprint {history.digest[:16]}"
    )
    if history.seconds_to_update is not None:
        update = history.retrieved_at + timedelta(seconds=history.seconds_to_update)
        st.caption(f"Provider countdown at retrieval implied an update around {update.isoformat()}")
    if history.revised_days or history.conflicts:
        st.warning(
            f"{len(history.revised_days)} revised dates · {len(history.conflicts)} conflicting dates excluded"
        )
    delta = changes(history.readings, cutoff=cutoff)
    st.write(
        " · ".join(
            f"{days} days: {change:+} points" if change is not None else f"{days} days: unavailable"
            for days, change in delta.items()
        )
    )
    rank, n = percentile(history.readings, latest, cutoff)
    st.caption(
        f"Trailing percentile {rank:.1f} across {n} prior readings"
        if rank is not None
        else f"Trailing percentile unavailable with {n} prior readings"
    )
    by_day = {row.day: row.value for row in history.readings}
    window = st.selectbox("Sentiment history days", [90, 365, 730], index=1)
    dates = [latest.day - i * DAY for i in reversed(range(window))]
    _line("Index", dates, [by_day.get(day) for day in dates], "Index points")
    runs = episodes(history.readings, cutoff)
    last = runs[-1]
    counts = {
        label: last.days
        if last.status.startswith("Ongoing") and last.classification == label
        else 0
        for label in ("Extreme Fear", "Extreme Greed")
    }
    st.caption(
        f"Current Extreme Fear duration: {counts['Extreme Fear']} days · "
        f"Current Extreme Greed duration: {counts['Extreme Greed']} days"
    )
    with st.expander("Recent extremes and sentiment transitions"):
        marks = prices.marks(cutoff) if prices else ({}, {})
        st.caption(
            "Episode returns start strictly after the assumed first release and end on the last aligned episode date."
        )
        table = []
        for run in reversed(runs[-20:]):
            start, end = run.start + 2 * DAY, run.end + 2 * DAY
            dates = [start + i * DAY for i in range(run.days)]
            valid = all(day in marks[0] and day in marks[1] for day in dates)
            entry = asdict(run)
            entry["Common price coverage"] = (
                f"{sum(day in marks[0] and day in marks[1] for day in dates)}/{run.days}"
            )
            for asset, grid in zip(("BTC", "ETH"), marks, strict=True):
                entry[f"{asset} return"] = (
                    float(grid[end].candle.close / grid[start].candle.close - 1) if valid else None
                )
            table.append(entry)
        st.dataframe(table, hide_index=True)


def _research(history, prices, cutoff, feature_rows):
    st.subheader("Historical sentiment studies")
    st.caption(
        "Retrospective daily close studies. Prices and sentiment retrieved today cannot establish historical possession."
    )
    asset = st.radio("Research asset", ["BTC", "ETH"], horizontal=True)
    name = st.selectbox("Predeclared sentiment cohort", [item.name for item in DEFAULT_COHORTS])
    cohort = next(item for item in DEFAULT_COHORTS if item.name == name)
    horizon = st.selectbox("Forward calendar days", HORIZONS)
    delay = st.selectbox("Additional publication delay (days)", [0, 1])
    recorded = st.checkbox("Require recorded acquisition and on-time price receipts")
    definition = next(item for item in REGISTRY if item.name == "Capitulation")
    feature_dates = {
        "divergence": {item.day for item in divergences(feature_rows, asset)},
        "capitulation": {
            item.day
            for item in feature_rows
            if classify(definition, item).status == "Limited evidence"
        },
    }
    if cohort.kind in {"divergence", "capitulation"} and (recorded or delay):
        st.info(
            "Feature-conditioned cohorts are available with the registered retrospective timing setting."
        )
        return
    evaluation = _assess(history, prices, horizon, cutoff, delay, recorded)
    want_interval = st.button("Calculate exploratory uncertainty")
    result = report(
        evaluation,
        cohort,
        asset,
        uncertainty=want_interval,
        feature_days=feature_dates.get(cohort.kind, ()),
    )
    st.write(
        f"Candidates {result.candidates} · Complete {len(result.outcomes)} · "
        f"Nonoverlapping {len(result.nonoverlap)} · Episode sensitivity {len(result.episode_sensitivity)}"
    )
    st.caption(f"Common UTC close window {evaluation.common_window} · Cutoff {cutoff.isoformat()}")
    if result.exclusions:
        st.dataframe(
            [{"Exclusion": reason, "Events": n} for reason, n in result.exclusions], hide_index=True
        )
    if len(result.outcomes) >= MIN_EVENTS:
        _cohort_statistics(result, asset)
    else:
        st.caption("Insufficient eligible events for cohort return and drawdown statistics.")
    st.info(
        "Daily forward windows overlap. The nonoverlapping sample counts disjoint return intervals. "
        "Cohort, asset and horizon comparisons are exploratory."
    )
    if result.inference_reason:
        st.warning(f"C4 inference unavailable · {result.inference_reason}")
    elif result.uncertainty:
        low, high = result.uncertainty
        st.write(f"Exploratory 95% moving-block interval for mean: {low:.2%} to {high:.2%}")
    else:
        st.caption("Sample floors pass for this selection. Uncertainty is calculated on request.")

    with st.expander("C4 coverage by cohort and horizon"):
        rows = []
        for days in HORIZONS:
            candidate = _assess(history, prices, days, cutoff, delay, recorded)
            for definition in DEFAULT_COHORTS:
                if definition.kind in feature_dates and (recorded or delay):
                    rows.append(
                        {
                            "Cohort": definition.name,
                            "Days": days,
                            "Gate": "Registered retrospective timing required",
                        }
                    )
                    continue
                row = report(
                    candidate,
                    definition,
                    asset,
                    feature_days=feature_dates.get(definition.kind, ()),
                )
                rows.append(
                    {
                        "Cohort": definition.name,
                        "Days": days,
                        "Events": len(row.outcomes),
                        "Nonoverlapping": len(row.nonoverlap),
                        "Excluded": sum(n for _, n in row.exclusions),
                        "Gate": row.inference_reason or "Initial sample floors passed",
                    }
                )
        st.dataframe(rows, hide_index=True)


def _cohort_statistics(result, asset):
    summaries = []
    for label, summary in (
        ("Descriptive cohort", result.full),
        ("Nonoverlapping subset", result.sensitivity),
        ("First eligible per episode", result.episode_summary),
        ("All eligible event dates", result.benchmark),
    ):
        if summary:
            details = asdict(summary)
            summaries.append(
                {
                    "Sample": label,
                    "Mean %": round(100 * summary.mean, 3),
                    "Median %": round(100 * summary.median, 3),
                    "Positive %": round(100 * summary.positive, 3),
                    "Worst drawdown %": round(100 * summary.worst_drawdown, 3),
                    **details,
                }
            )
    if result.full and result.benchmark:
        a, b = result.full, result.benchmark
        summaries.append(
            {
                "Sample": "Cohort minus baseline (descriptive)",
                "Mean %": 100 * (a.mean - b.mean),
                "Median %": 100 * (a.median - b.median),
                "Positive %": 100 * (a.positive - b.positive),
                "Worst drawdown %": 100 * (a.worst_drawdown - b.worst_drawdown),
            }
        )
    if summaries:
        st.dataframe(summaries, hide_index=True)
    if result.outcomes:
        i = ("BTC", "ETH").index(asset)
        for name, values in (
            ("Forward return %", [100 * item.returns[i] for item in result.outcomes]),
            ("Maximum drawdown %", [100 * item.drawdowns[i] for item in result.outcomes]),
        ):
            fig = go.Figure(go.Histogram(x=values, nbinsx=24))
            fig.update_layout(
                height=220, xaxis_title=name, margin={"l": 15, "r": 15, "t": 10, "b": 40}
            )
            st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
        with st.expander("Recent eligible event records"):
            st.dataframe(
                [
                    {
                        "Event date": item.event.day,
                        "Entry UTC": item.entry,
                        "Exit UTC": item.exit,
                        "Entry USD": item.entry_prices[i],
                        "Exit USD": item.exit_prices[i],
                        "Return": item.returns[i],
                        "Drawdown": item.drawdowns[i],
                        "Latest receipt": item.latest_input_receipt,
                    }
                    for item in reversed(result.outcomes[-30:])
                ],
                hide_index=True,
            )


def _comparison(history, prices, cutoff, features):
    a, b = prices.marks(cutoff)
    common = sorted(a.keys() & b.keys())
    st.subheader("BTC and ETH comparison")
    if not common:
        st.info("Common BTC/ETH price coverage is unavailable.")
        return
    st.caption(
        f"{len(a)} BTC and {len(b)} ETH eligible daily marks · {len(common)} common UTC dates"
    )
    if prices.origin == "observed":
        st.markdown(
            "Aggregate fiat USD references · [CoinLore](https://www.coinlore.com/cryptocurrency-data-api)"
        )
    st.caption(
        f"Latest common close {common[-1]} · "
        f"Latest input receipt {max(a[common[-1]].retrieved, b[common[-1]].retrieved).isoformat()}"
    )
    base, end = common[0], common[-1]
    dates = [base + i * DAY for i in range((end - base).days + 1)]
    btc = [
        float(a[day].candle.close / a[base].candle.close) if day in a and day in b else None
        for day in dates
    ]
    eth = [
        float(b[day].candle.close / b[base].candle.close) if day in a and day in b else None
        for day in dates
    ]
    _line(
        "BTC cumulative",
        dates,
        [100 * (value - 1) if value is not None else None for value in btc],
        "BTC return %",
    )
    _line(
        "ETH cumulative",
        dates,
        [100 * (value - 1) if value is not None else None for value in eth],
        "ETH return %",
    )
    _line(
        "BTC / ETH relative",
        dates,
        [100 * (p / q - 1) if p is not None and q else None for p, q in zip(btc, eth, strict=True)],
        "Relative performance %",
    )
    st.caption(
        "Changes in sentiment points and daily simple returns are compared after retrospective release alignment."
    )
    st.dataframe([asdict(row) for row in associations(history, prices, cutoff)], hide_index=True)
    st.subheader("Divergence candidates")
    st.caption(
        "Opposing seven-day changes or paired price extrema confirmed by two right-hand closes."
    )
    asset = st.radio("Divergence asset", ["BTC", "ETH"], horizontal=True)
    candidates = divergences(features, asset)
    if candidates:
        st.dataframe(
            [
                {
                    "Date": item.day,
                    "Logical confirmation": item.confirmed_at,
                    "Recorded availability": item.available_at,
                    f"{asset} return %": dict(item.values)[f"{asset} 7d return %"],
                    "Sentiment points": dict(item.values)["Sentiment 7d points"],
                    "Extremum direction": dict(item.values).get(
                        "Confirmed price-extremum divergence"
                    ),
                    "Revision": item.revision,
                }
                for item in reversed(candidates[-30:])
            ],
            hide_index=True,
        )
    else:
        st.info("No eligible divergence candidates in this window.")


def _evidence(feature_rows):
    st.subheader("Behavioural evidence")
    if not feature_rows:
        st.info("Insufficient aligned inputs for the behavioural research engine.")
        return
    item = feature_rows[-1]
    st.caption(
        f"Latest aligned observation {item.day} · Logical confirmation {item.confirmed_at.isoformat()} "
        f"· Recorded availability {item.available_at.isoformat()} · {item.source}"
    )
    names = [entry.name for entry in REGISTRY]
    name = st.selectbox("Behavioural hypothesis", names)
    entry = classify(REGISTRY[names.index(name)], item)
    st.write(entry.definition.hypothesis)
    st.write(entry.status)
    for label, lines in (
        ("Supporting observations", entry.supporting),
        ("Contradictory observations", entry.contradictory),
        ("Missing inputs", entry.missing),
        ("Alternative explanations", entry.definition.alternatives),
    ):
        if lines:
            st.markdown(f"**{label}**")
            for line in lines:
                st.write(f"• {line}")
    prior = [classify(entry.definition, row).status for row in feature_rows[-31:-1]]
    st.caption(
        f"Prior eligible comparison: {len(prior)} decisions · {prior.count(entry.status)} with this evidence "
        f"status · {entry.version} · {entry.identifier[:16]}"
    )
    if entry.definition.name == "Capitulation":
        confirmations = stabilization_candidates(feature_rows)
        if confirmations:
            follow_up = confirmations[-1]
            st.caption(
                f"Latest stabilization proxy observed on {follow_up.confirmed.day} "
                f"following downside evidence on {follow_up.pressure.observation.day}."
                f" Confirmation {follow_up.confirmed.confirmed_at.isoformat()}."
            )
        else:
            st.caption("No eligible subsequent stabilization proxy in this window.")
    st.subheader("Market-cycle hypotheses")
    st.caption(
        "Stage names are market metaphors. Several stages may qualify, and observed conditions can remain unclassified."
    )
    stages = cycle_candidates(item)
    st.write(
        ", ".join(stage.definition.name for stage in stages)
        or "Unclassified or insufficient evidence"
    )
    for stage in stages:
        st.caption(f"{stage.definition.name} · {'; '.join(stage.supporting)}")
    with st.expander("Historical research candidates"):
        rows = []
        previous = None
        for row in feature_rows:
            stages = tuple(stage.definition.name for stage in cycle_candidates(row))
            if stages != previous:
                rows.append(
                    {
                        "As of": row.day,
                        "Confirmed": row.confirmed_at,
                        "Receipt": row.available_at,
                        "Candidates": ", ".join(stages) or "Unclassified",
                        "Version": row.revision,
                    }
                )
                previous = stages
        st.dataframe(list(reversed(rows[-30:])), hide_index=True)


def show_behaviour(price_service, sentiment_service):
    st.title("Investor Psychology")
    st.caption("Sentiment, behavioural hypotheses and historical return research")
    source = st.radio(
        "Research data", ["Observed data", "Synthetic demonstration"], horizontal=True
    )
    if source == "Synthetic demonstration":
        st.warning("Synthetic demonstration. Index readings and prices are educational fixtures.")
        history, prices = demonstration()
        cutoff = prices.btc.cutoff
    else:
        if st.get_option("server.address") not in {"localhost", "127.0.0.1", "::1"}:
            st.info("Observed behavioural research requires an approved local loopback session.")
            return
        if sentiment_service is None:
            st.info(
                "Alternative.me sentiment is unavailable. Local source evidence and configuration are required."
            )
        st.button("Check shared provider cache")
        result = sentiment_service.read() if sentiment_service else None
        if result and result.error:
            st.warning(f"Alternative.me response status · {result.error.value}")
        if result and result.stale:
            st.warning(
                "Cached Alternative.me readings are stale. Treat recent interpretations as historical."
            )
        history = result.history if result else None
        prices = _prices(price_service) if price_service else None
        cutoff = datetime.now(UTC).replace(second=0, microsecond=0)
        if history:
            cutoff = max(cutoff, history.retrieved_at)
        if prices:
            cutoff = max(cutoff, prices.btc.cutoff, prices.eth.cutoff)
            marks = prices.marks(cutoff)
            st.markdown(
                f"Eligible daily reference marks · BTC {len(marks[0])} · ETH {len(marks[1])} · "
                "[CoinLore](https://www.coinlore.com/cryptocurrency-data-api)"
            )
        if history is None:
            st.info(
                "C4 unavailable. Eligible sentiment releases are required before matched studies can run."
            )
            return
    tabs = st.tabs(["Sentiment", "Evidence", "Cohorts", "Comparison"])
    features = _features(history, prices, cutoff) if prices else ()
    with tabs[0]:
        _overview(history, cutoff, prices)
    with tabs[1]:
        _evidence(features)
    with tabs[2]:
        if prices:
            _research(history, prices, cutoff, features)
        else:
            st.info("C4 unavailable. Eligible matched daily BTC and ETH histories are required.")
    with tabs[3]:
        if prices:
            _comparison(history, prices, cutoff, features)
        else:
            st.info("Eligible common-market reference prices are unavailable.")
