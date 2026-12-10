from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import numpy as np
import pytest
from pydantic import ValidationError

from cryptorisk.quant.analytics import (
    Evidence,
    Returns,
    benchmark,
    cagr,
    drawdown,
    historical_tail,
    irr,
    linked_attribution,
    price_returns,
    risk_statistics,
    tail_definition,
    twr,
)
from cryptorisk.quant.ledger_csv import SAMPLE, export, preview
from cryptorisk.quant.performance import track_ledger
from cryptorisk.quant.portfolio import (
    FinanceError,
    Holding,
    Mark,
    MarkBook,
    Transaction,
    reconcile,
    value_portfolio,
)
from cryptorisk.quant.research import (
    monte_carlo,
    optimize,
    risk_allocation,
    simulate_path,
    universe,
)

AT = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)


def txn(number, kind, asset, quantity, offset=0, **kwargs):
    return Transaction(
        id=f"{number:03}",
        timestamp=AT + offset * DAY,
        account="wallet",
        kind=kind,
        asset=asset,
        quantity=D(quantity),
        **kwargs,
    )


def mark(asset, price, at=AT, currency="USD", basis="historical close"):
    return Mark(
        asset=asset,
        price=D(price),
        timestamp=at,
        currency=currency,
        basis=basis,
        origin="observed",
        source="Test fixture",
    )


def returns(values, *, omit=(), permitted=True):
    grid = tuple(date(2020, 1, 1) + index * DAY for index in range(len(values)))
    evidence = Evidence(
        "Test fixture",
        "USD",
        grid[0],
        grid[-1],
        datetime(2030, 1, 1, tzinfo=UTC),
        "synthetic-fixture",
        "synthetic",
        permitted,
    )
    return Returns(
        grid,
        {
            stamp: D(str(v))
            for i, (stamp, v) in enumerate(zip(grid, values, strict=True))
            if i not in omit
        },
        evidence,
    )


def test_fifo_fees_and_cash_conservation():
    rows = preview(SAMPLE.encode()).rows
    ledger = reconcile(rows)
    assert ledger.realized == D(25)
    assert ledger.holdings()[0].basis == D(110)
    assert ledger.holdings()[0].quantity == D(1)
    assert ledger.cash == {("synthetic", "USD"): D(915)}
    assert sum(value for _, value in ledger.flows) == 1000
    assert preview(export(rows).encode()).rows == rows


def test_partial_spanning_lots_transfer_migration_and_precision():
    rows = (
        txn(1, "deposit", "USD", "10"),
        txn(2, "buy", "bitcoin", ".000000000000000003", currency="USD", price=D(2)),
        txn(3, "buy", "bitcoin", ".000000000000000002", currency="USD", price=D(3)),
        txn(4, "sell", "bitcoin", ".000000000000000004", currency="USD", price=D(5)),
        txn(5, "transfer", "bitcoin", ".000000000000000001", destination="vault"),
    )
    ledger = reconcile(rows)
    assert ledger.realized == D("0.000000000000000011")
    assert ledger.holdings()[0].basis == D("0.000000000000000003")
    assert ledger.holdings()[0].account == "vault"
    assert len(ledger.flows) == 1
    migration = txn(6, "migration", "bitcoin", "1", target_asset="wrapped", ratio=D(2))
    original = (
        txn(1, "deposit", "USD", "10"),
        txn(2, "buy", "bitcoin", "1", currency="USD", price=D(2)),
    )
    transformed = reconcile((*original, migration)).holdings()[0]
    assert (transformed.asset, transformed.quantity, transformed.basis) == ("wrapped", 2, 2)


def test_marks_required_for_other_asset_fees():
    rows = (
        txn(1, "deposit", "USD", "100"),
        txn(2, "buy", "ethereum", "2", currency="USD", price=D(5)),
        txn(3, "buy", "bitcoin", "1", currency="USD", price=D(20), fee_asset="ethereum", fee=D(1)),
        txn(4, "fee", "ethereum", "0.5"),
    )
    with pytest.raises(FinanceError, match="mark unavailable"):
        reconcile(rows)
    ledger = reconcile(rows, marks_at=lambda _: MarkBook({"ethereum": mark("ethereum", 8)}))
    coin = {holding.asset: holding for holding in ledger.holdings()}
    assert coin["bitcoin"].basis == 28
    assert coin["ethereum"].quantity == D(".5")
    assert ledger.realized == D(".5")
    assert ledger.cash["wallet", "USD"] == 70


def test_invalid_transactions_fail_closed():
    row = txn(1, "deposit", "USD", "10")
    with pytest.raises(FinanceError, match="Duplicate"):
        reconcile((row, row))
    with pytest.raises(FinanceError, match="Conflicting"):
        reconcile((row, txn(1, "deposit", "USD", "9")))
    with pytest.raises(FinanceError, match="Insufficient"):
        reconcile((txn(1, "sell", "bitcoin", "1", currency="USD", price=D(5)),))
    with pytest.raises(FinanceError, match="Unsupported asset"):
        reconcile(
            (row, txn(2, "buy", "foo", "1", currency="USD", price=D(5))),
            asset_ids=frozenset({"bitcoin"}),
        )
    with pytest.raises(ValidationError):
        txn(2, "transfer", "bitcoin", "1")
    with pytest.raises(ValidationError):
        Transaction.model_validate({**row.model_dump(), "timestamp": "100"})
    with pytest.raises(ValidationError):
        txn(2, "buy", "bitcoin", "-1", price=D(5))
    with pytest.raises(ValidationError):
        txn(2, "migration", "bitcoin", "1", target_asset="ethereum", ratio=D(0))


def test_depeg_fx_and_ineligible_nav():
    own = (Holding(account="wallet", asset="stable", quantity=D(100), basis=D(100)),)
    marks = {"stable": mark("stable", ".8")}
    fx = {("USD", "INR"): mark("USD", 80, currency="INR", basis="FX")}
    cash = {("wallet", "USD"): D(20)}
    value = value_portfolio(own, cash, "INR", AT, MarkBook(marks, fx))
    assert value.nav == 8000
    assert value.weights == (D(".8"), D(".2"))
    assert value.positions[0].value == 6400
    assert value_portfolio(own, cash, "USD", AT + 2 * DAY, MarkBook(marks)).nav is None
    assert value_portfolio(own, cash, "INR", AT, MarkBook(marks)).nav is None
    with pytest.raises(ValidationError):
        mark("stable", 0)


def test_no_gap_bridging_or_artificial_writeoff():
    evidence = returns([0] * 4).evidence
    day = evidence.start
    marks = {day - DAY: D(100), day: D(120), day + 2 * DAY: D(200), day + 3 * DAY: D(0)}
    assert price_returns(marks, evidence).values == {day: D(".2")}
    adjusted = price_returns(marks, evidence, terminal_zero=day + 3 * DAY)
    assert adjusted.values[day + 3 * DAY] == -1
    assert adjusted.reason()


def test_flow_linking_cagr_drawdown_and_multiple_roots():
    assert twr(((D(100), D(110)), (D(160), D(144)))) == D("-.01")
    parts = linked_attribution(
        (
            (D(".10"), {"A": D(".06"), "B": D(".04")}),
            (D("-.10"), {"A": D("-.04"), "B": D("-.06")}),
        )
    )
    assert parts == {"A": D(".016"), "B": D("-.026")}
    assert cagr(D("1.21"), 2) == pytest.approx(0.1)
    result = drawdown(tuple(map(D, [100, 120, 90, 120, 110])))
    assert (result.maximum, result.peak, result.trough, result.recovery) == (D(".25"), 1, 2, 3)
    assert irr(((AT, D(-100)), (AT + 365 * DAY, D(110)))) == pytest.approx(0.1)
    with pytest.raises(FinanceError, match="multiple|Multiple"):
        irr(((AT, D(-100)), (AT + 365 * DAY, D(230)), (AT + 730 * DAY, D(-132))))
    with pytest.raises(FinanceError):
        twr(((D(100), D(0)), (D(10), D(11))))


def test_daily_ledger_reconciles_flows_and_fee_attribution():
    d = AT.date()
    evidence = Evidence(
        "Fixture", "USD", d + DAY, d + 2 * DAY, AT + 2 * DAY, "fixture", "observed", True
    )
    books = {
        d + i * DAY: MarkBook({"bitcoin": mark("bitcoin", p, AT + i * DAY)})
        for i, p in enumerate([100, 110, 99])
    }
    rows = (
        txn(1, "deposit", "USD", "100"),
        txn(2, "buy", "bitcoin", "1", currency="USD", price=D(100)),
        txn(3, "deposit", "USD", "50", 1),
        txn(4, "fee", "USD", "5", 2),
    )
    track = track_ledger(rows, evidence, books)
    assert track.nav == (D(100), D(160), D(144))
    assert track.flows == D(50)
    assert track.wealth[-1] == D(".99")
    assert track.contribution == {
        "bitcoin": D(".024375"),
        "Cash FX": D(0),
        "Fees": D("-.034375"),
        "Execution / lifecycle": D(0),
    }
    with pytest.raises(FinanceError, match="missing"):
        track_ledger(rows, evidence, {d: books[d]})


def test_risk_and_benchmark_against_closed_form():
    series = returns([-0.01, 0.03] * 15)
    sigma = (30 / 29) ** 0.5 * 0.02
    volatility, downside, sharpe, sortino, _ = risk_statistics(series, 0, 0)
    assert volatility.value == pytest.approx(sigma * 365**0.5)
    assert downside.value == pytest.approx(0.01 / 2**0.5 * 365**0.5)
    assert sharpe.value == pytest.approx(0.01 * 365**0.5 / sigma)
    assert sortino.value == pytest.approx(2**0.5 * 365**0.5)
    base = returns([-0.005, 0.015] * 15)
    beta, correlation, covariance, tracking, information = benchmark(series, base)
    assert beta.value == pytest.approx(2)
    assert correlation.value == pytest.approx(1)
    assert covariance.value == pytest.approx(30 / 29 * 0.02 * 0.01)
    assert tracking.value == pytest.approx(sigma / 2 * 365**0.5)
    assert information.value == pytest.approx(sharpe.value)
    assert risk_statistics(returns([0.01] * 30), 0, 0)[2].value is None
    assert all(m.value is None for m in benchmark(series, returns([0] * 30, omit=(0,))))


@pytest.mark.parametrize(("alpha", "minimum"), [(".95", 400), (".99", 2000)])
def test_tail_minimum_is_exact(alpha, minimum):
    for count in (minimum - 1, minimum):
        data = returns([-0.25] * 20 + [0.1] * (count - 20))
        var, es = historical_tail(data, D(alpha))
        assert (var.value, es.value) == ((None, None) if count < minimum else (D("-.1"), D(".25")))


def test_fractional_tail_and_c2():
    assert tail_definition((D("-.3"), D("-.2"), D("-.1"), D(".2")), D(".625")) == (
        D(".2"),
        D(4) / 15,
    )
    assert returns([0.01] * 365, omit=(0,)).reason()
    assert returns([0.01] * 365).reason() is None
    assert returns([0.01] * 60, omit=range(4)).reason()
    assert returns([0.01] * 60, permitted=False).reason()


def test_covariance_allocation_optimizer_and_scenarios():
    a = returns([-0.01, -0.01, 0.01, 0.01] * 10)
    b = returns([-0.02, 0.02, -0.02, 0.02] * 10)
    data = universe({"A": a, "B": b})
    assert data.covariance.diagonal() == pytest.approx([40 / 39 * 0.0001, 40 / 39 * 0.0004])
    assert data.covariance[0, 1] == pytest.approx(0)
    alloc = risk_allocation(data, [0.5, 0.5])
    assert sum(alloc.contributions) == pytest.approx(alloc.volatility)
    assert alloc.risk_weights == pytest.approx([0.2, 0.8])
    assert alloc.hhi == 0.5 and alloc.effective_holdings == 2
    assert optimize(data, "minimum variance").weights == pytest.approx([0.8, 0.2], abs=1e-5)
    assert optimize(data, "risk parity").weights == pytest.approx([2 / 3, 1 / 3], abs=1e-5)
    with pytest.raises(FinanceError, match="Infeasible"):
        optimize(data, "minimum variance", lower=0.6)
    with pytest.raises(FinanceError, match="ill-conditioned"):
        optimize(universe({"A": a, "B": a}), "minimum variance")
    settings = {"initial": 100, "days": 10, "paths": 100, "seed": 40, "rebalance": True}
    result = monte_carlo(data, [0.5, 0.5], **settings)
    assert np.array_equal(result.terminal, monte_carlo(data, [0.5, 0.5], **settings).terminal)
    assert (result.terminal > 0).all()
    matrix = np.array([[0.2, 0], [0, 0.2]])
    assert simulate_path(matrix, [0.5, 0.5], rebalance=False)[-1] == pytest.approx(1.2)
    assert simulate_path(matrix, [0.5, 0.5], rebalance=True)[-1] == pytest.approx(1.21)
    assert simulate_path(matrix, [0.5, 0.5], rebalance=True, cost=0.1)[-1] < 1.21


def test_csv_rejects_formula_duplicate_invalid_bytes_and_oversize():
    assert not preview(SAMPLE.encode()).errors
    assert "account" in preview(SAMPLE.replace("synthetic", "=SECRET()").encode()).errors[0]
    assert "SECRET" not in str(preview(SAMPLE.replace("synthetic", "=SECRET()").encode()).errors)
    rows = preview(SAMPLE.encode()).rows
    assert "duplicate" in preview(SAMPLE.encode(), rows).errors[0]
    assert preview(b"\xff").errors
    assert preview(b" " * (512 * 1024 + 1)).errors
    legacy = rows[0].model_copy(update={"account": "=2+2"})
    assert "'=2+2" in export((legacy,))


def test_private_streamlit_sessions_and_missing_marks():
    from streamlit.testing.v1 import AppTest

    script = """
from cryptorisk.quant.dashboard import show_portfolio
show_portfolio()
"""
    first = AppTest.from_string(script).run()
    second = AppTest.from_string(script).run()
    quantity = next(item for item in first.text_input if item.label == "Quantity")
    quantity.set_value("1")
    next(item for item in first.button if item.label == "Set holding").click().run()
    assert not first.exception
    assert first.metric[0].value == "Unavailable"
    assert second.run().metric[0].value == "0.00"
    assert any(
        "needs eligible observed USD" in item.value
        for item in first.toggle[0].set_value(True).run().info
    )
