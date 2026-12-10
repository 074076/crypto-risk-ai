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


@pytest.mark.parametrize(
    ("amounts", "expected"),
    [
        (("-100", "110"), 0.10),
        (("-100", "200", "-100"), 0),
        (("-100", "300", "-225"), 0.50),
        (("-1e-1000", "1.1e-1000"), 0.10),
        (("-1e1000", "1.1e1000"), 0.10),
        (("-100", "1000000000"), 9_999_999),
        (("-100", ".000001"), -0.99999999),
    ],
)
def test_review_irr_independent_roots(amounts, expected):
    flows = tuple((AT + 365 * index * DAY, D(amount)) for index, amount in enumerate(amounts))
    assert irr(flows) == pytest.approx(expected, rel=1e-11, abs=1e-14)


@pytest.mark.parametrize(
    ("amounts", "error"),
    [
        (("-100", "-20"), "one sign"),
        (("-100", "200", "-100.000000000001"), "No resolved"),
        (("-100", "200", "-100.00000000000000000000000000001"), "Ambiguous"),
        (("-100", "1000000000000"), "search domain"),
        (("-100", ".0000000001"), "search domain"),
    ],
)
def test_review_irr_suppresses_invalid_or_unresolved_rates(amounts, error):
    flows = tuple((AT + 365 * index * DAY, D(amount)) for index, amount in enumerate(amounts))
    with pytest.raises(FinanceError, match=error):
        irr(flows)


def test_review_same_instant_irr_offsets_are_aggregated():
    flows = ((AT + 365 * DAY, D(220)), (AT, D(-100)), (AT + 365 * DAY, D(-110)))
    assert irr(flows) == pytest.approx(0.1)
    with pytest.raises(FinanceError, match="netting"):
        irr(((AT, D(100)), (AT, D(-100))))


def test_review_fifo_fractional_basis_conserves_final_residual_and_multiple_accounts():
    from decimal import localcontext

    cash = "999999999999.123456789123456789"
    rows = [
        txn(1, "deposit", "USD", cash),
        txn(2, "buy", "bitcoin", "7", currency="USD", price=D("0.142857142857142857")),
        txn(3, "transfer", "bitcoin", "3", destination="vault"),
    ]
    for index in range(4, 8):
        rows.append(txn(index, "sell", "bitcoin", "1", currency="USD", price=D("1")))
    partial = reconcile(tuple(rows))
    with localcontext() as context:
        context.prec = 192
        amount = D("0.999999999999999999")
        assert partial.holdings()[0].account == "vault"
        assert partial.holdings()[0].quantity == 3
        assert partial.holdings()[0].basis + (4 - partial.realized) == amount
        assert partial.cash["wallet", "USD"] == D(cash) + 4 - amount
    rows.extend(
        [
            txn(8, "buy", "ethereum", ".000000000000000001", currency="USD", price=D("1")),
            txn(
                9,
                "migration",
                "ethereum",
                ".000000000000000001",
                target_asset="successor",
                ratio=D(".000000000000000002"),
            ),
        ]
    )
    ledger = reconcile(tuple(rows))
    assert next(h for h in ledger.holdings() if h.asset == "successor").quantity == D("2e-36")


def test_review_repeating_fifo_split_keeps_all_input_basis():
    rows = [
        txn(1, "deposit", "USD", "2"),
        txn(2, "buy", "bitcoin", "3", currency="USD", price=D(".333333333333333333")),
        txn(3, "migration", "bitcoin", "3", target_asset="replacement", ratio=D(7)),
    ]
    rows.extend(
        txn(i, "sell", "replacement", "1", currency="USD", price=D(1)) for i in range(4, 25)
    )
    ledger = reconcile(tuple(rows))
    assert ledger.realized == D("20.000000000000000001")
    assert ledger.cash["wallet", "USD"] == D("22.000000000000000001")
    assert not ledger.holdings()


def test_review_settlement_and_same_asset_fees_reconcile():
    rows = (
        txn(1, "deposit", "USD", "100"),
        txn(
            2, "buy", "bitcoin", "2", currency="USD", price=D(10), fee_asset="bitcoin", fee=D(".5")
        ),
        txn(
            3, "sell", "bitcoin", "1", currency="USD", price=D(18), fee_asset="bitcoin", fee=D(".5")
        ),
    )
    ledger = reconcile(rows)
    assert ledger.cash["wallet", "USD"] == 98
    assert ledger.realized == -2
    assert ledger.holdings() == ()
    assert ledger.fee_effects["002"].amount == 5
    assert ledger.fee_effects["002"].capitalized
    assert ledger.fee_effects["003"].amount == 9
    assert ledger.fee_effects["003"].disposal_pnl == pytest.approx(D(7) / 3)


def test_review_third_asset_fee_network_cost_mark_and_economic_pnl():
    rows = (
        txn(1, "deposit", "USD", "100"),
        txn(2, "buy", "ethereum", "2", currency="USD", price=D(5)),
        txn(3, "buy", "bitcoin", "1", currency="USD", price=D(20), fee_asset="ethereum", fee=D(1)),
        txn(4, "transfer", "bitcoin", "1", destination="vault"),
        txn(5, "fee", "ethereum", ".5"),
        txn(6, "sell", "ethereum", ".5", currency="USD", price=D(10), fee_asset="USD", fee=D(1)),
    )
    book = MarkBook({"ethereum": mark("ethereum", 8), "bitcoin": mark("bitcoin", 20)})
    ledger = reconcile(rows, marks_at=lambda _: book)
    valuation = value_portfolio(ledger.holdings(), ledger.cash, "USD", AT, book)
    assert valuation.nav == 94
    assert ledger.realized == 2
    assert sum(p.unrealized or D(0) for p in valuation.positions) == -8
    assert ledger.fee_effects["003"].amount == 8
    assert ledger.fee_effects["003"].disposal_pnl == 3
    assert ledger.fee_effects["005"].amount == 4
    assert ledger.fee_effects["005"].disposal_pnl == D("1.5")
    assert ledger.fee_effects["006"].amount == 1


def test_review_dated_fx_uses_exact_instant_and_preserves_currency_conservation():
    from cryptorisk.quant.dashboard import _transaction_book, parse_dated_marks

    dated = parse_dated_marks("2026-01-01T00:00:00Z,USD,INR,80", AT + DAY)

    def resolver(stamp):
        return _transaction_book(stamp, {}, dated)

    rows = (
        txn(1, "deposit", "USD", "100"),
        txn(2, "buy", "bitcoin", "2", currency="USD", price=D(10)),
    )
    ledger = reconcile(rows, "INR", resolver)
    assert ledger.flows[0][1] == 8000
    assert ledger.holdings()[0].basis == 1600
    assert ledger.cash["wallet", "USD"] == 80
    newer = MarkBook(
        {"bitcoin": mark("bitcoin", 12, AT + DAY)},
        {("USD", "INR"): mark("USD", 85, AT + DAY, currency="INR", basis="FX")},
    )
    valuation = value_portfolio(ledger.holdings(), ledger.cash, "INR", AT + DAY, newer)
    assert valuation.nav == 8840
    assert valuation.positions[0].unrealized == 440
    with pytest.raises(FinanceError, match="FX is unavailable"):
        reconcile((txn(1, "deposit", "USD", "100", 1),), "INR", resolver)
    with pytest.raises(FinanceError, match="Ineligible"):
        parse_dated_marks("2026-01-03T00:00:00Z,USD,INR,80", AT)


def _ledger_window(prices):
    d = AT.date()
    end = d + (len(prices) - 1) * DAY
    evidence = Evidence(
        "Fixture", "USD", d + DAY, end, AT + (len(prices) - 1) * DAY, "fixture", "observed", True
    )
    books = {
        d + i * DAY: MarkBook({"bitcoin": mark("bitcoin", price, AT + i * DAY)})
        for i, price in enumerate(prices)
    }
    return evidence, books


def test_review_prior_opening_and_cashflow_boundary_order():
    evidence, books = _ledger_window([10, 12, 12])
    rows = (
        txn(1, "deposit", "USD", "100", -2),
        txn(2, "buy", "bitcoin", "10", -2, currency="USD", price=D(10)),
        txn(3, "deposit", "USD", "30", 1),
        txn(4, "deposit", "USD", "20", 1),
        txn(5, "buy", "bitcoin", "2", 1, currency="USD", price=D(12), fee_asset="USD", fee=D(1)),
        txn(6, "transfer", "bitcoin", "2", 1, destination="vault"),
        txn(7, "sell", "bitcoin", "1", 2, currency="USD", price=D(12), fee_asset="USD", fee=D(2)),
        txn(8, "withdrawal", "USD", "25", 2),
        txn(9, "withdrawal", "USD", "10", 2),
    )
    result = track_ledger(tuple(reversed(rows)), evidence, books)
    assert result.nav == (D(100), D(169), D(132))
    assert result.flows == 15
    assert float(result.wealth[-1]) == pytest.approx(1.2 * 167 / 170)
    assert float(sum(result.fee_attribution.values())) == pytest.approx(1.2 * 167 / 170 - 1)
    assert result.fee_attribution["Acquisition fees"] < 0
    assert result.fee_attribution["Disposal fees"] < 0
    with pytest.raises(FinanceError, match="opening"):
        track_ledger(rows, evidence, {k: v for k, v in books.items() if k != AT.date()})
    with pytest.raises(FinanceError, match="missing"):
        track_ledger(rows, evidence, {k: v for k, v in books.items() if k != evidence.end})


def test_review_closure_preserves_return_and_depletion_does_not():
    evidence, books = _ledger_window([100, 110, 120])
    opening = (
        txn(1, "deposit", "USD", "100"),
        txn(2, "buy", "bitcoin", "1", currency="USD", price=D(100)),
    )
    sale = txn(3, "sell", "bitcoin", "1", 1, currency="USD", price=D(110))
    withdrawal = txn(4, "withdrawal", "USD", "110", 1)
    result = track_ledger((*opening, sale, withdrawal), evidence, books)
    assert result.end_reason == "Full withdrawal"
    assert result.nav == (100, 0)
    assert result.wealth[-1] == D("1.1")
    last = AT + DAY
    books[last.date()].marks["bitcoin"] = mark("bitcoin", 110, last).model_copy(
        update={"price": D(0), "failure_evidence": "Terminal fixture"}
    )
    loss = track_ledger(opening, evidence, books)
    assert loss.end_reason == "Investment depletion"
    assert loss.wealth[-1] == 0


@pytest.mark.parametrize(
    ("means", "amplitude", "bounds", "expected"),
    [
        ((0.01, 0.01), (0.01, 0.02), (0.0, 1.0), [0.8, 0.2]),
        ((-0.01, -0.01), (0.01, 0.01), (0.0, 1.0), None),
        ((-0.01, -0.01), (0.01, 0.01), (0.2, 0.8), None),
        ((0.01, -0.01), (0.01, 0.01), (0.0, 1.0), [1.0, 0.0]),
    ],
)
def test_review_sharpe_analytical_competitors(means, amplitude, bounds, expected):
    a, b = means
    s, t = amplitude
    data = universe(
        {
            "A": returns([a - s, a - s, a + s, a + s] * 10),
            "B": returns([b - t, b + t, b - t, b + t] * 10),
        }
    )
    lower, upper = bounds
    result = optimize(data, "maximum Sharpe", lower=lower, upper=upper)
    if expected:
        assert result.weights == pytest.approx(expected)
    else:
        assert max(result.weights) == pytest.approx(upper)
    feasible = np.linspace(lower, upper, 501)
    for x in feasible:
        w = np.array([x, 1 - x])
        competitor = (data.returns @ w).mean() / (data.returns @ w).std(ddof=1) * np.sqrt(365)
        assert result.sharpe >= competitor - 1e-10


def test_review_frontier_only_nondominated_and_actual_bound_range():
    from cryptorisk.quant.research import efficient_frontier

    data = universe(
        {
            "A": returns([-0.01, -0.01, 0.01, 0.01] * 10),
            "B": returns([-0.01, 0.03, -0.01, 0.03] * 10),
        }
    )
    frontier = efficient_frontier(data, lower=0.1, upper=0.9)
    assert frontier.target_range == pytest.approx((0.365, 3.285))
    assert frontier.minimum_variance.weights == pytest.approx([0.8, 0.2])
    assert frontier.efficient
    assert len(frontier.opportunity) > len(frontier.efficient)
    assert all(
        point.expected >= frontier.minimum_variance.expected - 1e-10 for point in frontier.efficient
    )
    for point in frontier.efficient:
        assert point.weights.sum() == pytest.approx(1)
        assert point.residual < 1e-7
        assert not any(
            other.expected > point.expected + 1e-10
            and other.annual_volatility <= point.annual_volatility + 1e-12
            for other in frontier.opportunity
        )
    with pytest.raises(FinanceError, match="feasible interval"):
        optimize(data, "frontier", lower=0.1, upper=0.9, target=0)


@pytest.mark.parametrize("correlation", [-0.95, 0.95])
def test_review_risk_parity_correlation_bounds_and_signed_components(correlation):
    a = np.array([-1.0, -1.0, 1.0, 1.0] * 10)
    z = np.array([-1.0, 1.0, -1.0, 1.0] * 10)
    b = correlation * a + np.sqrt(1 - correlation**2) * z
    data = universe({"A": returns(a * 0.01), "B": returns(b * 0.02)})
    result = optimize(data, "risk parity")
    assert result.weights == pytest.approx([2 / 3, 1 / 3], abs=1e-5)
    assert result.risk_budget_residual < 1e-4
    with pytest.raises(FinanceError, match="risk budget"):
        optimize(data, "risk parity", lower=0.45, upper=0.55)
    if correlation < 0:
        assert risk_allocation(data, [0.1, 0.9]).contributions[0] < 0


def test_review_numerical_and_provenance_boundaries():
    value = returns([D("1e200")] * 30)
    assert all(metric.value is None for metric in risk_statistics(value, 0, 0))
    assert benchmark(value, value)[0].value is None
    constant = returns([0.01] * 30)
    metrics = risk_statistics(constant, 0, 0)
    assert metrics[0].value == pytest.approx(0)
    assert metrics[2].value is None
    with pytest.raises(FinanceError, match="Constant|constant|Singular"):
        optimize(universe({"A": constant}), "maximum Sharpe")


def test_review_tail_independent_original_example():
    var, es = tail_definition(tuple(map(D, [".03", "0", "-.02", "-.07"])), D(".625"))
    assert var == D(".02")
    assert es == D(".08") / D("1.5")


def test_review_cash_inclusive_exposure_and_unsupported_assets():
    from cryptorisk.quant.research import current_exposure

    data = universe(
        {
            "bitcoin": returns([-0.01, -0.01, 0.01, 0.01] * 10),
            "ethereum": returns([-0.02, 0.02, -0.02, 0.02] * 10),
        }
    )
    book = MarkBook({asset: mark(asset, 100) for asset in (*data.labels, "other")})
    own = tuple(Holding(account="wallet", asset=asset, quantity=1) for asset in data.labels)
    value = value_portfolio(own, {("wallet", "USD"): D(800)}, "USD", AT, book)
    weights, cash, reason = current_exposure(data, value)
    assert weights == pytest.approx([0.5, 0.5])
    assert cash == pytest.approx(0.8)
    assert reason is None
    assert risk_allocation(data, weights).volatility * (1 - cash) == pytest.approx(
        np.sqrt(40 / 39 * (0.001**2 + 0.002**2))
    )
    unsupported = value_portfolio(
        (*own, Holding(account="wallet", asset="other", quantity=1)), {}, "USD", AT, book
    )
    assert "every risky holding" in current_exposure(data, unsupported)[2]
    book.fx[("EUR", "USD")] = mark("EUR", 1, basis="FX")
    foreign = value_portfolio(own, {("wallet", "EUR"): D(800)}, "USD", AT, book)
    assert "FX history" in current_exposure(data, foreign)[2]


@pytest.mark.parametrize("rebalance", [False, True])
def test_review_simulation_declines_despite_account_growth(rebalance):
    data = universe({"A": returns([-0.1] * 30), "B": returns([-0.1] * 30)})
    settings = dict(initial=100, days=2, paths=100, seed=25, rebalance=rebalance)
    with_cash = monte_carlo(data, [0.5, 0.5], cash_per_day=1000, **settings)
    assert np.median(with_cash.terminal) == pytest.approx(1981)
    assert with_cash.median_drawdown == 0
    assert with_cash.median_investment_drawdown == pytest.approx(0.19)
    assert with_cash.loss_probability == 1
    no_cash = monte_carlo(data, [0.5, 0.5], **settings)
    assert no_cash.median_drawdown == pytest.approx(no_cash.median_investment_drawdown)
    with pytest.raises(FinanceError, match="oversized"):
        monte_carlo(data, [0.5, 0.5], **(settings | {"paths": 3001}))
    with pytest.raises(FinanceError, match="worse"):
        monte_carlo(data, [0.5, 0.5], return_shift=-2, **settings)
    with pytest.raises(FinanceError, match="nonfinite"):
        monte_carlo(data, [0.5, 0.5], return_shift=10, **(settings | {"initial": 1e308}))


def test_review_csv_malformed_and_atomic_failure_does_not_change_ledger():
    import streamlit as st

    from cryptorisk.quant.dashboard import SESSION_KEY, _append

    assert preview(b'id,timestamp,kind,account,asset,quantity\n"unterminated').errors
    assert preview(SAMPLE.replace("1000", "NaN").encode()).errors
    rows = preview(SAMPLE.encode()).rows
    assert "conflicting" in preview(SAMPLE.replace("1000", "9000").encode(), rows).errors[0]
    prior = (txn(1, "deposit", "USD", "100"),)
    st.session_state[SESSION_KEY] = prior
    try:
        with pytest.raises(FinanceError, match="Insufficient"):
            _append(
                (txn(2, "buy", "bitcoin", "10", currency="USD", price=D(100)),),
                "USD",
                lambda _: MarkBook({}),
                frozenset({"bitcoin"}),
            )
        assert st.session_state[SESSION_KEY] == prior
        future = prior[0].model_copy(
            update={"id": "002", "timestamp": datetime(2190, 1, 1, tzinfo=UTC)}
        )
        with pytest.raises(FinanceError, match="Future"):
            _append((future,), "USD", lambda _: MarkBook({}), frozenset({"bitcoin"}))
    finally:
        del st.session_state[SESSION_KEY]
    with pytest.raises(FinanceError, match="Unsupported base"):
        reconcile((), "USDT")


def test_review_near_singular_covariance_is_refused_before_solving():
    base = np.array([-1.0, -1.0, 1.0, 1.0] * 10) * 0.01
    independent = np.array([-1.0, 1.0, -1.0, 1.0] * 10) * 0.0000001
    data = universe({"A": returns(base), "B": returns(base + independent)})
    assert 1e8 < data.condition < np.inf
    for method in ("maximum Sharpe", "minimum variance", "risk parity"):
        with pytest.raises(FinanceError, match="ill-conditioned"):
            optimize(data, method)


def test_review_assumed_and_observed_benchmark_origins_preserve_permission_gate():
    from dataclasses import replace

    source = returns([-0.01, 0.03] * 15)
    observed = replace(source, evidence=replace(source.evidence, origin="observed"))
    hypothetical = replace(source, evidence=replace(source.evidence, origin="hypothetical"))
    with pytest.raises(FinanceError, match="origin"):
        universe({"actual": observed, "scenario": hypothetical})
    beta = benchmark(hypothetical, observed)[0]
    assert beta.value == pytest.approx(1)
    assert beta.evidence.origin == "hypothetical"
    unapproved = replace(observed, evidence=replace(observed.evidence, permitted=False))
    result = benchmark(hypothetical, unapproved)[0]
    assert result.value is None
    assert "not approved" in result.reason
