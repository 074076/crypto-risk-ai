"""Opt-in local macroeconomic and legislative intelligence workspaces."""

import csv
from datetime import UTC, datetime
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from cryptorisk.macro.analytics import RULES, derive, evaluate, feature_fresh, observation_fresh
from cryptorisk.macro.contracts import Basis, Book, Frequency
from cryptorisk.macro.events import (
    BILLS,
    Status,
    events_from_service,
    read_bill_snapshot,
    snapshot_view,
)
from cryptorisk.macro.markets import (
    HORIZONS,
    WINDOWS,
    aligned_returns,
    association,
    crypto_marks,
    event_reaction,
)
from cryptorisk.macro.registry import SERIES, UNAVAILABLE
from cryptorisk.macro.research import STUDIES, retrospective_macro_study
from cryptorisk.macro.sources import PublicService, archive_name, read_archive, read_batch
from cryptorisk.onchain.context import derivatives_context, sentiment_context
from cryptorisk.onchain.contracts import DAY, LICENSE, NATIVE, STABLES, Metric, midnight
from cryptorisk.onchain.dashboard import archive_service
from cryptorisk.predictive import public_scope

AREAS = {
    "Fiscal receipts": ("OMB_FY17_RECEIPTS",),
    "Central banks": ("DFEDTARL", "DFEDTARU", "EFFR", "FEDFUNDS", "ECB_DFR"),
    "Liquidity and money": ("WALCL", "WDTGAL", "RRPONTSYD", "WRESBAL", "M1SL", "M2SL"),
    "Inflation and employment": (
        "CPIAUCSL",
        "CPILFESL",
        "PCEPI",
        "PCEPILFE",
        "PPIACO",
        "UNRATE",
        "PAYEMS",
        "CIVPART",
    ),
    "Economic growth": (
        "WDI_GDP_USA",
        "WDI_GDP_JPN",
        "WDI_GDP_IND",
        "GDP",
        "GDPC1",
        "INDPRO",
        "RSAFS",
    ),
    "Yield curve and credit": ("DGS3MO", "DGS2", "DGS5", "DGS10", "DGS30", "DFII10"),
    "Economic release calendar": (),
    "Cross-asset research": ("DTWEXBGS", "DCOILWTICO", "DCOILBRENTEU"),
}
COUNTRIES = ("United States",)
CRYPTO = ("BTC", "ETH", "SOL")


@st.cache_resource
def _service(directory: Path):
    return PublicService(directory)


def _rights(*, legislative=False):
    if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
        st.info("Observed research requires a local loopback session.")
        return False
    allowed = st.checkbox(
        "Enable attributed noncommercial local research",
        key="macro-rights",
        value=st.session_state.get("macro-scope-granted", False),
    )
    if not allowed and st.session_state.get("macro-scope-granted"):
        public_scope.mark_revocation(st.session_state)
    st.session_state["macro-scope-granted"] = allowed
    if not allowed:
        for key in tuple(st.session_state):
            if key.startswith("macro-data-"):
                del st.session_state[key]
    return allowed or bool(
        public_scope.bills(st.session_state)
        if legislative
        else public_scope.macro(st.session_state).snapshots
    )


def _book():
    return st.session_state.get("macro-data-book", Book())


def _load_series(service, key):
    spec = SERIES[key]
    st.markdown(f"[Official series or archive]({spec.source})")
    st.caption(f"{spec.institution} · {spec.unit} · {spec.seasonality} · {spec.rights}")
    options = (
        ("Direct official archive", "Official CSV import", "Attested ALFRED JSON")
        if spec.provider == "FRED"
        else (
            "Direct official archive",
            "Official CSV import",
        )
    )
    mode = st.radio("Acquisition", options, horizontal=True, key=f"macro-data-mode-{key}")
    try:
        if mode == "Direct official archive":
            if not st.button("Read official macro archive", key=f"macro-read-{key}"):
                return
            result, error = service.series(key, permitted=True)
            if error:
                st.warning(error)
                return
        else:
            vintage = mode == "Attested ALFRED JSON"
            expected = archive_name(key, vintage)
            upload = st.file_uploader(
                f"Official {expected}",
                type="json" if vintage else "csv",
                max_upload_size=4,
                key=f"macro-data-file-{key}-{mode}",
            )
            attested = st.checkbox(
                "I obtained the complete file from the identified official source",
                key=f"macro-data-attest-{key}-{mode}",
            )
            if not st.button("Admit official series", disabled=not (upload and attested)):
                return
            result = read_archive(
                upload.getvalue(),
                key,
                datetime.now(UTC),
                permitted=True,
                filename=upload.name,
                attested=attested,
                vintages=vintage,
            )
        st.session_state["macro-data-book"] = _book().add(result, permitted=True)
        if result.mode == "vintages" and not result.receipt.series_identity:
            st.warning(
                "Bare ALFRED response retained for inspection. A matching request-series wrapper is required for vintage views."
            )
    except (ValueError, UnicodeError, csv.Error, RecursionError) as failure:
        st.error(f"Archive rejected · {failure}")


def _load_batch():
    with st.expander("Import multiple official macro series"):
        uploads = st.file_uploader(
            "Official CSV and ALFRED JSON files",
            type=("csv", "json"),
            accept_multiple_files=True,
            max_upload_size=4,
            key="macro-data-batch-files",
        )
        attested = st.checkbox(
            "I obtained these files from the named official sources", key="macro-data-batch-scope"
        )
        if not st.button("Validate files", disabled=not (uploads and attested)):
            return
        try:
            if len(uploads) > 20 or sum(file.size for file in uploads) > 16_000_000:
                raise ValueError("Use at most 20 files totaling 16 MB")
            datasets, errors = read_batch(
                tuple((file.name, file.getvalue()) for file in uploads),
                lambda: datetime.now(UTC),
                permitted=True,
            )
            retained = _book()
            for item in datasets:
                retained = retained.add(item, permitted=True)
            st.session_state["macro-data-book"] = retained
            st.success(f"{len(datasets)} series datasets admitted")
            for item in datasets:
                if item.mode == "vintages" and not item.receipt.series_identity:
                    st.warning(
                        f"{item.spec.key} vintage views require a matching request-series wrapper."
                    )
            for key, error in errors:
                st.warning(f"{key} · {error}")
        except ValueError as error:
            st.error(str(error))


def _month_step(day, stride):
    month = day.month - 1 + stride
    return day.replace(year=day.year + month // 12, month=month % 12 + 1, day=1)


def _calendar(spec, start, stop):
    if spec.frequency in {Frequency.DAILY, Frequency.WEEKLY}:
        stride = 1 if spec.frequency == Frequency.DAILY else 7
        if stride == 7:
            start += ((2 - start.weekday()) % 7) * DAY
        count = (stop - start).days // stride + 1
        if count > 50_000:
            raise ValueError("Select a shorter chart period")
        return tuple(start + stride * i * DAY for i in range(max(0, count)))
    width = {Frequency.MONTHLY: 1, Frequency.QUARTERLY: 3, Frequency.ANNUAL: 12}[spec.frequency]
    if spec.provider == "OMB":
        from datetime import date

        return tuple(
            day
            for y in range(start.year, stop.year + 1)
            if start <= (day := date(y, 7 if y + 1 <= 1976 else 10, 1)) <= stop
        )
    first = start.replace(month=((start.month - 1) // width) * width + 1, day=1)
    if first < start:
        first = _month_step(first, width)
    return tuple(d for i in range(1200) if (d := _month_step(first, i * width)) <= stop)


def _chart(spec, view, now):
    if not view.observations:
        st.info("No eligible observations at this cutoff and vintage setting.")
        return
    days = {r.day: r for r in view.observations}
    latest_in_snapshot = max(days.keys() | view.ambiguous)
    last = st.date_input(
        "Chart end date (UTC)",
        value=latest_in_snapshot,
        min_value=min(days),
        max_value=now.date(),
        key=f"macro-chart-end-{spec.key}-{latest_in_snapshot}",
    )
    window = st.selectbox(
        "Calendar period", ("365 calendar days", "1,826 calendar days", "All observed"), index=2
    )
    start = (
        min(days)
        if window == "All observed"
        else last - (364 if window == "365 calendar days" else 1825) * DAY
    )
    change_dated = spec.key == "ECB_DFR"
    stamps = (
        sorted(day for day in days.keys() | view.ambiguous if start <= day <= last)
        if change_dated
        else _calendar(spec, start, last)
    )
    available = [days[d] for d in stamps if d in days]
    if not available:
        st.info("The selected calendar period contains no eligible observations.")
        return
    latest = available[-1]
    st.metric("Latest eligible reference value", f"{latest.value:,.6g}", border=True)
    unit = f"{spec.unit} ({spec.currency})" if spec.currency else spec.unit
    period = (
        f"effective change date {latest.day}"
        if change_dated
        else f"observation {latest.period[0]} to {latest.period[1]} exclusive"
    )
    st.caption(
        f"{unit} · {period} · {latest.receipt.origin.title()} receipt {latest.receipt.acquired:%Y-%m-%d %H:%M} UTC"
    )
    clock = latest.public_at
    st.caption(
        f"Public availability bound {clock:%Y-%m-%d %H:%M} UTC"
        if clock
        else "Publication timestamp unavailable. Descriptive cohort only."
    )
    withheld = sum(day in view.ambiguous for day in stamps)
    if change_dated:
        st.caption(
            f"{start} to {last} · {len(available)}/{len(stamps)} delivered change-date rows · "
            f"{withheld} withheld. The calendar between changes is outside this series' sampling design."
        )
        st.info(
            "Latest change in the imported snapshot. This view does not establish the live rate."
        )
    else:
        st.caption(
            f"{start} to {last} · {len(available)}/{len(stamps)} calendar grid points · "
            f"{withheld} ambiguous or withheld dates in scope"
        )
        if spec.frequency == Frequency.DAILY:
            st.caption(
                "The daily calendar grid includes closed sessions. Missing values remain unfilled."
            )
        if not observation_fresh(latest, now):
            st.info("Historical observation. Current conditions require a newer eligible source.")
    fig = go.Figure(
        go.Scattergl(
            x=stamps,
            y=[float(days[d].value) if d in days else None for d in stamps],
            connectgaps=False,
            mode="markers" if change_dated or len(available) == 1 else "lines",
            line={"color": "#64e5b5", "width": 2},
        )
    )
    fig.update_layout(
        height=300, margin={"l": 12, "r": 8, "t": 15, "b": 30}, yaxis_title=latest.spec.unit
    )
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    with st.expander("Observation provenance"):
        st.code(latest.receipt.fingerprint, language=None)
        st.caption(f"Revision {latest.identity} · {latest.spec.definition}")
        st.markdown(f"[Admitted source]({latest.receipt.source})")


def _features(book, basis, cutoff, area):
    views = {
        key: book.view(key, cutoff, basis, permitted=True).observations
        for key in SERIES
        if any(item.spec.key == key for item in book.snapshots)
    }
    try:
        facts = derive(views)
    except ValueError as exc:
        st.warning(f"Feature construction withheld · {exc}")
        return
    if not facts:
        st.info("Load compatible dated series to calculate evidence.")
    with st.expander("Calculated evidence", expanded=area == "Fiscal receipts"):
        st.dataframe(
            [
                {
                    "Metric": f.name,
                    "Value": f"{f.value:.2%}" if f.unit == "fraction" else f"{f.value:,.5g}",
                    "Unit": "proportional change" if f.unit == "fraction" else f.unit,
                    "Date": f.day,
                    "Input revisions": len(f.witnesses),
                    "Window start": min(row.day for row in f.witnesses),
                    "Scope": (
                        "Historical change"
                        if f.name == "Last observed Fed midpoint change"
                        else "Dated reference"
                        if feature_fresh(f, cutoff)
                        else "Stale at cutoff"
                    ),
                }
                for f in facts
            ],
            hide_index=True,
        )
        default = next((i for i, r in enumerate(RULES) if facts and r.feature == facts[0].name), 0)
        selected = st.selectbox(
            "Evidence hypothesis", RULES, index=default, format_func=lambda r: r.name
        )
        conclusion = evaluate(selected, facts, book=book, cutoff=cutoff, basis=basis)
        st.subheader(conclusion.state)
        if conclusion.missing:
            st.caption("Missing mandatory input · " + ", ".join(conclusion.missing))
        if conclusion.corroborating:
            st.caption(
                "Related observations · " + ", ".join(f.name for f in conclusion.corroborating)
            )
        if selected.feature == "Fed midpoint change":
            st.caption(
                "Compares consecutive daily target ranges. An unchanged range does not establish an "
                "official hold decision. Tightening and easing cycles need separate decision evidence."
            )
        st.caption(
            f"Required input · {selected.feature} · threshold {selected.threshold} · "
            f"direction {'increase' if selected.direction > 0 else 'decrease'}"
        )
        if conclusion.witness:
            fact = conclusion.witness
            st.caption(
                f"Feature {fact.identity[:16]} · available from retained receipts by {fact.available:%Y-%m-%d %H:%M} UTC"
            )
            with st.popover("Feature input witnesses"):
                for row in fact.witnesses:
                    st.write(f"{row.spec.key} · {row.day} · {row.value} {row.spec.unit}")
                    st.caption(
                        f"Observed revision {row.identity[:16]} · {row.receipt.origin} receipt {row.receipt.acquired:%Y-%m-%d %H:%M} UTC"
                    )
        st.caption(f"Alternative explanations · {selected.alternatives}")
    if area == "Yield curve and credit":
        keys = ("DGS3MO", "DGS2", "DGS5", "DGS10", "DGS30")
        eligible = [{r.day: r for r in views.get(key, ())} for key in keys]
        dates = {stamp for scope in eligible for stamp in scope}
        shared = [stamp for stamp in dates if sum(stamp in p for p in eligible) >= 2]
        if shared:
            day = max(shared)
            selected = [
                (key, p[day].value) for key, p in zip(keys, eligible, strict=True) if day in p
            ]
            fig = go.Figure(
                go.Scatter(
                    x=[k for k, _ in selected],
                    y=[float(v) for _, v in selected],
                    mode="lines+markers",
                )
            )
            fig.update_layout(
                height=270, title=f"Matched Treasury yields · {day}", yaxis_title="percent"
            )
            st.plotly_chart(fig, width="stretch")


def _crypto(directory, asset, cutoff=None):
    st.markdown(
        f"Crypto references [Coin Metrics Community](https://github.com/coinmetrics/data) · [CC BY-NC 4.0]({LICENSE})"
    )
    if st.button(f"Read {asset} historical prices", key=f"macro-price-{asset}"):
        archive, error = archive_service(directory).get(asset.lower(), permitted=True)
        if error:
            st.warning(error)
        if archive:
            st.session_state[f"macro-data-archive-{asset}"] = archive
    archive = st.session_state.get(f"macro-data-archive-{asset}")
    cutoff = cutoff or datetime.now(UTC)
    if archive is None:
        return ()
    st.caption(
        f"{asset} · USD daily reference closes at 00:00 UTC · "
        f"{archive.receipt.origin} archive acquired {archive.receipt.acquired:%Y-%m-%d %H:%M} UTC"
    )
    if archive.receipt.acquired > cutoff:
        st.info(f"{asset} archive was received after the selected cutoff.")
        return ()
    return crypto_marks(archive.rows, asset, cutoff)


def _cross_assets(directory, cutoff, basis):
    st.subheader("Aligned crypto reference returns")
    st.caption(
        "An equity, bond or commodity series requires independently admitted prices and a verified market calendar."
    )
    asset = st.selectbox("Comparison asset", ("ETH", "SOL"))
    count = st.selectbox("Return observations", WINDOWS)
    if cutoff is None:
        first, second = _crypto(directory, "BTC"), _crypto(directory, asset)
        cutoff = datetime.now(UTC)
    else:
        first, second = _crypto(directory, "BTC", cutoff), _crypto(directory, asset, cutoff)
    st.caption(f"Actual research cutoff · {cutoff:%Y-%m-%d %H:%M:%S} UTC")
    _macro_returns(first, second, asset, cutoff, basis)
    if not first or not second:
        st.info("Load both licensed price histories to evaluate close-aligned returns.")
        return
    end = min(max(r.close for r in first), max(r.close for r in second))
    span = tuple(end - i * DAY for i in reversed(range(count + 1)))
    rows = aligned_returns(first, second, span, cutoff)
    st.caption(
        f"{len(rows.pairs)} matched close intervals · {rows.missing} excluded · {span[0]:%Y-%m-%d} to {end:%Y-%m-%d}"
    )
    try:
        stat = association(rows.pairs)
    except ValueError as exc:
        st.info(str(exc))
        return
    st.metric("Pearson correlation", f"{stat.pearson:.4f}", border=True)
    st.caption(
        f"Spearman {stat.spearman:.4f} · {asset} on BTC slope {stat.slope:.4f} · "
        f"intercept {stat.intercept:.4%} · residual sum of squares {stat.residual_sse:.6f}"
    )
    st.caption(
        "Descriptive daily price returns. Common shocks, sample dependence and volatility changes can affect these estimates."
    )


def _macro_returns(first, second, asset, cutoff, basis):
    with st.expander("Retrospective macro and crypto study"):
        if basis != Basis.LATEST:
            st.info("Latest-revised snapshot research requires the descriptive information view.")
            return
        study = st.selectbox("Macro condition", tuple(STUDIES))
        price_asset = st.radio("Study asset", ("BTC", asset), horizontal=True)
        marks = first if price_asset == "BTC" else second
        if not marks:
            st.info("Load the licensed crypto reference history for this asset.")
            return
        result = retrospective_macro_study(
            public_scope.macro(st.session_state), marks, study, cutoff, permitted=True, basis=basis
        )
        st.caption(
            "Seven-day USD reference returns from the end of each measurement period. "
            "Later revisions and delayed receipts make these results retrospective."
        )
        if result.statistics:
            stat = result.statistics
            st.caption(
                f"{stat.count} complete nonoverlapping paths · Pearson {stat.pearson:.3f} · "
                f"Spearman {stat.spearman:.3f} · OLS slope {stat.slope:.5f} per native macro unit"
            )
        else:
            st.info(
                f"{len(result.outcomes)} complete nonoverlapping paths. At least 30 varied observations are required for association and regression."
            )
        if result.benchmark is not None:
            st.metric("Matched-sample mean return", f"{result.benchmark:.2%}")
        st.dataframe(
            [
                {
                    "Macro sign": sign,
                    "Paths": count,
                    "Mean return": f"{mean:.2%}" if mean is not None else "Unavailable",
                }
                for sign, count, mean in result.signed_groups
            ],
            hide_index=True,
        )
        st.caption(
            "Exclusions · "
            + " · ".join(f"{reason} {count}" for reason, count in result.exclusions.items())
        )


def show_macro(directory):
    st.title("Global Macroeconomics", anchor=False)
    if not _rights():
        return
    area = st.selectbox("Research area", tuple(AREAS))
    now = datetime.now(UTC)
    today = now.date()
    basis = st.selectbox("Information view", list(Basis))
    chosen = st.date_input(
        "Information cutoff date (UTC)",
        value=today,
        max_value=today,
        min_value=datetime(1962, 1, 1).date(),
    )
    cutoff = min(now, midnight(chosen + DAY))
    if basis == Basis.PUBLIC:
        st.caption(
            "Public vintage reconstruction can use evidence acquired later. Date-only releases are eligible after the publisher-local date."
        )
    if basis == Basis.RECORDED:
        st.caption(
            "This view requires documented public availability and the actual application receipt by the selected cutoff."
        )
    if st.session_state.get("macro-scope-granted"):
        _load_batch()
    if chosen == today:
        cutoff = datetime.now(UTC)
    if AREAS[area]:
        key = st.selectbox("Series", AREAS[area], format_func=lambda key: SERIES[key].label)
        if st.session_state.get("macro-scope-granted"):
            _load_series(_service(directory), key)
        if chosen == today:
            cutoff = datetime.now(UTC)
        try:
            _chart(
                SERIES[key],
                public_scope.macro(st.session_state).view(key, cutoff, basis, permitted=True),
                cutoff,
            )
        except ValueError as exc:
            st.error(f"Series conflict · {exc}")
    else:
        vintage = [
            {
                "Series": row.spec.key,
                "Period": row.day,
                "Available UTC": row.public_at,
                "Value": str(row.value),
                "Actual receipt UTC": row.receipt.acquired,
            }
            for key in SERIES
            for row in public_scope.macro(st.session_state)
            .view(key, cutoff, basis, permitted=True)
            .observations
            if row.public_at is not None
        ]
        if vintage:
            st.dataframe(
                sorted(vintage, key=lambda r: r["Available UTC"], reverse=True)[:200],
                hide_index=True,
            )
        else:
            st.info(
                "Load a verified release or ALFRED history to inspect the dated release calendar."
            )
        st.caption(
            "Consensus and economic surprises require separately verified pre-release forecasts."
        )
    try:
        _features(public_scope.macro(st.session_state), basis, cutoff, area)
    except ValueError as exc:
        st.warning(f"Evidence withheld · {exc}")
    if area == "Cross-asset research":
        _cross_assets(directory, None if chosen == today else cutoff, basis)
    if area != "Fiscal receipts":
        with st.expander("Coverage limitations"):
            for heading, note in UNAVAILABLE.items():
                st.write(heading)
                st.caption(note)


def _load_bill(service, key):
    item = BILLS[key]
    mode = st.radio(
        "Legislative source", ("Direct official sample", "Official XML import"), horizontal=True
    )
    st.markdown(f"[Official GPO record]({item.url})")
    try:
        if mode == "Direct official sample":
            if not st.button("Read verified government record"):
                return
            snapshot, failure = events_from_service(service, key, permitted=True, snapshot=True)
            if failure:
                st.warning(failure)
                return
        else:
            upload = st.file_uploader(
                f"Official {item.filename}",
                type="xml",
                max_upload_size=4,
                key=f"macro-data-bill-{key}",
            )
            attested = st.checkbox(
                "I obtained this XML from the indicated GPO archive", key="macro-data-bill-attested"
            )
            if not st.button("Admit legislative record", disabled=not (upload and attested)):
                return
            snapshot = read_bill_snapshot(
                upload.getvalue(),
                key,
                datetime.now(UTC),
                permitted=True,
                filename=upload.name,
                attested=attested,
            )
        retained = st.session_state.get("macro-data-events", ())
        combined = retained if snapshot in retained else (*retained, snapshot)
        snapshot_view(combined, datetime.now(UTC), permitted=True)
        st.session_state["macro-data-events"] = combined
    except (ValueError, UnicodeError) as exc:
        st.error(f"Legislative record rejected · {exc}")


def _reaction(event, snapshots, directory, cutoff):
    st.subheader("Historical market reactions")
    asset = st.selectbox("Crypto reference", CRYPTO)
    horizon = st.selectbox("Daily horizon", HORIZONS)
    mode = st.radio(
        "Decision boundary", ("Official action-date sensitivity", "Recorded receipt sensitivity")
    )
    rows = _crypto(directory, asset, cutoff)
    if not rows:
        st.info("Load the separately licensed historical crypto price series.")
        return
    analysis_cutoff = cutoff or datetime.now(UTC)
    st.caption(f"Actual research cutoff · {analysis_cutoff:%Y-%m-%d %H:%M:%S} UTC")
    report = event_reaction(
        event,
        rows,
        analysis_cutoff,
        horizon=horizon,
        snapshots=snapshots,
        recorded=mode.startswith("Recorded"),
    )
    st.caption(report.mode)
    if report.outcome:
        st.metric("Observed price-path return", f"{report.outcome.result:.2%}", border=True)
        st.caption(
            f"Entry {report.outcome.start:%Y-%m-%d %H:%M} to exit {report.outcome.end:%Y-%m-%d %H:%M} UTC · {len(report.outcome.witnesses)} price witnesses"
        )
    if report.pre_event:
        st.caption(f"Separate pre-event price-window return {report.pre_event.result:.2%}")
    if report.eligible_mean is not None:
        st.metric("Benchmark mean return", f"{report.eligible_mean:.2%}", border=True)
        if report.excess is not None:
            st.caption(
                f"Simple excess {report.excess * 100:+.3f} percentage points · relative compounded performance {report.relative:+.3%}"
            )
    st.caption(
        f"{report.candidates} same-weekday candidates · {len(report.benchmark)} eligible complete nonoverlapping paths"
    )
    st.dataframe(
        [{"Exclusion": reason, "Count": count} for reason, count in report.excluded],
        hide_index=True,
    )
    for warning in report.warnings:
        st.info(warning)
    st.caption(
        "The source timeline is not a complete list of contemporaneous announcements. The comparison is descriptive."
    )
    if report.outcome:
        recorded = mode.startswith("Recorded")
        boundary = (
            max(event.public_boundary, event.receipt.acquired)
            if recorded
            else event.public_boundary
        )
        _earlier_context(asset, report.outcome.start, boundary, analysis_cutoff, recorded)


def _earlier_context(asset, anchor, boundary, cutoff, recorded):
    now = min(cutoff, boundary) if recorded else cutoff
    identity = next(a for a in NATIVE.values() if a.symbol == asset)
    with st.expander("Earlier-phase context at the entry boundary"):
        macro_archive = st.session_state.get(f"macro-data-archive-{asset}")
        notes = []
        if macro_archive is not None:
            notes.extend(
                {
                    "Metric": r.metric,
                    "Value": str(r.value),
                    "Unit": r.unit,
                    "Measurement end (UTC)": r.end,
                    "Receipt (UTC)": r.available,
                    "Witness": r.revision[:16],
                }
                for r in macro_archive.rows
                if r.end == anchor
                and r.visible(now)
                and r.metric in {Metric.TRANSACTIONS, Metric.MVRV, Metric.HASHRATE}
            )
        collection = public_scope.chain(st.session_state)
        if collection.archives:
            if collection is not None:
                for code in STABLES:
                    notes.extend(
                        {
                            "Metric": f"{r.asset.symbol} Ethereum contract supply",
                            "Value": str(r.value),
                            "Unit": r.unit,
                            "Measurement end (UTC)": r.end,
                            "Receipt (UTC)": r.available,
                            "Witness": r.revision[:16],
                        }
                        for r in collection.view(code, now, permitted=True)
                        if r.metric == Metric.SUPPLY and r.end == anchor
                    )
        sentiment = sentiment_context(
            public_scope.sentiment(st.session_state),
            identity,
            anchor,
            now,
        )
        try:
            derivatives = derivatives_context(
                public_scope.derivatives(st.session_state),
                identity,
                anchor,
                now,
                permitted=True,
            )
        except ValueError:
            derivatives = None
        notes.extend(
            {
                "Metric": ctx.name,
                "Value": str(ctx.value),
                "Unit": ctx.unit,
                "Measurement end (UTC)": ctx.measured,
                "Receipt (UTC)": ctx.available,
                "Witness": ctx.revisions[0][:16],
            }
            for ctx in (sentiment, derivatives)
            if ctx
        )
        if notes:
            st.dataframe(notes, hide_index=True)
        st.caption(
            "Showing only information available at the recorded decision boundary."
            if recorded
            else "These retrospective date matches include later acquisitions. They do not establish what was known at the decision boundary."
        )


def show_geopolitics(directory):
    st.title("Government and Geopolitics", anchor=False)
    if not _rights(legislative=True):
        return
    key = st.selectbox(
        "Official legislative file",
        tuple(BILLS),
        format_func=lambda k: f"H.R. {BILLS[k].number} · {BILLS[k].category}",
    )
    if st.session_state.get("macro-scope-granted"):
        _load_bill(_service(directory), key)
    now = datetime.now(UTC)
    chosen_cutoff = st.date_input(
        "Government receipt cutoff (UTC)", value=now.date(), max_value=now.date()
    )
    cutoff = None if chosen_cutoff == now.date() else midnight(chosen_cutoff + DAY)
    snapshots = public_scope.bills(st.session_state)
    records = snapshot_view(snapshots, cutoff or now, permitted=True)
    if not records:
        st.info("Load a primary-source record to inspect its lifecycle.")
        return
    country = st.selectbox("Country", ("All loaded", *COUNTRIES))
    category = st.selectbox(
        "Event category", ("All loaded", *sorted({e.category for e in records}))
    )
    selected = tuple(
        e
        for e in records
        if (country == "All loaded" or e.country == country)
        and (category == "All loaded" or e.category == category)
    )
    if not selected:
        st.info("No admitted actions match these filters.")
        return
    st.dataframe(
        [
            {
                "Action day": e.action_day,
                "Status": e.status,
                "Title": e.title,
                "Effective date": e.effective,
                "Evidence": "Primary-source action date",
            }
            for e in selected
        ],
        hide_index=True,
    )
    chosen = st.selectbox(
        "Research action",
        selected,
        index=len(selected) - 1,
        format_func=lambda e: f"{e.action_day} · {e.status} · H.R. {BILLS[e.root].number}",
    )
    st.subheader(chosen.status.value)
    st.text(chosen.title)
    st.text(chosen.summary)
    st.caption(
        f"Verified authority · {chosen.authority} · acquired {chosen.receipt.acquired:%Y-%m-%d %H:%M} UTC"
    )
    st.markdown(f"[Source evidence]({chosen.receipt.source})")
    st.caption("Possible transmission channels · " + ", ".join(chosen.channels))
    st.caption(chosen.uncertainties)
    with st.expander("Action version and timing"):
        st.code(chosen.receipt.fingerprint, language=None)
        st.caption(
            f"Version {chosen.version[:16]} · conservative date-only boundary {chosen.public_boundary:%Y-%m-%d %H:%M} UTC"
        )
    if chosen.status == Status.PROPOSAL:
        st.caption(
            "This row records an introduction. Check later lifecycle actions for enactment or implementation."
        )
    _reaction(chosen, snapshots, directory, cutoff)
