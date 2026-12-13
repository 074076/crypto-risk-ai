"""Local, attributed Investor Psychology workspace."""

from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from math import isfinite

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.behaviour.descriptive import changes, episodes, percentile
from cryptorisk.behaviour.evidence import (
    CYCLE,
    REGISTRY,
    SOURCE_OVERLAP,
    associations,
    classify,
    cycle_candidates,
    divergences,
    feature_events,
    feature_history,
    stabilization_candidates,
)
from cryptorisk.behaviour.sentiment import (
    ATTRIBUTION,
    CLASSES,
    DAY,
    MAX_BYTES,
    History,
    Reading,
    decode_response,
)
from cryptorisk.behaviour.study import (
    DEFAULT_COHORTS,
    HORIZONS,
    Prices,
    assess,
    designated_entry,
    report,
)
from cryptorisk.live import HISTORY_IDS
from cryptorisk.predictive import public_scope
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
        acquisition="fixture",
    ), Prices(btc, eth)


@st.cache_data(max_entries=8, ttl=900, show_spinner=False)
def _features(history, prices, cutoff):
    return feature_history(history, prices, cutoff)


@st.cache_data(max_entries=24, ttl=900, show_spinner=False)
def _cached_assess(history, prices, horizon, cutoff, delay, recorded, kind, features):
    return assess(
        history,
        prices,
        horizon,
        cutoff,
        delay_days=delay,
        recorded=recorded,
        feature_kind=kind,
        features=features,
    )


def _assess(history, prices, horizon, cutoff, delay, recorded, kind=None, features=()):
    if history.acquisition == "imported":
        return assess(
            history,
            prices,
            horizon,
            cutoff,
            delay_days=delay,
            recorded=recorded,
            feature_kind=kind,
            features=features,
        )
    return _cached_assess(history, prices, horizon, cutoff, delay, recorded, kind, features)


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
    try:
        return Prices(*sources)
    except ValueError as exc:
        st.warning(f"CoinLore references are ineligible · {exc}")
        return None


def _line(name, x, y, units):
    fig = go.Figure(
        go.Scatter(x=x, y=y, mode="lines+markers", name=name, connectgaps=False, marker={"size": 3})
    )
    fig.update_layout(height=280, margin={"l": 15, "r": 15, "t": 15, "b": 30}, yaxis_title=units)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def _utc(value):
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _percent(value):
    number = 100 * value
    return round(number, 3) if isfinite(number) else None


def _ratio(numerator, denominator):
    if not denominator:
        return None
    value = float(numerator / denominator)
    return value if isfinite(value) else None


def _overview(history, cutoff, prices, stale=False):
    latest = history.latest
    st.subheader("Fear & Greed")
    label = {
        "imported": "Archived index",
        "fixture": "Fixture index",
        "direct": "Published index",
    }[history.acquisition]
    st.metric(
        label,
        latest.value,
        help="Daily Bitcoin-oriented index on a 0–100 scale",
    )
    st.write(latest.classification)
    if history.attribution:
        st.markdown(f"Bitcoin-oriented market sentiment · [Alternative.me]({history.attribution})")
    st.caption(
        f"Provider date {latest.day} · Provider timestamp {_utc(latest.provider_at)} · "
        f"{'Imported locally' if history.acquisition == 'imported' else 'Retrieved'} "
        f"{_utc(history.retrieved_at)} · Publication precision {latest.precision}"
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
            f"{days}d: {change:+} points" if change is not None else f"{days}d: unavailable"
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
    if stale or history.acquisition == "imported" or last.status == "Right-censored":
        st.caption("Current Extreme Fear and Extreme Greed durations are unknown.")
    else:
        for label in ("Extreme Fear", "Extreme Greed"):
            days = last.days if last.classification == label else 0
            st.caption(f"{label} duration in available data · {days}d")
    with st.expander("Recent extremes and sentiment transitions"):
        marks = prices.marks(cutoff) if prices else ({}, {})
        st.caption(
            "Episode returns use the first UTC close strictly after each endpoint release "
            "boundary and require every intervening common daily mark."
        )
        table = []
        for run in reversed(runs[-20:]):
            start = designated_entry(run.readings[0].historical_boundary).date()
            end = designated_entry(run.readings[-1].historical_boundary).date()
            dates = [start + i * DAY for i in range((end - start).days + 1)]
            coverage = sum(day in marks[0] and day in marks[1] for day in dates)
            valid = bool(dates) and coverage == len(dates) and start < end
            status = run.status
            if status.startswith("Ongoing") and (stale or history.acquisition == "imported"):
                status = "Right-censored"
            entry = {
                "Classification": run.classification,
                "Start date": run.start,
                "End date": run.end,
                "Days": run.days,
                "Low": run.low,
                "High": run.high,
                "Average": round(run.average, 2),
                "Status": status,
                "Evidence available": _utc(run.available_at),
                "First close": start,
                "Last close": end,
                "Common price coverage": f"{coverage}/{len(dates)}",
            }
            for asset, grid in zip(("BTC", "ETH"), marks, strict=True):
                ratio = _ratio(grid[end].candle.close, grid[start].candle.close) if valid else None
                entry[f"{asset} return %"] = _percent(ratio - 1) if ratio is not None else None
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
    recorded = st.checkbox(
        "Require recorded acquisition and on-time price receipts",
        disabled=history.acquisition == "imported",
        key=f"behaviour-recorded-{history.acquisition}",
    )
    if history.acquisition == "imported":
        st.caption(
            "Imported archives support retrospective studies using the documented release convention."
        )
    features = {
        kind: feature_events(feature_rows, kind, asset) for kind in ("divergence", "capitulation")
    }
    timed = cohort.kind if cohort.kind in features else None
    evaluation = _assess(
        history, prices, horizon, cutoff, delay, recorded, timed, features.get(timed, ())
    )
    want_interval = st.button("Calculate exploratory uncertainty")
    result = report(evaluation, cohort, asset, uncertainty=want_interval)
    st.write(
        f"Candidates {result.candidates} · Complete {len(result.outcomes)} · "
        f"Nonoverlapping {len(result.nonoverlap)} · Episode sensitivity {len(result.episode_sensitivity)}"
    )
    st.caption(
        f"Delivered {result.delivered} · Duplicate or conflicting {result.duplicate_or_conflicting} "
        f"· Outside entry window {result.outside_window} "
        f"· Feature evidence unavailable {result.unavailable_features} · Unavailable at cutoff "
        f"{result.unavailable_at_cutoff} · Other cohorts {result.outside_cohort}"
    )
    st.caption(
        f"Scheduled common UTC close window {evaluation.scheduled_window} · "
        f"First/last available common close {evaluation.common_window} · Cutoff {_utc(cutoff)}"
    )
    st.caption(
        f"Benchmark complete outcomes {result.benchmark_count} under the same entry and path rules."
    )
    if result.exclusions:
        st.dataframe(
            [{"Exclusion": reason, "Events": n} for reason, n in result.exclusions], hide_index=True
        )
    if result.descriptive_eligible:
        _cohort_statistics(result, asset)
    else:
        st.caption("Insufficient eligible events for cohort return and drawdown statistics.")
    for limitation in result.sensitivity_limits:
        st.caption(limitation)
    if result.inference_reason:
        st.warning(f"C4 uncertainty unavailable · {result.inference_reason}")
    elif result.uncertainty:
        low, high = result.uncertainty
        st.write(
            f"Experimental 95% resampling interval for one cohort mean · {low:.2%} to {high:.2%}"
        )
        with st.expander("Resampling sensitivity"):
            st.dataframe(
                [
                    {
                        "Method": label,
                        "Lower %": _percent(interval[0]),
                        "Upper %": _percent(interval[1]),
                    }
                    for label, interval in result.resampling_sensitivity
                ],
                hide_index=True,
            )
    else:
        st.caption("Experimental resampling is available on request.")

    with st.expander("C4 coverage by cohort and horizon"):
        rows = []
        for days in HORIZONS:
            evaluations = {
                kind: _assess(history, prices, days, cutoff, delay, recorded, kind, events)
                for kind, events in ((None, ()), *features.items())
            }
            for definition in DEFAULT_COHORTS:
                timed = definition.kind if definition.kind in features else None
                row = report(evaluations[timed], definition, asset)
                rows.append(
                    {
                        "Cohort": definition.name,
                        "Days": days,
                        "Candidates": row.candidates,
                        "Complete": len(row.outcomes),
                        "Nonoverlapping": len(row.nonoverlap),
                        "Excluded": sum(n for _, n in row.exclusions),
                        "Gate": row.inference_reason or "Experimental resampling available",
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
            summaries.append(
                {
                    "Sample": label,
                    "N": summary.count,
                    "Mean %": _percent(summary.mean),
                    "Median %": _percent(summary.median),
                    "SD %": _percent(summary.sd) if summary.sd is not None else None,
                    "Positive %": _percent(summary.positive),
                    "Zero %": _percent(summary.zero),
                    "Negative %": _percent(summary.negative),
                    "Return P5 %": _percent(summary.percentiles[0]),
                    "Return P95 %": _percent(summary.percentiles[2]),
                    "Min return %": _percent(summary.minimum),
                    "Max return %": _percent(summary.maximum),
                    "Median drawdown %": _percent(summary.median_drawdown),
                    "Worst drawdown %": _percent(summary.worst_drawdown),
                }
            )
    if result.full and result.benchmark:
        a, b = result.full, result.benchmark
        summaries.append(
            {
                "Sample": "Cohort minus baseline (descriptive)",
                "Mean %": _percent(a.mean - b.mean),
                "Median %": _percent(a.median - b.median),
                "Positive %": _percent(a.positive - b.positive),
                "Worst drawdown %": _percent(a.worst_drawdown - b.worst_drawdown),
            }
        )
    if summaries:
        st.dataframe(summaries, hide_index=True)
    if result.outcomes:
        i = ("BTC", "ETH").index(asset)
        for name, values in (
            ("Forward return %", [_percent(item.returns[i]) for item in result.outcomes]),
            ("Maximum drawdown %", [_percent(item.drawdowns[i]) for item in result.outcomes]),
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
                        "Return %": _percent(item.returns[i]),
                        "Drawdown %": _percent(item.drawdowns[i]),
                        "Latest receipt": _utc(item.latest_input_receipt),
                        "Feature confirmed": _utc(item.feature.confirmed_at)
                        if item.feature
                        else None,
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
        _ratio(a[day].candle.close, a[base].candle.close) if day in a and day in b else None
        for day in dates
    ]
    eth = [
        _ratio(b[day].candle.close, b[base].candle.close) if day in a and day in b else None
        for day in dates
    ]
    _line(
        "BTC cumulative",
        dates,
        [_percent(value - 1) if value is not None else None for value in btc],
        "BTC return %",
    )
    _line(
        "ETH cumulative",
        dates,
        [_percent(value - 1) if value is not None else None for value in eth],
        "ETH return %",
    )
    _line(
        "BTC / ETH relative",
        dates,
        [
            _percent(p / q - 1) if p is not None and q else None
            for p, q in zip(btc, eth, strict=True)
        ],
        "Relative performance %",
    )
    st.caption(
        "Changes in sentiment points and daily simple returns are compared after retrospective release alignment."
    )
    st.caption(SOURCE_OVERLAP)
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
                    f"{asset} return %": dict(item.values).get(f"{asset} 7d return %"),
                    "Sentiment points": dict(item.values).get("Sentiment 7d points"),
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
        f"Latest aligned observation {item.day} · Logical confirmation {_utc(item.confirmed_at)} "
        f"· Recorded availability {_utc(item.available_at)} · {item.source}"
    )
    names = [entry.name for entry in REGISTRY]
    name = st.selectbox("Behavioural hypothesis", names)
    entry = classify(REGISTRY[names.index(name)], item)
    st.write(entry.definition.hypothesis)
    st.write(entry.status)
    if entry.dependence:
        st.caption(entry.dependence)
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
    with st.expander("Evidence for all 12 cycle hypotheses"):
        st.dataframe(
            [
                {
                    "Stage": stage.definition.name,
                    "Assessment": stage.status,
                    "Supporting": " · ".join(stage.supporting),
                    "Contradictory": " · ".join(stage.contradictory),
                    "Missing": " · ".join(stage.missing),
                    "Alternatives": " · ".join(stage.definition.alternatives),
                    "Shared inputs": stage.dependence or "",
                }
                for definition in CYCLE
                if (stage := classify(definition, item))
            ],
            hide_index=True,
        )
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


def _import_history():
    st.markdown(f"Use a copy of the official JSON response. [Alternative.me API]({ATTRIBUTION})")
    st.caption(
        "User-supplied historical snapshot. Local import time is recorded. Source authenticity is user-attested."
    )
    uploaded = st.file_uploader(
        "Official Alternative.me API response", type="json", max_upload_size=2
    )
    if not uploaded or not st.checkbox(
        "I obtained this response from the official Alternative.me API"
    ):
        if st.session_state.pop("behaviour-import", None) is not None:
            public_scope.mark_revocation(st.session_state)
        return None
    if uploaded.size > MAX_BYTES:
        st.error("Sentiment response exceeds the allowed size.")
        return None
    raw = uploaded.getvalue()
    digest = sha256(raw).hexdigest()
    cached = st.session_state.get("behaviour-import")
    if cached and cached.digest == digest:
        return cached
    try:
        history = decode_response(raw, datetime.now(UTC), imported=True)
    except (ValueError, RecursionError):
        st.error("The file does not match the official Alternative.me JSON schema.")
        return None
    st.session_state["behaviour-import"] = history
    return history


def show_behaviour(price_service, sentiment_service, *, title="Investor Psychology"):
    st.title(title)
    st.caption("Sentiment, behavioural hypotheses and historical return research")
    source = st.radio(
        "Research data",
        ["Observed data", "Official response import", "Synthetic demonstration"],
        horizontal=True,
    )
    stale = False
    if source == "Synthetic demonstration":
        st.warning("Synthetic demonstration. Index readings and prices are educational fixtures.")
        history, prices = demonstration()
        cutoff = prices.btc.cutoff
    else:
        if st.get_option("server.address") not in {"localhost", "127.0.0.1", "::1"}:
            st.info("Observed behavioural research requires an approved local loopback session.")
            return
        if source == "Official response import":
            history = _import_history()
            stale = bool(history and datetime.now(UTC) >= history.stale_at)
            if stale:
                st.warning("The uploaded snapshot is historical. Current sentiment is unknown.")
        else:
            if sentiment_service is None:
                st.info(
                    "Alternative.me sentiment is unavailable. Local source configuration is required."
                )
            st.button("Check shared provider cache")
            result = sentiment_service.read() if sentiment_service else None
            if result and result.error:
                st.warning(f"Alternative.me connection or response status · {result.error.value}")
            stale = bool(result and result.stale)
            if stale:
                st.warning(
                    "Cached Alternative.me readings are stale. Treat recent interpretations as historical."
                )
            history = result.history if result else None
            automatic = public_scope.automatic_sentiment(st.session_state)
            if automatic and (history is None or automatic.latest.day > history.latest.day):
                history = automatic
                stale = datetime.now(UTC) >= history.stale_at
        prices = _prices(price_service) if price_service else None
        if history and price_service and prices is None:
            st.button("Retry CoinLore price histories")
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
    calculate_features = feature_history if history.acquisition == "imported" else _features
    features = calculate_features(history, prices, cutoff) if prices else ()
    with tabs[0]:
        _overview(history, cutoff, prices, stale)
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
