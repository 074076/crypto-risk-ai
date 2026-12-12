"""Frozen valuation stress with disjoint market, execution and custody effects."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, localcontext
from typing import Literal

import numpy as np

from cryptorisk.quant.portfolio import ACCOUNTING_PRECISION, FIAT, ONE, ZERO, MarkBook, Valuation


def amount(value: Decimal, minimum: Decimal, maximum: Decimal) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or not minimum <= value <= maximum:
        raise ValueError("Finite Decimal stress assumption outside its permitted range")
    return value


@dataclass(frozen=True)
class Custody:
    affected_fraction: Decimal
    recovery: Decimal
    delay_days: int
    restricted: bool = False

    def __post_init__(self):
        amount(self.affected_fraction, ZERO, ONE)
        amount(self.recovery, ZERO, ONE)
        if type(self.delay_days) is not int or not 0 <= self.delay_days <= 36500:
            raise ValueError("Supply a bounded recovery delay")


@dataclass(frozen=True)
class Shock:
    asset: str
    shocks: tuple[Decimal, ...] = ()
    execution_cost: Decimal = ZERO
    target_price: Decimal | None = None
    target_currency: str | None = None

    def __post_init__(self):
        if not self.asset or len(self.shocks) > 20:
            raise ValueError("Supply an exact asset identity and bounded factors")
        for change in self.shocks:
            amount(change, -ONE, Decimal(10))
        amount(self.execution_cost, ZERO, ONE)
        if (self.target_price is None) != (self.target_currency is None) or (
            self.target_currency is not None and self.target_currency not in FIAT
        ):
            raise ValueError("An absolute price requires an explicit supported target currency")
        if self.target_price is not None:
            amount(self.target_price, ZERO, Decimal("1e18"))
            if self.shocks:
                raise ValueError("Choose an absolute depeg mark or sequential price shocks")


@dataclass(frozen=True)
class Row:
    asset: str
    account: str
    initial: Decimal | None
    final: Decimal | None
    market_loss: Decimal | None = None
    execution_loss: Decimal | None = None
    custody_loss: Decimal | None = None
    delayed_recovery: Decimal | None = None
    delay_days: int = 0
    reason: str | None = None

    @property
    def accessible_value(self):
        if self.final is None:
            return None
        with localcontext() as context:
            context.prec = ACCOUNTING_PRECISION
            return self.final - self.delayed_recovery


@dataclass(frozen=True)
class Stress:
    currency: str
    anchor: str
    mode: Literal["Hypothetical stress", "Current holdings under historical shocks"]
    rows: tuple[Row, ...]
    initial: Decimal | None
    final: Decimal | None
    loss: Decimal | None
    loss_fraction: Decimal | None
    covered_value: Decimal
    unmapped_value: Decimal
    missing_marks: int


def stress(
    valuation: Valuation,
    shocks: tuple[Shock, ...],
    custody: dict[str, Custody] | None = None,
    *,
    historical=False,
) -> Stress:
    """Apply asset price, custody impairment and execution on the remaining value, in that order."""
    custody = custody or {}
    if valuation.anchor.utcoffset() is None or valuation.currency not in FIAT:
        raise ValueError("A frozen eligible base-currency valuation is required")
    fx = {(m.asset, m.currency): m for m in valuation.fx_witnesses}
    if len(fx) != len(valuation.fx_witnesses) or not (
        timedelta() < valuation.mark_max_age <= timedelta(hours=30)
    ):
        raise ValueError("Invalid frozen mark age or duplicate FX witnesses")
    book = MarkBook({}, fx, max_age=valuation.mark_max_age)
    bases = {
        (p.mark.basis, p.mark.origin)
        for p in valuation.positions
        if p.value is not None and p.mark is not None
    }
    if len(bases) > 1:
        raise ValueError("Frozen marks have inconsistent price bases or data origins")
    by_asset = {s.asset: s for s in shocks}
    positions = [(p.holding.account, p.holding.asset) for p in valuation.positions]
    if (
        not 0 < len(positions) <= 500
        or len(set(positions)) != len(positions)
        or len(by_asset) != len(shocks)
        or not by_asset.keys() <= {asset for _, asset in positions}
        or not custody.keys() <= {account for account, _ in positions}
    ):
        raise ValueError("Repeated, unmapped or excessive exposure assumptions")
    if historical and (
        custody or any(shock.target_price is not None or shock.execution_cost for shock in shocks)
    ):
        raise ValueError("Historical replay accepts only verified historical price shocks")
    rows = []
    unknown = 0
    with localcontext() as context:
        context.prec = ACCOUNTING_PRECISION
        subtotal = sum(
            (
                amount(p.value, ZERO, Decimal("1e30"))
                for p in valuation.positions
                if p.value is not None
            ),
            ZERO,
        )
        nav = None if any(p.value is None for p in valuation.positions) else subtotal
        if subtotal != valuation.subtotal or valuation.nav != nav:
            raise ValueError("Frozen valuation does not reconcile")
        for p in valuation.positions:
            asset, account, value = p.holding.asset, p.holding.account, p.value
            rule = by_asset.get(asset)
            quantity = amount(p.holding.quantity, ZERO, Decimal("1e30"))
            if quantity == ZERO or (p.holding.acquired and p.holding.acquired > valuation.anchor):
                raise ValueError("Frozen holding quantity or acquisition is ineligible")
            if value is None:
                unknown += 1
                rows.append(Row(asset, account, None, None, reason=p.reason or "Missing mark/FX"))
                continue
            if asset in FIAT:
                if p.mark is not None:
                    raise ValueError("Frozen cash requires its currency and eligible FX")
                initial = quantity * book.rate(asset, valuation.currency, valuation.anchor)
            else:
                mark = p.mark
                if (
                    mark is None
                    or mark.asset != asset
                    or mark.currency not in FIAT
                    or mark.basis in {"FX", "historical close"}
                    or not book.valid(mark, valuation.anchor)
                ):
                    raise ValueError("A noncash exposure requires an eligible matching spot mark")
                initial = quantity * (
                    mark.price * book.rate(mark.currency, valuation.currency, valuation.anchor)
                )
            if value != initial:
                raise ValueError(
                    "Frozen position value does not reconcile to its quantity, mark and FX"
                )
            if asset in FIAT and rule:
                raise ValueError(
                    "Cash remains unchanged under market shocks. Model currency changes separately."
                )
            if historical and rule is None and asset not in FIAT:
                rows.append(Row(asset, account, value, None, reason="No exact historical mapping"))
                continue
            shocked = value
            if rule:
                if rule.target_price is not None:
                    rate = book.rate(rule.target_currency, valuation.currency, valuation.anchor)
                    shocked = quantity * (rule.target_price * rate)
                else:
                    for change in rule.shocks:
                        shocked *= ONE + change
            claim = custody.get(account)
            affected = shocked * claim.affected_fraction if claim else ZERO
            recovered = affected * claim.recovery if claim else ZERO
            executable = shocked - affected
            # Covered but pending recoveries are marked economic claims, never executable cash.
            # An unrestricted same-day recoverable portion can incur the same exit cost.
            cost_base = executable + (
                recovered if claim and not claim.restricted and claim.delay_days == 0 else ZERO
            )
            execution = cost_base * rule.execution_cost if rule else ZERO
            final = executable + recovered - execution
            rows.append(
                Row(
                    asset,
                    account,
                    value,
                    final,
                    value - shocked,
                    execution,
                    affected - recovered,
                    recovered if claim and (claim.delay_days or claim.restricted) else ZERO,
                    claim.delay_days if claim else 0,
                )
            )
        covered = sum((r.initial for r in rows if r.final is not None), ZERO)
        unmapped = sum((r.initial for r in rows if r.final is None and r.initial is not None), ZERO)
        total = (
            None
            if unknown or any(r.final is None for r in rows)
            else sum((r.final for r in rows), ZERO)
        )
        loss = valuation.nav - total if valuation.nav is not None and total is not None else None
        if loss is not None and loss != sum(
            (r.market_loss + r.execution_loss + r.custody_loss for r in rows), ZERO
        ):
            raise ArithmeticError("Stress attribution failed reconciliation")
        return Stress(
            valuation.currency,
            valuation.anchor.isoformat(),
            "Current holdings under historical shocks" if historical else "Hypothetical stress",
            tuple(rows),
            valuation.nav,
            total,
            loss,
            loss / valuation.nav if loss is not None and valuation.nav else None,
            covered,
            unmapped,
            unknown,
        )


def duration_loss(value: Decimal, modified_duration: Decimal, basis_points: Decimal) -> Decimal:
    """Approximate loss of the stated bond, excluding convexity and other valuation effects."""
    return (
        amount(value, ZERO, Decimal("1e30"))
        * amount(modified_duration, ZERO, Decimal(50))
        * amount(basis_points, Decimal(-2000), Decimal(2000))
        / Decimal(10000)
    )


def linear_equity(
    collateral: Decimal,
    quantity: Decimal,
    price: Decimal,
    multiplier: Decimal,
    price_change: Decimal,
    funding_cost: Decimal,
    collateral_loss: Decimal,
    *,
    verified_linear: bool,
) -> tuple[Decimal, Decimal]:
    amount(multiplier, ZERO, Decimal("1e15"))
    amount(price, ZERO, Decimal("1e15"))
    amount(quantity, Decimal("-1e15"), Decimal("1e15"))
    if not verified_linear or multiplier == ZERO or price == ZERO or not quantity:
        raise ValueError("Verified signed linear contract quantity, multiplier and price required")
    notional = (
        amount(quantity, Decimal("-1e15"), Decimal("1e15"))
        * amount(price, ZERO, Decimal("1e15"))
        * amount(multiplier, ZERO, Decimal("1e15"))
    )
    return notional, (
        amount(collateral, ZERO, Decimal("1e30")) * (ONE - amount(collateral_loss, ZERO, ONE))
        + notional * amount(price_change, -ONE, Decimal(10))
        - amount(funding_cost, ZERO, Decimal("1e30"))
    )


def stressed_volatility(weights, volatilities, correlations) -> float:
    """Long-only annual volatility, validating correlation and implied covariance."""
    n = len(weights)
    if not 1 <= n <= 50 or len(volatilities) != n or len(correlations) != n:
        raise ValueError("A bounded square correlation matrix must match the asset list")
    if any(len(row) != n for row in correlations):
        raise ValueError("Correlation shape differs from the asset list")
    w, v, c = (np.asarray(values, dtype=float) for values in (weights, volatilities, correlations))
    if (
        not all(np.isfinite(x).all() for x in (w, v, c))
        or min(w) < 0
        or not np.isclose(sum(w), 1, atol=1e-12, rtol=0)
        or min(v) < 0
        or max(v) > 10
        or np.any(np.abs(c) > 1)
        or not np.array_equal(np.diag(c), np.ones(n))
        or not np.array_equal(c, c.T)
    ):
        raise ValueError("Incompatible weights, volatilities or correlation coefficients")
    if np.linalg.eigvalsh(c)[0] < -1e-10:
        raise ValueError("Correlation matrix is not positive semidefinite")
    exposure = w * v
    variance = float(exposure @ c @ exposure)
    if variance < -1e-10:
        raise ValueError("Implied portfolio variance is invalid")
    return max(variance, 0) ** 0.5
