"""Eligibility, performance and risk calculations for timestamp-aligned inputs."""

import math
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from fractions import Fraction
from typing import Literal

import numpy as np
from scipy.optimize import brentq

from cryptorisk.quant.portfolio import FinanceError

METHODOLOGY = "phase-02-v2"
MIN_SAMPLE = 30
EPS = 1e-12
DAY = timedelta(days=1)
Origin = Literal["observed", "hypothetical", "synthetic", "user-entered"]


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
    retrospective: bool = False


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
        if any(value > Decimal("1e100") for value in self.values.values()):
            return "Return exceeds the supported numerical range."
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
    exponent = float(growth.ln()) / years
    if not math.isfinite(exponent) or exponent > 709 or exponent < -36:
        raise FinanceError("Annualized CAGR is outside supported numerical precision")
    return math.expm1(exponent)


def irr(cash_flows: tuple[tuple[datetime, Decimal], ...]) -> float:
    """Isolate ACT/365 roots on log growth [-20, 20], or report uncertainty."""
    if not 2 <= len(cash_flows) <= 1002 or any(
        stamp.utcoffset() is None or not amount.is_finite() or abs(amount.adjusted()) > 10_000
        for stamp, amount in cash_flows
    ):
        raise FinanceError("MWR needs valid dated cash flows")
    buckets: dict[datetime, Fraction] = {}
    for stamp, amount in cash_flows:
        utc = stamp.astimezone(UTC)
        buckets[utc] = buckets.get(utc, Fraction(0)) + Fraction(amount)
    ordered = sorted((stamp, amount) for stamp, amount in buckets.items() if amount)
    if len(ordered) < 2:
        raise FinanceError("Undefined MWR after netting simultaneous cash flows")
    first = ordered[0][0]
    tick = timedelta(microseconds=1)
    year = 365 * DAY // tick
    offsets = tuple((stamp - first) // tick for stamp, _ in ordered)
    if offsets[-1] > 50 * year:
        raise FinanceError("MWR spans more than 50 years")
    coefficients = tuple(amount for _, amount in ordered)
    if min(coefficients) >= 0 or max(coefficients) <= 0:
        raise FinanceError("No resolved MWR: net flows have one sign")

    def isolate(terms):
        variations = sum((a[1] > 0) != (b[1] > 0) for a, b in zip(terms, terms[1:], strict=False))
        if not variations:
            return []
        if variations > 1 and len(terms) > 64:
            raise FinanceError("Ambiguous MWR: complex cash flows exceed the isolation bound")
        origin = terms[0][0]
        terms = tuple((offset - origin, value) for offset, value in terms)
        largest = max(abs(value) for _, value in terms)
        normalized = tuple(
            (Decimal(offset) / year, Decimal(ratio.numerator) / ratio.denominator)
            for offset, value in terms
            for ratio in (value / largest,)
        )

        def residual(x):
            weighted = tuple(
                value * (-years * Decimal(str(x))).exp() for years, value in normalized
            )
            return float(sum(weighted) / sum(map(abs, weighted)))

        def exact_root(x):
            # Rates on a commensurate timestamp grid give a polynomial in the
            # discount factor. Certify a candidate rational zero exactly.
            step = math.gcd(*(offset for offset, _ in terms))
            if not step or terms[-1][0] // step > 512:
                return False
            discount = Fraction(math.exp(-x * step / year)).limit_denominator(10**8)
            if not discount or abs(math.log(float(discount)) + x * step / year) > 5e-14:
                return False
            return not sum(value * discount ** (offset // step) for offset, value in terms)

        extrema = (
            isolate(tuple((offset, -offset * value) for offset, value in terms[1:]))
            if variations > 1
            else []
        )
        points = [-20.0, *[x for x in extrema if -20 < x < 20], 20.0]
        values = [residual(point) for point in points]
        hits = []
        for i, (point, value) in enumerate(zip(points, values, strict=True)):
            if abs(value) <= 1e-24:
                if not exact_root(point):
                    raise FinanceError("Ambiguous MWR: unresolved stationary or boundary root")
                values[i] = 0
                hits.append(point)
        for left, right, a, b in zip(points[:-1], points[1:], values[:-1], values[1:], strict=True):
            if a * b < 0:
                root = brentq(residual, left, right, xtol=1e-14)
                if abs(residual(root)) > 1e-11:
                    raise FinanceError("Ambiguous MWR: root residual exceeds numerical tolerance")
                hits.append(root)
        return sorted(hits)

    with localcontext() as context:
        context.prec = 80
        candidates = isolate(tuple(zip(offsets, coefficients, strict=True)))
    if len(candidates) > 1:
        raise FinanceError("Ambiguous MWR: multiple roots")
    if not candidates:
        raise FinanceError("No resolved MWR within the search domain")
    return math.expm1(candidates[0])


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
    if valid and series.evidence.permitted and len(series.values) * (1 - alpha) < 20:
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
    if not np.isfinite(x).all() or np.any(x <= -1) or np.any(x > 1e100) or abs(target) > 1e100:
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
        log_path = np.r_[0.0, np.cumsum(np.log1p(x))]
        maximum = -np.expm1(np.min(log_path - np.maximum.accumulate(log_path)))
        exponent = log_path[-1] * 365 / len(x)
        if maximum > EPS and -36 <= exponent < 700:
            calmar = math.expm1(exponent) / maximum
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


def align(
    series: dict[str, Returns], *, descriptive_comparison: bool = False
) -> tuple[tuple[date, ...], np.ndarray]:
    if not series:
        raise FinanceError("No return series")
    first = next(iter(series.values()))
    for item in series.values():
        if item.grid != first.grid or (
            item.evidence.currency,
            item.evidence.frequency,
            item.evidence.cutoff,
            None if descriptive_comparison else item.evidence.origin,
            item.evidence.retrospective,
        ) != (
            first.evidence.currency,
            first.evidence.frequency,
            first.evidence.cutoff,
            None if descriptive_comparison else first.evidence.origin,
            first.evidence.retrospective,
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
    if not np.isfinite(matrix).all() or np.any(matrix <= -1) or np.any(matrix > 1e100):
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
        dates, matrix = align(
            {"portfolio": portfolio, "benchmark": reference}, descriptive_comparison=True
        )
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
                assumptions=(
                    f"Matched benchmark: {reference.evidence.source} ({reference.evidence.origin})",
                ),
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
