"""Decimal long-only reference-price accounting with explicit next-close fills."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext

from cryptorisk.intelligence.universe import valid
from cryptorisk.models import Origin
from cryptorisk.onchain.contracts import DAY, ONE, ZERO
from cryptorisk.quant.analytics import Evidence, Returns, drawdown, risk_statistics
from cryptorisk.quant.portfolio import ACCOUNTING_PRECISION

D = Decimal
STRATEGIES = (
    "Immediate",
    "Weekly staged",
    "Four staged entries",
    "Cash",
    "20-close trend",
    "Seven-day momentum",
    "Mean reversion",
    "Volatility reduction",
)


@dataclass(frozen=True)
class Costs:
    fees_bps: Decimal
    half_spread_bps: Decimal = ZERO
    slippage_bps: Decimal = ZERO
    fixed: Decimal = ZERO

    def __post_init__(self):
        if (
            not all(
                valid(x) and ZERO <= x <= 500
                for x in (
                    self.fees_bps,
                    self.half_spread_bps,
                    self.slippage_bps,
                )
            )
            or not valid(self.fixed)
            or not ZERO <= self.fixed <= 10000
        ):
            raise ValueError("Invalid explicit execution cost assumptions")

    @property
    def fraction(self):
        return (self.fees_bps + self.half_spread_bps + self.slippage_bps) / 10_000


@dataclass(frozen=True)
class Fill:
    decision: datetime
    end: datetime
    delta: Decimal
    price: Decimal
    cost: Decimal
    cash: Decimal
    units: Decimal
    revision: str


def fill(cash, units, delta, price, costs):
    if (
        not all(valid(x) for x in (cash, units, delta, price))
        or min(cash, units) < 0
        or price <= 0
        or delta == 0
    ):
        raise ValueError("Invalid unleveraged fill inputs")
    with localcontext() as ctx:
        ctx.prec = ACCOUNTING_PRECISION
        notional = delta * price
        cost = abs(notional) * costs.fraction + costs.fixed
        next_cash, next_units = cash - notional - cost, units + delta
        if min(next_cash, next_units) < 0:
            raise ValueError("Fill cannot create negative cash or short positions")
        return next_cash, next_units, cost


@dataclass(frozen=True)
class Backtest:
    strategy: str
    initial: Decimal
    nav: tuple[tuple[datetime, Decimal], ...]
    fills: tuple[Fill, ...]
    invested: int
    drawdown: Decimal
    total_cost: Decimal
    turnover: Decimal

    @property
    def terminal(self):
        return self.nav[-1][1]

    @property
    def performance(self):
        return self.terminal / self.initial - ONE


def _target(path, i, strategy):
    if strategy == "Cash":
        return ZERO
    if strategy == "Immediate":
        return ONE
    if strategy == "Weekly staged":
        return min(ONE, D(i // 7 + 1) / 12)
    if strategy == "Four staged entries":
        return min(ONE, D(i // 30 + 1) / 4)
    if i < 30:
        return ZERO
    closes = tuple(p.value for p in path[i - 30 : i + 1])
    momentum = closes[-1] / closes[-8] - ONE
    if strategy == "20-close trend":
        return D(closes[-1] > sum(closes[-20:], ZERO) / 20)
    if strategy == "Seven-day momentum":
        return D(momentum > ZERO)
    if strategy == "Mean reversion":
        return D(momentum < D("-.03"))
    if strategy == "Volatility reduction":
        from statistics import stdev

        vol = stdev(float(b / a - ONE) for a, b in zip(closes, closes[1:], strict=False)) * 365**0.5
        return D(".35") if vol >= 0.8 else ONE
    raise ValueError("Unknown reference strategy")


def simulate(prices, strategy, capital, costs):
    """Educational historical reference simulation. No executable quote or volume is inferred."""
    if (
        strategy not in STRATEGIES
        or not valid(capital, positive=True)
        or not 3 <= len(prices) <= 6500
    ):
        raise ValueError("Invalid reference simulation")
    if len(
        {(p.witness.dataset, p.witness.permission, p.witness.source) for p in prices}
    ) != 1 or any(b.end - a.end != DAY for a, b in zip(prices, prices[1:], strict=False)):
        raise ValueError("One compatible complete daily reference path is required")
    cash, units, invested = capital, ZERO, 0
    nav = [(prices[0].end, capital)]
    trades = []
    with localcontext() as ctx:
        ctx.prec = ACCOUNTING_PRECISION
        for i, (known, next_close) in enumerate(zip(prices, prices[1:], strict=False)):
            price = next_close.value
            target = _target(prices, i, strategy)
            equity = cash + units * price
            if strategy in {"Immediate", "Weekly staged", "Four staged entries"}:
                # Predetermined fractions of the initially available cash are deployed.
                prior = _target(prices, i - 1, strategy) if i else ZERO
                budget = min(cash, capital * max(ZERO, target - prior))
                requested = (budget - costs.fixed) / (price * (ONE + costs.fraction))
                delta = max(ZERO, requested)
            else:
                gap = equity * target - units * price
                if abs(gap) <= costs.fixed or (equity and abs(gap) / equity < D(".005")):
                    delta = ZERO
                elif gap > ZERO:
                    delta = max(
                        ZERO,
                        min(
                            (gap - target * costs.fixed)
                            / (price * (ONE + target * costs.fraction)),
                            (cash - costs.fixed) / (price * (ONE + costs.fraction)),
                        ),
                    )
                else:
                    # Solve target equity after conservative costs rather than ignoring cash.
                    delta = -min(
                        units,
                        (abs(gap) + target * costs.fixed)
                        / (price * (ONE - target * costs.fraction)),
                    )
                    if cash + (-delta) * price * (ONE - costs.fraction) < costs.fixed:
                        delta = ZERO
            if delta > ZERO:
                # Decimal division can round the exact cash-limited size one ulp upward.
                while (
                    cash - delta * price - ((delta * price) * costs.fraction + costs.fixed) < ZERO
                ):
                    delta = delta.next_minus()
            if delta:
                cash, units, charge = fill(cash, units, delta, price, costs)
                trades.append(
                    Fill(
                        known.end,
                        next_close.end,
                        delta,
                        price,
                        charge,
                        cash,
                        units,
                        next_close.witness.revision,
                    )
                )
            invested += int(units > ZERO)
            nav.append((next_close.end, cash + units * price))
        dd = drawdown(tuple(value for _, value in nav)).maximum
        return Backtest(
            strategy,
            capital,
            tuple(nav),
            tuple(trades),
            invested,
            dd,
            sum((f.cost for f in trades), ZERO),
            sum((abs(f.delta) * f.price for f in trades), ZERO) / capital,
        )


def deployment_cohort(prices, capital, costs, *, days=180):
    """Nonoverlapping complete paths, capital available at every episode's start."""
    if days not in {90, 180, 365}:
        raise ValueError("Unsupported deployment study horizon")
    results = []
    for start in range(0, len(prices) - days, days):
        path = prices[start : start + days + 1]
        if any(b.end - a.end != DAY for a, b in zip(path, path[1:], strict=False)):
            continue
        results.append(tuple(simulate(path, name, capital, costs) for name in STRATEGIES[:4]))
    return tuple(results)


def financial_statistics(result, currency, cutoff):
    pairs = tuple(zip(result.nav, result.nav[1:], strict=False))
    days = tuple(t.date() for _, (t, _) in pairs)
    values = {t.date(): b / a - ONE for (_, a), (t, b) in pairs if a > 0}
    evidence = Evidence(
        "Phase 10 hypothetical reference ledger",
        currency,
        days[0],
        days[-1],
        cutoff,
        "reference-ledger-v1",
        Origin.OBSERVED,
        True,
        retrospective=True,
    )
    return {
        item.name: item.value for item in risk_statistics(Returns(days, values, evidence), 0.0, 0.0)
    }
