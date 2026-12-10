"""Session-isolated local portfolio workspace."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from cryptorisk.live import ATTRIBUTION, HISTORY_IDS, KNOWN_ASSETS
from cryptorisk.quant.analytics import (
    FinanceError,
    align,
    benchmark,
    compound,
    historical_tail,
    risk_statistics,
)
from cryptorisk.quant.ledger_csv import SAMPLE, export, preview
from cryptorisk.quant.market_inputs import current_marks, historical_inputs
from cryptorisk.quant.performance import track_ledger
from cryptorisk.quant.portfolio import (
    FIAT,
    Holding,
    Mark,
    Transaction,
    reconcile,
    value_portfolio,
)
from cryptorisk.quant.research import (
    monte_carlo,
    optimize,
    risk_allocation,
    sensitivity,
    simulate_path,
    universe,
)

SESSION_KEY = "private_phase02_ledger"
HOLDINGS_KEY = "private_phase02_holdings"
INPUT_REVISION = "private_phase02_input_revision"
ASSETS = {canonical: symbol for symbol, canonical in KNOWN_ASSETS.values()}


def friendly(symbol):
    return ASSETS.get(symbol, symbol)


def show_metrics(metrics):
    st.table(
        [
            {
                "Measure": metric.name,
                "Result": f"{metric.value:.6g}" if metric.value is not None else "Unavailable",
                "Units": metric.unit,
                "Coverage": f"{metric.eligible}/{metric.expected} ({metric.coverage:.1%})",
                "Reason / assumption": metric.reason
                or "; ".join((*metric.assumptions, *metric.warnings)),
            }
            for metric in metrics
        ]
    )
    if metrics:
        evidence = metrics[0].evidence
        st.caption(
            f"{evidence.source} · {evidence.currency} · {evidence.frequency} · "
            f"{evidence.start} to {evidence.end} · {evidence.origin} · {metrics[0].methodology}"
        )


def _configure_marks(service, base):
    quotes = service.current_quotes() if service else None
    market = current_marks(quotes.batch if quotes else None, datetime.now(UTC))
    revision = st.session_state.get(INPUT_REVISION, 0)
    with st.expander("Optional user-entered valuation marks and FX"):
        st.caption(
            "Use asset IDs such as bitcoin and ethereum. Marks are timestamped at application."
        )
        entries = st.text_area(
            "Asset and USD price, one pair per line",
            placeholder="bitcoin,48000",
            max_chars=16_384,
            key=f"phase02-valuation-{revision}",
        )
        fx = (
            st.text_input(
                "Base currency units per USD (user assumption)",
                max_chars=48,
                key=f"phase02-fx-{base}-{revision}",
            )
            if base != "USD"
            else ""
        )
        if st.button("Apply user valuation assumptions"):
            try:
                now = datetime.now(UTC)
                own = {}
                for line in entries.splitlines():
                    asset, price = line.split(",")
                    mark = Mark(
                        asset=asset.strip(),
                        currency="USD",
                        price=Decimal(price),
                        timestamp=now,
                        source="User valuation",
                        basis="user mark",
                        origin="user-entered",
                    )
                    if mark.asset in own:
                        raise FinanceError("Duplicate user mark")
                    own[mark.asset] = mark
                conversion = (
                    {}
                    if not fx
                    else {
                        ("USD", base): Mark(
                            asset="USD",
                            currency=base,
                            price=Decimal(fx),
                            timestamp=now,
                            source="User FX assumption",
                            basis="FX",
                            origin="user-entered",
                        )
                    }
                )
                st.session_state["private_phase02_marks"] = (base, own, conversion)
                st.rerun()
            except (ValueError, InvalidOperation, ValidationError):
                st.error("Invalid valuation input. Enter positive values and one asset per row.")
        if st.button("Clear user valuation assumptions"):
            st.session_state.pop("private_phase02_marks", None)
            st.rerun()
    stored = st.session_state.get("private_phase02_marks")
    if stored and stored[0] == base:
        if stored[1]:
            market.marks = stored[1]
            market.max_age = timedelta(hours=24)
        market.fx = stored[2]
    return market, quotes


def _append(rows, base, book):
    existing = st.session_state.get(SESSION_KEY, ())
    combined = (*existing, *rows)
    if len(combined) > 1000:
        raise FinanceError("Session ledger limit is 1,000 rows")
    if any(row.timestamp > datetime.now(UTC) for row in rows):
        raise FinanceError("Future transactions are unavailable")
    reconcile(combined, base, lambda _: book, asset_ids=frozenset(ASSETS | book.marks))
    st.session_state[SESSION_KEY] = combined


def _edit_ledger(base, book):
    ledger = st.session_state.get(SESSION_KEY, ())
    with st.expander("Enter a transaction"):
        kind = st.selectbox(
            "Transaction type",
            ["deposit", "withdrawal", "buy", "sell", "transfer", "fee", "migration"],
        )
        with st.form("transaction-form", clear_on_submit=True):
            stamp = st.date_input("Transaction date (00:00 UTC)")
            row = {
                "id": st.text_input("Unique transaction ID", max_chars=64),
                "timestamp": datetime.combine(stamp, time.min, UTC),
                "kind": kind,
                "account": st.text_input("Wallet / account", "local", max_chars=64),
                "asset": st.text_input("Canonical asset or fiat ID", "USD", max_chars=64),
                "quantity": st.text_input("Quantity", max_chars=48),
            }
            if kind in ("buy", "sell"):
                row.update(
                    currency=st.selectbox("Settlement currency", sorted(FIAT)),
                    price=st.text_input("Execution price", max_chars=48),
                    fee_asset=st.text_input("Fee asset (optional)", max_chars=64) or None,
                    fee=st.text_input("Fee amount (optional)", max_chars=48) or None,
                )
            if kind == "transfer":
                row["destination"] = st.text_input("Destination wallet", max_chars=64)
            if kind == "migration":
                row["target_asset"] = st.text_input("Successor asset", max_chars=64)
                row["ratio"] = st.text_input("New units per old unit", max_chars=48)
            if st.form_submit_button("Add transaction"):
                try:
                    _append((Transaction.model_validate(row),), base, book)
                    st.rerun()
                except ValidationError:
                    st.error("Invalid transaction fields.")
                except FinanceError as exc:
                    # Identifiers are bounded and validated on input, so they cannot inject markup here.
                    st.text(str(exc))
    with st.expander("Import or export ledger CSV"):
        st.download_button(
            "Download synthetic template", SAMPLE, "synthetic-ledger.csv", "text/csv"
        )
        revision = st.session_state.get(INPUT_REVISION, 0)
        upload = st.file_uploader("Ledger CSV", type=["csv"], key=f"phase02-upload-{revision}")
        if upload is not None:
            if upload.size > 512 * 1024:
                st.error("File exceeds 512 KiB.")
            else:
                candidate = preview(upload.getvalue(), ledger)
                if candidate.errors:
                    st.error(f"{len(candidate.errors)} validation error(s). Nothing imported.")
                    for message in candidate.errors[:30]:
                        st.text(message)
                elif candidate.rows:
                    st.caption(f"Preview of {len(candidate.rows)} validated rows")
                    st.dataframe([row.model_dump(mode="json") for row in candidate.rows])
                    if st.button("Confirm atomic import"):
                        try:
                            _append(candidate.rows, base, book)
                            st.rerun()
                        except FinanceError as exc:
                            st.text(str(exc))
        if ledger:
            st.download_button(
                "Export my ledger", export(ledger), "portfolio-ledger.csv", "text/csv"
            )
    if ledger:
        if any(row.account == "synthetic" for row in ledger):
            st.info("Illustrative ledger. These transactions represent hypothetical holdings.")
        st.table(
            [
                {
                    "Transaction": row.id,
                    "UTC": row.timestamp.isoformat(),
                    "Type": row.kind,
                    "Asset": friendly(row.asset),
                    "Quantity": str(row.quantity),
                }
                for row in ledger
            ]
        )
        with st.form("remove-transaction"):
            target = st.selectbox("Transaction to remove", [row.id for row in ledger])
            if st.form_submit_button("Remove transaction"):
                remaining = tuple(row for row in ledger if row.id != target)
                try:
                    reconcile(remaining, base, lambda _: book)
                    st.session_state[SESSION_KEY] = remaining
                    st.rerun()
                except FinanceError as exc:
                    st.text(str(exc))


def _edit_holdings(base):
    with st.form("holding", clear_on_submit=True):
        account = st.text_input("Wallet / account", "local", max_chars=64)
        asset = st.text_input("Canonical asset or fiat ID", "bitcoin", max_chars=64)
        quantity = st.text_input("Quantity", max_chars=48)
        basis = st.text_input("Total cost basis in portfolio currency (optional)", max_chars=48)
        price = st.text_input(
            "Acquisition price per unit in portfolio currency (optional)", max_chars=48
        )
        acquired = st.date_input("Acquisition date (optional)", value=None)
        if st.form_submit_button("Set holding"):
            try:
                if basis and price:
                    raise FinanceError("Supply one cost basis convention")
                if price and (not Decimal(price).is_finite() or Decimal(price) <= 0):
                    raise FinanceError("Acquisition price must be positive")
                row = Holding(
                    account=account,
                    asset=asset,
                    quantity=quantity,
                    basis=basis or (Decimal(price) * Decimal(quantity) if price else None),
                    acquired=datetime.combine(acquired, time.min, UTC) if acquired else None,
                )
                entries = st.session_state.get(HOLDINGS_KEY, {})
                if len(entries) >= 100 and (row.account, row.asset) not in entries:
                    raise FinanceError("Limit of 100 manual positions")
                st.session_state[HOLDINGS_KEY] = entries | {(base, row.account, row.asset): row}
                st.rerun()
            except (FinanceError, InvalidOperation, ValidationError):
                st.error("Invalid holding or position limit reached.")
    entries = st.session_state.get(HOLDINGS_KEY, {})
    current = [key for key in entries if key[0] == base]
    if current:
        target = st.selectbox(
            "Holding to remove",
            current,
            format_func=lambda key: f"{key[1]} / {friendly(key[2])}",
        )
        if st.button("Remove holding"):
            st.session_state[HOLDINGS_KEY] = {
                key: row for key, row in entries.items() if key != target
            }
            st.rerun()


def _valuation(holdings, cash, base, book, ledger, anchor):
    value = value_portfolio(holdings, cash, base, anchor, book)
    columns = st.columns(3)
    columns[0].metric(
        f"NAV ({base})", f"{value.nav:,.2f}" if value.nav is not None else "Unavailable"
    )
    columns[1].metric(f"Eligible subtotal ({base})", f"{value.subtotal:,.2f}")
    columns[2].metric(
        f"Realized P&L ({base})", f"{ledger.realized:,.2f}" if ledger else "Unavailable"
    )
    st.caption(
        f"Valuation anchor {value.anchor.isoformat()}. Unrealized P&L uses supplied or reconstructed basis."
    )
    st.dataframe(
        [
            {
                "Asset": friendly(row.holding.asset),
                "Canonical ID": row.holding.asset,
                "Account": row.holding.account,
                "Quantity": str(row.holding.quantity),
                "Acquired UTC": row.holding.acquired.isoformat() if row.holding.acquired else "—",
                "Mark / currency": f"{row.mark.price} {row.mark.currency}" if row.mark else "—",
                "Source": f"{row.mark.source} · {row.mark.basis} · {row.mark.origin}"
                if row.mark
                else "Cash or unavailable",
                "Mark timestamp": row.mark.timestamp.isoformat() if row.mark else "—",
                "Cost basis": f"{row.holding.basis:,.2f}" if row.holding.basis is not None else "—",
                "Value": f"{row.value:,.2f}" if row.value is not None else "Unavailable",
                "Unrealized P&L": f"{row.unrealized:,.2f}" if row.unrealized is not None else "—",
                "Allocation": f"{value.weights[index]:.2%}" if value.weights else "—",
                "Quality": row.reason or "Eligible",
            }
            for index, row in enumerate(value.positions)
        ]
    )
    if value.weights:
        allocations: dict[str, float] = {}
        for row, weight in zip(value.positions, value.weights, strict=True):
            asset = row.holding.asset
            allocations[asset] = allocations.get(asset, 0) + float(weight)
        st.plotly_chart(
            px.pie(
                names=[friendly(asset) for asset in allocations],
                values=list(allocations.values()),
                hole=0.55,
                title="Capital allocation",
            ),
            key="portfolio-allocation",
        )
    return value


def _performance(track, reference):
    st.subheader("Ledger performance")
    traces = [
        go.Scatter(
            x=track.series.grid,
            y=[float(value) for value in track.wealth[1:]],
            name="Portfolio wealth",
        )
    ]
    try:
        days, values = align({"portfolio": track.series, "benchmark": reference})
        if len(days) != len(reference.grid):
            raise FinanceError("Cumulative comparison needs every daily return in the window")
    except FinanceError as exc:
        st.info(str(exc))
    else:
        traces.append(go.Scatter(x=days, y=np.cumprod(1 + values[:, 1]), name="Benchmark wealth"))
        st.dataframe({"UTC": days, "Active daily return": values[:, 0] - values[:, 1]})
    st.plotly_chart(go.Figure(traces), key="portfolio-wealth")
    dates = (track.series.grid[0] - timedelta(days=1), *track.series.grid)
    st.plotly_chart(
        go.Figure(go.Scatter(x=dates, y=[float(item) for item in track.nav])).update_layout(
            title=f"Closing ledger NAV ({track.series.evidence.currency})"
        ),
        key="portfolio-nav",
    )
    metrics = {
        "TWR": f"{compound(track.series.values.values()):.2%}",
        "External net flows": f"{track.flows:.2f}",
    }
    for name, method in (("MWR", track.money_weighted), ("CAGR", track.growth_rate)):
        try:
            metrics[name] = f"{method():.2%}"
        except FinanceError as exc:
            metrics[name] = str(exc)
    dd = track.absolute_drawdown()
    metrics.update(
        {
            "Maximum drawdown": f"{dd.maximum:.2%}",
            "Current drawdown": f"{dd.current:.2%}",
            "Peak": str(dates[dd.peak]),
            "Trough": str(dates[dd.trough]),
            "Recovery": str(dates[dd.recovery])
            if dd.recovery is not None
            else "Unrecovered"
            if dd.maximum
            else "—",
            "Duration of maximum drawdown (days)": str(dd.duration),
            "Terminal liability": f"{dd.liability:.2f}",
        }
    )
    st.table([{"Measure": key, "Result": value} for key, value in metrics.items()])
    show_metrics(benchmark(track.series, reference))
    st.table(
        [
            {"Absolute attribution": key, "Linked contribution": f"{value:.4%}"}
            for key, value in track.contribution.items()
        ]
    )


def _laboratory(research, value, annual_rf, target, section):
    if not research:
        return
    data = universe(research)
    st.caption(
        f"{data.eligible}/{data.expected} common daily returns · {data.evidence.currency} · "
        f"{data.evidence.start} to {data.evidence.end} UTC · "
        f"Covariance condition {data.condition:.3g}."
    )
    if section == "Risk":
        st.plotly_chart(
            px.imshow(
                data.correlation,
                x=data.labels,
                y=data.labels,
                zmin=-1,
                zmax=1,
                color_continuous_scale="RdBu_r",
                title="Pearson correlation on common days",
            ),
            key="portfolio-correlation",
        )
        st.dataframe(data.covariance, column_config={})
        st.caption("Sample covariance in squared decimal daily returns")
    labels = data.labels
    current = None
    if value.weights and all(row.holding.asset in labels for row in value.positions):
        current = [
            sum(
                float(w)
                for row, w in zip(value.positions, value.weights, strict=True)
                if row.holding.asset == label
            )
            for label in labels
        ]
    mode = st.radio(
        "Scenario weights", ["Equal weight", "Current"] if current else ["Equal weight"]
    )
    weights = current if mode == "Current" else np.full(len(labels), 1 / len(labels))
    alloc = risk_allocation(data, weights)
    st.caption(
        f"Hypothetical daily volatility {alloc.volatility:.4%} · HHI {alloc.hhi:.4f} · "
        f"Effective holdings {alloc.effective_holdings:.3f}. Risk-asset weights exclude cash."
    )
    st.table(
        [
            {
                "Asset": friendly(label),
                "Weight": f"{w:.2%}",
                "Risk allocation": f"{alloc.risk_weights[i]:.2%}"
                if alloc.risk_weights is not None
                else "Unavailable",
                "Daily component vol": f"{alloc.contributions[i]:.4%}"
                if alloc.contributions is not None
                else "Unavailable",
            }
            for i, (label, w) in enumerate(zip(labels, weights, strict=True))
        ]
    )
    shock_asset = st.selectbox("Isolated shock asset", labels, format_func=friendly)
    shock = st.slider("Hypothetical price shock (%)", -100, 100, -10)
    st.caption(
        f"Portfolio shock contribution {sensitivity(float(weights[labels.index(shock_asset)]), shock / 100):+.2%}."
    )
    if section == "Optimization":
        lower = st.slider("Minimum weight per asset (%)", 0, 100, 0) / 100
        upper = st.slider("Maximum weight per asset (%)", 0, 100, 100) / 100
        results = []
        baselines = {
            f"{friendly(asset)} only": w
            for asset, w in zip(labels, np.eye(len(labels)), strict=True)
        }
        baselines["Equal weight"] = np.full(len(labels), 1 / len(labels))
        if current is not None:
            baselines["Current"] = current
        for label, w in baselines.items():
            baseline = risk_allocation(data, w)
            vol = baseline.volatility * np.sqrt(365)
            mean = float((data.returns @ w).mean() * 365)
            results.append(
                {
                    "Method": label,
                    "Expected annual return": f"{mean:.2%}",
                    "Estimated annual volatility": f"{vol:.2%}",
                    "Sharpe": f"{(mean - annual_rf) / vol:.3f}" if vol > 1e-12 else "Unavailable",
                    "HHI": f"{baseline.hhi:.4f}",
                }
            )
        for method in ("minimum variance", "maximum Sharpe", "risk parity"):
            try:
                result = optimize(
                    data, method, lower=lower, upper=upper, annual_rf=annual_rf, current=current
                )
                results.append(
                    {
                        "Method": method,
                        "Expected annual return": f"{result.expected:.2%}",
                        "Estimated annual volatility": f"{result.annual_volatility:.2%}",
                        "Sharpe": f"{result.sharpe:.3f}" if result.sharpe is not None else "—",
                        "HHI": f"{result.allocation.hhi:.4f}",
                        "Residual": f"{result.residual:.2g}",
                        "Solver status": result.solver,
                        "Turnover": f"{result.turnover:.2%}"
                        if result.turnover is not None
                        else "—",
                        **{
                            friendly(k): f"{w:.2%}"
                            for k, w in zip(labels, result.weights, strict=True)
                        },
                        **{
                            f"{friendly(k)} risk": f"{x:.2%}"
                            for k, x in zip(
                                labels,
                                result.allocation.risk_weights
                                if result.allocation.risk_weights is not None
                                else np.full(len(labels), np.nan),
                                strict=True,
                            )
                        },
                    }
                )
            except FinanceError as exc:
                results.append({"Method": method, "Unavailable": str(exc)})
        st.table(results)
        frontier = []
        for mean in (
            np.linspace(min(data.returns.mean(axis=0)), max(data.returns.mean(axis=0)), 21) * 365
        ):
            try:
                result = optimize(data, "frontier", lower=lower, upper=upper, target=float(mean))
                frontier.append(
                    {"Volatility": result.annual_volatility, "Expected return": result.expected}
                )
            except FinanceError:
                continue
        if frontier:
            st.plotly_chart(
                px.line(frontier, x="Volatility", y="Expected return", markers=True),
                key="efficient-frontier",
            )
        else:
            st.info("No feasible frontier points found for these constraints.")
        st.caption(
            "Ex-post sample means and covariance. Compare to the equal-weight or current baseline above."
        )
        if data.eligible == data.expected:
            cost = st.number_input("Hypothetical turnover cost (%)", 0.0, 10.0, 0.0) / 100
            st.plotly_chart(
                go.Figure(
                    [
                        go.Scatter(
                            x=data.dates,
                            y=simulate_path(data.returns, weights, rebalance=rebalance, cost=cost)[
                                1:
                            ],
                            name=label,
                        )
                        for label, rebalance in (
                            ("Fixed initial weights", False),
                            ("Daily rebalancing", True),
                        )
                    ]
                ),
                key="historical-scenarios",
            )
    elif section == "Monte Carlo":
        initial = st.number_input("Scenario initial value", min_value=1.0, value=10000.0)
        days = st.slider("Scenario days", 1, 365, 30)
        paths = st.slider("Simulation paths", 100, 3000, 500, 100)
        seed = st.number_input("Random seed", min_value=0, max_value=2**32 - 1, value=42)
        policy = st.selectbox("Rebalancing", ["Daily constant weights", "Buy and hold"])
        cash = st.number_input("Hypothetical daily cash contribution", min_value=0.0, value=0.0)
        shift = st.number_input("Daily mean shift (percentage points)", -5.0, 5.0, 0.0) / 100
        dispersion = st.number_input("Return dispersion multiplier", 0.1, 3.0, 1.0)
        if st.button("Run joint-return simulation"):
            result = monte_carlo(
                data,
                weights,
                initial=initial,
                days=days,
                paths=paths,
                seed=seed,
                rebalance=policy == "Daily constant weights",
                cash_per_day=cash,
                return_shift=shift,
                dispersion_scale=dispersion,
            )
            st.plotly_chart(
                go.Figure(
                    [
                        go.Scatter(y=row, name=f"{p}th percentile")
                        for p, row in zip((5, 50, 95), result.percentile_paths, strict=True)
                    ]
                ),
                key="scenario-paths",
            )
            st.plotly_chart(
                px.histogram(x=result.terminal, labels={"x": "Terminal value"}),
                key="scenario-terminal",
            )
            st.write(
                f"Median {np.median(result.terminal):,.2f}. Conditional loss frequency "
                f"{result.loss_probability:.2%} (Monte Carlo SE {result.probability_se:.2%}). "
                f"Median cash-inclusive scenario drawdown {result.median_drawdown:.2%}."
            )
            st.caption(
                "Hypothetical joint daily resampling retains contemporaneous dependence. "
                "Serial dependence and transaction costs are omitted."
            )


def show_portfolio(service=None):
    if st.get_option("server.address") not in {"localhost", "127.0.0.1", "::1"}:
        st.error("Portfolio workspace requires a local-only Streamlit server.")
        return
    st.title("Portfolio intelligence")
    st.caption("Private browser session · Phase 02 · Provider data and user inputs remain local")
    if st.button("Clear portfolio session"):
        for key in (SESSION_KEY, HOLDINGS_KEY, "private_phase02_marks"):
            st.session_state.pop(key, None)
        st.session_state[INPUT_REVISION] = st.session_state.get(INPUT_REVISION, 0) + 1
        st.rerun()
    base = st.selectbox("Portfolio currency", ["USD", "INR", "EUR", "GBP"])
    book, quotes = _configure_marks(service, base)
    if quotes and quotes.batch:
        st.markdown(f"Reference quotes provided by [CoinLore]({ATTRIBUTION}).")
    if quotes and quotes.error:
        st.warning(
            f"Latest quote acquisition: {quotes.error.value}. Cached marks must still be eligible."
        )
    anchor = datetime.now(UTC)
    method = st.radio(
        "Portfolio source", ["Manual holdings", "Transaction ledger"], horizontal=True
    )
    if method == "Transaction ledger":
        _edit_ledger(base, book)
        rows = st.session_state.get(SESSION_KEY, ())
        try:
            # Current user-supplied rates do not stand in for historical execution FX.
            ledger = reconcile(rows, base, lambda _: book)
        except FinanceError as exc:
            st.text(str(exc))
            return
        holdings, cash = ledger.holdings(), ledger.cash
    else:
        rows, ledger = (), None
        _edit_holdings(base)
        items = tuple(
            item for key, item in st.session_state.get(HOLDINGS_KEY, {}).items() if key[0] == base
        )
        holdings = tuple(item for item in items if item.asset not in FIAT)
        cash = {(item.account, item.asset): item.quantity for item in items if item.asset in FIAT}
    valuation = _valuation(holdings, cash, base, book, ledger, anchor)
    section = st.radio(
        "Research view", ["Performance", "Risk", "Optimization", "Monte Carlo"], horizontal=True
    )
    days = st.radio(
        "Daily report window",
        [30, 90, 180, 365],
        index=1,
        horizontal=True,
        format_func=lambda n: f"{n} days",
    )
    annual_rf = (
        st.number_input("Annual effective risk-free assumption (%)", -99.0, 100.0, 0.0) / 100
    )
    target = st.number_input("Daily downside target (%)", -99.0, 100.0, 0.0) / 100
    benchmark_asset = st.selectbox("Benchmark", ["bitcoin", "ethereum"], format_func=friendly)
    if not st.toggle(
        "Enable descriptive historical research",
        help="Loads observed BTC and ETH closes from the local CoinLore cache.",
    ):
        return
    if not service or base != "USD":
        st.info(
            "Historical research needs eligible observed USD histories and timestamped currency conversion."
        )
        return
    snapshots = {}
    for key in HISTORY_IDS:
        snapshot, error = service.history_snapshot(key, 365)
        if snapshot is None:
            st.info(
                f"{KNOWN_ASSETS[key][0]} history pending or unavailable ({error or 'no data'}). Retry after the provider cooldown."
            )
        else:
            snapshots[KNOWN_ASSETS[key][1]] = snapshot
    if len(snapshots) != 2:
        return
    cutoff = datetime.now(UTC)
    end = cutoff.date()
    start = end - timedelta(days=days - 1)
    try:
        research, books, evidence = historical_inputs(snapshots, start, end, cutoff)
    except FinanceError as exc:
        st.text(str(exc))
        return
    st.markdown(
        f"Historical source: [CoinLore]({ATTRIBUTION}). Descriptive backfill, evaluated {cutoff.isoformat()}."
    )
    st.caption(f"Evidence ID {evidence.snapshot[:16]} · Methodology phase-02-v1")
    st.table(
        [
            {
                "Asset": friendly(asset),
                "Eligible daily returns": f"{len(series.values)}/{len(series.grid)}",
                "Research gate": series.reason() or "Eligible",
            }
            for asset, series in research.items()
        ]
    )
    track = None
    if rows:
        try:
            if days >= 365:
                align(research)
            track = track_ledger(rows, evidence, books)
        except FinanceError as exc:
            st.text(str(exc))
    if section == "Performance":
        if track is None:
            st.info(
                "Ledger performance needs eligible opening holdings and complete flow-anchor marks. A holdings snapshot cannot reconstruct returns."
            )
        else:
            _performance(track, research[benchmark_asset])
    elif section == "Risk":
        if track is None:
            st.info(
                "Actual portfolio return risk is unavailable. Market diagnostics below use aligned observed assets."
            )
        else:
            show_metrics(
                (
                    *risk_statistics(track.series, annual_rf, target),
                    *historical_tail(track.series, Decimal("0.95"), valuation.nav),
                    *historical_tail(track.series, Decimal("0.99"), valuation.nav),
                    *benchmark(track.series, research[benchmark_asset]),
                )
            )
        for asset, series in research.items():
            st.subheader(f"{friendly(asset)} market reference risk")
            show_metrics(
                (
                    *risk_statistics(series, annual_rf, target),
                    *historical_tail(series, Decimal("0.95")),
                    *historical_tail(series, Decimal("0.99")),
                )
            )
        try:
            _laboratory(research, valuation, annual_rf, target, section)
        except FinanceError as exc:
            st.text(str(exc))
    else:
        st.caption(
            "Hypothetical research · Current holdings and simulated allocations are distinct."
        )
        try:
            _laboratory(research, valuation, annual_rf, target, section)
        except FinanceError as exc:
            st.text(str(exc))
