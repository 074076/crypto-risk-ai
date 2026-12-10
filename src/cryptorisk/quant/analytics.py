"""Eligibility, performance and risk calculations for timestamp-aligned inputs."""

import math
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Literal

import numpy as np
from scipy.optimize import brentq

from cryptorisk.quant.portfolio import FinanceError

METHODOLOGY = "phase-02-v1"
MIN_SAMPLE = 30
EPS = 1e-12
DAY = timedelta(days=1)
Origin = Literal["observed", "hypothetical", "synthetic"]


@dataclass(frozen=True)
class Evidence:
    source: str
    currency: str
    start: date
    end: date
    cutoff: datetime
    snapshot: str
    origin: Origin
    permitted: bool
    frequency: str = "daily UTC"


@dataclass(frozen=True)
class Metric:
    name: str
    value: float | Decimal | None
    unit: str
    evidence: Evidence
    expected: int
    eligible: int
    reason: str | None = None
    assumptions: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    methodology: str = METHODOLOGY

    @property
    def coverage(self) -> float:
        return self.eligible / self.expected if self.expected else 0.0


@dataclass(frozen=True)
class Returns:
    grid: tuple[date, ...]
    values: dict[date, Decimal]
    evidence: Evidence

    def __post_init__(self):
        if (
            not self.grid
            or any(b - a != DAY for a, b in zip(self.grid, self.grid[1:], strict=False))
            or self.evidence.frequency != "daily UTC"
            or self.evidence.cutoff.utcoffset() is None
            or self.grid[-1] > self.evidence.cutoff.astimezone(UTC).date()
            or self.evidence.start != self.grid[0]
            or self.evidence.end != self.grid[-1]
            or not self.values.keys() <= set(self.grid)
            or any(not value.is_finite() or value < -1 for value in self.values.values())
        ):
            raise FinanceError(
                "Returns require finite long-only values on a declared daily UTC grid"
            )

    def reason(self, minimum: int = MIN_SAMPLE) -> str | None:
        if not self.evidence.permitted:
            return "Data use for research is not approved."
        if len(self.values) < max(minimum, 365 if len(self.grid) >= 365 else minimum):
            return "Insufficient eligible returns for this window."
        if len(self.values) * 100 < 95 * len(self.grid):
            return "Daily return coverage is below 95%."
        return None

    def metric(self, name, value, unit="ratio", reason=None, assumptions=(), warnings=()) -> Metric:
        return Metric(
            name,
            value,
            unit,
            self.evidence,
            len(self.grid),
            len(self.values),
            reason,
            assumptions,
            warnings,
        )


def price_returns(
    marks: dict[date, Decimal],
    evidence: Evidence,
    *,
    terminal_zero: date | None = None,
) -> Returns:
    """The evidence window describes return dates; a prior close is needed."""
    days = (evidence.end - evidence.start).days + 1
    if not 1 <= days <= 10_000:
        raise FinanceError("Invalid return window")
    grid = tuple(evidence.start + index * DAY for index in range(days))
    values = {}
    for end in grid:
        if terminal_zero is not None and end > terminal_zero:
            continue
        start_value = marks.get(end - DAY)
        end_value = marks.get(end)
        if start_value is None or end_value is None:
            continue
        if not start_value.is_finite() or not end_value.is_finite() or start_value <= 0:
            continue
        if end_value > 0:
            growth = end_value / start_value
            values[end] = growth - 1
        elif end_value == 0 and end == terminal_zero:
            values[end] = Decimal(-1)
    return Returns(grid, values, evidence)


def log_price_returns(marks: dict[date, Decimal], evidence: Evidence) -> dict[date, Decimal]:
    simple = price_returns(marks, evidence)
    return {stamp: (marks[stamp] / marks[stamp - DAY]).ln() for stamp in simple.values}


def compound(values) -> Decimal:
    result = Decimal(1)
    for value in values:
        if not value.is_finite() or value < -1 or result == 0:
            raise FinanceError("Invalid return or return after insolvency")
        result *= 1 + value
    return result - 1


def twr(periods: tuple[tuple[Decimal, Decimal], ...]) -> Decimal:
    if not periods or any(
        not a.is_finite() or not b.is_finite() or a <= 0 or b < 0 for a, b in periods
    ):
        raise FinanceError("TWR needs eligible positive opening and nonnegative closing valuations")
    return compound(tuple(b / a - 1 for a, b in periods))


def cagr(growth: Decimal, years: float) -> float:
    if not growth.is_finite() or growth <= 0 or not math.isfinite(years) or years <= 0:
        raise FinanceError("CAGR requires positive flow-adjusted growth and elapsed years")
    return float(growth) ** (1 / years) - 1


def irr(cash_flows: tuple[tuple[datetime, Decimal], ...]) -> float:
    """Search discount exponents on a bounded grid, including NPV extrema."""
    if not 2 <= len(cash_flows) <= 1002 or any(
        stamp.utcoffset() is None or not amount.is_finite() for stamp, amount in cash_flows
    ):
        raise FinanceError("MWR needs valid dated cash flows")
    if any(b[0] < a[0] for a, b in zip(cash_flows, cash_flows[1:], strict=False)):
        raise FinanceError("MWR dates must be ordered")
    days = np.array(
        [(stamp - cash_flows[0][0]).total_seconds() / 31_536_000 for stamp, _ in cash_flows]
    )
    raw = np.array([float(amount) for _, amount in cash_flows])
    if (
        days[-1] <= 0
        or days[-1] > 50
        or not np.isfinite(raw).all()
        or not np.any(raw < 0)
        or not np.any(raw > 0)
    ):
        raise FinanceError("Undefined MWR")
    scale = max(abs(raw))
    values = raw / scale

    def npv(x, derivative=False):
        weights = -days * values if derivative else values
        return float(np.exp(-days * x) @ weights)

    grid = np.linspace(math.log(0.01), math.log(101), 2049)

    def roots(fn, points):
        hits = []
        left = points[0]
        y = fn(left)
        for right in points[1:]:
            z = fn(right)
            if y == 0:
                hits.append(left)
            elif y * z < 0:
                hits.append(brentq(fn, left, right, xtol=1e-13))
            left, y = right, z
        if y == 0:
            hits.append(left)
        return hits

    if all(npv(x) == 0 for x in (grid[0], grid[len(grid) // 2], grid[-1])):
        raise FinanceError("Undefined MWR")
    extrema = roots(lambda x: npv(x, True), grid)
    candidates = roots(npv, sorted([*grid, *extrema]))
    candidates.extend(x for x in extrema if abs(npv(x)) < 1e-9)
    unique = []
    for root in sorted(candidates):
        if not unique or abs(root - unique[-1]) > 1e-7:
            unique.append(root)
    if len(unique) > 1:
        raise FinanceError("Ambiguous MWR: multiple roots")
    if len(unique) != 1 or abs(npv(unique[0])) > 1e-9:
        raise FinanceError("No resolved MWR within the search domain")
    return math.expm1(unique[0])


@dataclass(frozen=True)
class Drawdown:
    maximum: Decimal
    current: Decimal
    peak: int
    trough: int
    recovery: int | None
    duration: int
    liability: Decimal


def drawdown(wealth: tuple[Decimal, ...]) -> Drawdown:
    if not wealth or any(not value.is_finite() for value in wealth) or wealth[0] <= 0:
        raise FinanceError("Drawdown needs a positive initial wealth path")
    maximum = current = liability = Decimal(0)
    peak = worst_peak = trough = last = 0
    recovery = None
    for index, value in enumerate(wealth):
        last = index
        if value >= wealth[peak]:
            peak = index
        current = 1 - max(value, Decimal(0)) / wealth[peak]
        if current > maximum:
            maximum, worst_peak, trough, recovery = current, peak, index, None
        elif maximum and index > trough and recovery is None and value >= wealth[worst_peak]:
            recovery = index
        if value <= 0:
            liability = -value
            break
    duration = (recovery if recovery is not None else last) - worst_peak if maximum else 0
    return Drawdown(maximum, current, worst_peak, trough, recovery, duration, liability)


def tail_definition(values: tuple[Decimal, ...], alpha: Decimal) -> tuple[Decimal, Decimal]:
    if (
        not values
        or any(not v.is_finite() for v in values)
        or not alpha.is_finite()
        or not 0 < alpha < 1
    ):
        raise FinanceError("Historical tails require finite losses and confidence in (0, 1)")
    losses = sorted(-value for value in values)
    n = len(losses)
    quantile = int((n * alpha).to_integral_value(rounding=ROUND_CEILING)) - 1
    mass = n * (1 - alpha)
    whole = int(mass.to_integral_value(rounding=ROUND_FLOOR))
    weighted = sum(losses[n - whole :], Decimal(0)) + (mass - whole) * losses[n - whole - 1]
    return losses[quantile], weighted / mass


def historical_tail(
    series: Returns, alpha: Decimal, nav: Decimal | None = None
) -> tuple[Metric, ...]:
    names = ("Historical VaR", "Expected shortfall")
    valid = alpha.is_finite() and 0 < alpha < 1
    reason = series.reason() if valid else "Invalid confidence level."
    if valid and len(series.values) * (1 - alpha) < 20:
        reason = "Insufficient tail sample: at least 20 effective observations required."
    estimates = (None, None) if reason else tail_definition(tuple(series.values.values()), alpha)
    output = []
    for name, value in zip(names, estimates, strict=True):
        warning = (
            "Empirical one-day loss quantile/tail; dependence can reduce effective information.",
        )
        output.append(
            series.metric(
                name, value, reason=reason, assumptions=(f"Confidence {alpha}",), warnings=warning
            )
        )
        if nav is not None and nav.is_finite() and nav > 0:
            output.append(
                series.metric(
                    f"{name} amount",
                    None if value is None else value * nav,
                    series.evidence.currency,
                    reason,
                    warnings=warning,
                )
            )
    return tuple(output)


def risk_statistics(series: Returns, annual_rf: float, target: float) -> tuple[Metric, ...]:
    names = ("Volatility", "Downside volatility", "Sharpe", "Sortino", "Calmar")
    reason = series.reason()
    if not math.isfinite(annual_rf) or annual_rf <= -1 or not math.isfinite(target):
        reason = "Invalid annual risk-free rate or daily downside target."
    if reason:
        return tuple(series.metric(name, None, reason=reason) for name in names)
    x = np.array([float(series.values[day]) for day in series.grid if day in series.values])
    if not np.isfinite(x).all() or np.any(x <= -1):
        return tuple(
            series.metric(name, None, reason="Invalid analytic input or insolvent path.")
            for name in names
        )
    annual = 365
    rf = math.expm1(math.log1p(annual_rf) / annual)
    scale = math.sqrt(annual)
    sigma = np.std(x, ddof=1)
    down = np.sqrt(np.mean(np.minimum(0, x - target) ** 2))
    sharpe = scale * np.mean(x - rf) / sigma if sigma > EPS else None
    sortino = scale * np.mean(x - target) / down if down > EPS else None
    calmar = None
    if len(x) == len(series.grid):
        path = np.r_[1.0, np.cumprod(1 + x)]
        if np.isfinite(path).all() and path[-1] > 0:
            maximum = np.max(1 - path / np.maximum.accumulate(path))
            if maximum > EPS:
                calmar = math.expm1(math.log(path[-1]) * 365 / len(x)) / maximum
    results = (sigma * scale, down * scale, sharpe, sortino, calmar)
    return tuple(
        series.metric(
            name,
            value,
            reason=None if value is not None else "Undefined denominator or incomplete path.",
            assumptions=(
                "365 daily UTC intervals per year",
                f"annual rf={annual_rf}",
                f"daily target={target}",
            ),
        )
        for name, value in zip(names, results, strict=True)
    )


def align(series: dict[str, Returns]) -> tuple[tuple[date, ...], np.ndarray]:
    if not series:
        raise FinanceError("No return series")
    first = next(iter(series.values()))
    for item in series.values():
        if item.grid != first.grid or (
            item.evidence.currency,
            item.evidence.frequency,
            item.evidence.cutoff,
            item.evidence.origin,
        ) != (
            first.evidence.currency,
            first.evidence.frequency,
            first.evidence.cutoff,
            first.evidence.origin,
        ):
            raise FinanceError("Incompatible calendar, window, cutoff, origin or currency")
        if reason := item.reason():
            raise FinanceError(reason)
    dates = tuple(day for day in first.grid if all(day in item.values for item in series.values()))
    if len(dates) < (365 if len(first.grid) >= 365 else MIN_SAMPLE) or (
        len(dates) * 100 < len(first.grid) * 95
    ):
        raise FinanceError("Insufficient common eligible sample")
    matrix = np.array([[float(item.values[day]) for item in series.values()] for day in dates])
    if not np.isfinite(matrix).all() or np.any(matrix <= -1):
        raise FinanceError("Nonfinite or terminal return is ineligible for aligned analysis")
    return dates, matrix


def benchmark(portfolio: Returns, reference: Returns) -> tuple[Metric, ...]:
    names = (
        "Beta",
        "Pearson correlation",
        "Sample covariance",
        "Tracking error",
        "Information ratio",
    )
    try:
        dates, matrix = align({"portfolio": portfolio, "benchmark": reference})
    except FinanceError as exc:
        return tuple(portfolio.metric(name, None, reason=str(exc)) for name in names)
    p, b = matrix.T
    covariance = np.cov(p, b, ddof=1)
    active = p - b
    tracking = np.std(active, ddof=1)
    sx, sy = np.sqrt(np.diag(covariance))
    units = ("ratio", "ratio", "daily return²", "annualized ratio", "ratio")
    numbers = (
        covariance[0, 1] / sy**2 if sy > EPS else None,
        covariance[0, 1] / (sx * sy) if min(sx, sy) > EPS else None,
        covariance[0, 1],
        tracking * math.sqrt(365),
        np.mean(active) * math.sqrt(365) / tracking if tracking > EPS else None,
    )
    return tuple(
        replace(
            portfolio.metric(
                name,
                number,
                unit,
                reason=None if number is not None else "Undefined denominator.",
                assumptions=(f"Matched benchmark: {reference.evidence.source}",),
            ),
            eligible=len(dates),
        )
        for name, number, unit in zip(names, numbers, units, strict=True)
    )


def linked_attribution(
    periods: tuple[tuple[Decimal, dict[str, Decimal]], ...],
) -> dict[str, Decimal]:
    wealth = Decimal(1)
    contributions: dict[str, Decimal] = {}
    for total, parts in periods:
        if (
            wealth <= 0
            or not total.is_finite()
            or total < -1
            or not parts
            or any(not value.is_finite() for value in parts.values())
            or abs(sum(parts.values()) - total) > Decimal("1e-12")
        ):
            raise FinanceError("Attribution does not reconcile or wealth is insolvent")
        for asset, value in parts.items():
            contributions[asset] = contributions.get(asset, Decimal(0)) + wealth * value
        wealth *= 1 + total
    return contributions
