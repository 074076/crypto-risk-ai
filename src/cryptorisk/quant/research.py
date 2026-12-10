"""Long-only risk allocation, ex-post optimization and joint path scenarios."""

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.optimize import minimize

from cryptorisk.quant.analytics import EPS, Evidence, Returns, align
from cryptorisk.quant.portfolio import FIAT, FinanceError, Valuation

TOLERANCE = 1e-7


@dataclass(frozen=True)
class Universe:
    labels: tuple[str, ...]
    dates: tuple
    returns: np.ndarray
    covariance: np.ndarray
    correlation: np.ndarray
    condition: float
    evidence: Evidence
    expected: int

    @property
    def eligible(self) -> int:
        return len(self.dates)


def universe(series: dict[str, Returns]) -> Universe:
    dates, values = align(series)
    if len(series) > 32:
        raise FinanceError("Research universe exceeds 32 instruments")
    covariance = np.atleast_2d(np.cov(values, rowvar=False, ddof=1))
    scales = np.sqrt(np.diag(covariance))
    denom = np.outer(scales, scales)
    correlation = np.divide(
        covariance, denom, out=np.full_like(covariance, np.nan), where=denom > EPS**2
    )
    first = next(iter(series.values()))
    return Universe(
        tuple(series),
        dates,
        values,
        covariance,
        correlation,
        float(np.linalg.cond(covariance)),
        first.evidence,
        len(first.grid),
    )


def weights_vector(weights, size: int) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    if (
        w.shape != (size,)
        or not np.isfinite(w).all()
        or np.any(w < 0)
        or abs(w.sum() - 1) > TOLERANCE
    ):
        raise FinanceError("Long-only weights must be finite, nonnegative and sum to one")
    return w


@dataclass(frozen=True)
class Allocation:
    volatility: float
    contributions: np.ndarray | None
    risk_weights: np.ndarray | None
    hhi: float
    effective_holdings: float


def _allocation(cov, weights) -> Allocation:
    cov = np.asarray(cov, dtype=float)
    n = len(weights)
    w = weights_vector(weights, n)
    if cov.shape != (n, n) or not np.isfinite(cov).all() or not np.allclose(cov, cov.T):
        raise FinanceError("Invalid covariance matrix")
    if min(np.linalg.eigvalsh(cov)) < -EPS:
        raise FinanceError("Covariance is not positive semidefinite")
    marginal = cov @ w
    volatility = math.sqrt(max(0.0, w @ marginal))
    contributions = w * marginal / volatility if volatility > EPS else None
    hhi = float(w @ w)
    return Allocation(
        volatility,
        contributions,
        contributions / volatility if contributions is not None else None,
        hhi,
        1 / hhi,
    )


def risk_allocation(data: Universe, weights) -> Allocation:
    return _allocation(data.covariance, weights)


def current_exposure(data: Universe, value: Valuation):
    if data.evidence.currency != value.currency:
        return None, None, "Current exposure currency must match the research currency."
    if value.weights is None:
        return None, None, "Current exposure requires an eligible positive NAV."
    weights = np.zeros(len(data.labels))
    cash = 0.0
    for position, share in zip(value.positions, value.weights, strict=True):
        asset = position.holding.asset
        if asset == value.currency:
            cash += float(share)
        elif asset in FIAT:
            return None, None, "Foreign cash risk requires aligned timestamped FX history."
        elif asset not in data.labels:
            return None, None, "Current exposure requires aligned history for every risky holding."
        else:
            weights[data.labels.index(asset)] += float(share)
    risky = weights.sum()
    return (weights / risky if risky else None), cash, None


@dataclass(frozen=True)
class Solution:
    name: str
    weights: np.ndarray
    expected: float
    annual_volatility: float
    sharpe: float | None
    allocation: Allocation
    turnover: float | None
    residual: float
    solver: str
    risk_budget_residual: float | None = None


def _bound_corner(order, n, lower, upper):
    w = np.full(n, lower)
    remaining = 1 - n * lower
    for i in order:
        delta = min(remaining, upper - lower)
        w[i] += delta
        remaining -= delta
    return w


def optimize(
    data: Universe,
    method: Literal["minimum variance", "maximum Sharpe", "risk parity", "frontier"],
    *,
    lower=0.0,
    upper=1.0,
    annual_rf=0.0,
    target=None,
    current=None,
) -> Solution:
    if method not in {"minimum variance", "maximum Sharpe", "risk parity", "frontier"}:
        raise FinanceError("Unsupported optimization method")
    covariance = data.covariance
    n = len(data.labels)
    if not all(math.isfinite(x) for x in (lower, upper, annual_rf)) or not (
        0 <= lower <= upper <= 1
        and n * lower <= 1 + EPS
        and n * upper >= 1 - EPS
        and annual_rf > -1
    ):
        raise FinanceError("Infeasible long-only bounds or risk-free rate")
    if (
        not math.isfinite(data.condition)
        or data.condition > 1e8
        or np.any(np.diag(covariance) <= EPS**2)
    ):
        raise FinanceError("Singular, constant or ill-conditioned covariance")
    mu = data.returns.mean(axis=0) * 365
    cov = covariance * 365
    constraints = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    order = np.argsort(mu, kind="stable")
    low = _bound_corner(order, n, lower, upper)
    high = _bound_corner(order[::-1], n, lower, upper)
    span = float((high - low) @ mu)
    starts = [np.full(n, 1 / n), low, high]
    if method == "frontier":
        if (
            target is None
            or not math.isfinite(target)
            or not low @ mu - TOLERANCE <= target <= high @ mu + TOLERANCE
        ):
            raise FinanceError("Return target outside the feasible interval")
        if span > EPS:
            fraction = float((target - low @ mu) / span)
            starts = [(1 - fraction) * low + fraction * high]
            constraints.append({"type": "eq", "fun": lambda w: (w @ mu - target) / span})
    elif method in ("maximum Sharpe", "risk parity"):
        starts.extend(_bound_corner(np.roll(order, i), n, lower, upper) for i in range(n))

    covariance_scale = np.max(np.diag(cov))

    def objective(w):
        variance = w @ cov @ w
        if method in ("minimum variance", "frontier"):
            return variance / covariance_scale
        if method == "maximum Sharpe":
            return -(w @ mu - annual_rf) / math.sqrt(max(variance, EPS**2))
        risk_fraction = w * (cov @ w) / max(variance, EPS**2)
        return np.sum((risk_fraction - 1 / n) ** 2)

    def residual(w):
        return max(
            abs(w.sum() - 1),
            float(np.max(lower - w)),
            float(np.max(w - upper)),
            abs(w @ mu - target) if method == "frontier" else 0,
        )

    candidates = []
    analytical = n == 2
    if analytical:
        # With w=(x,1-x), variance is a*x²+b*x+c and excess mean is m*x+k.
        a = cov[0, 0] + cov[1, 1] - 2 * cov[0, 1]
        b = 2 * (cov[0, 1] - cov[1, 1])
        c = cov[1, 1]
        m = mu[0] - mu[1]
        k = mu[1] - annual_rf
        left, right = max(lower, 1 - upper), min(upper, 1 - lower)
        if method == "risk parity":
            first_vol, second_vol = np.sqrt(np.diag(cov))
            candidate = second_vol / (first_vol + second_vol)
            points = (np.clip(candidate, left, right),)
        elif method == "frontier" and span > EPS:
            points = ((target - mu[1]) / m,)
        elif method == "maximum Sharpe":
            slope = m * b / 2 - k * a
            stationary = -(m * c - k * b / 2) / slope if slope else left
            points = (left, right, np.clip(stationary, left, right))
        else:
            points = (np.clip(-b / (2 * a), left, right),)
        candidates = [(np.array([x, 1 - x]), "Analytical two-asset comparison") for x in points]
    else:
        if method == "maximum Sharpe":
            candidates.extend((start, "Feasible starting allocation") for start in starts)
        for start in starts:
            solved = minimize(
                objective,
                start,
                method="SLSQP",
                bounds=[(lower, upper)] * n,
                constraints=constraints,
                options={"ftol": 1e-13, "maxiter": 400},
            )
            if solved.success:
                status = (
                    "Best verified candidate; global optimum unverified"
                    if method == "maximum Sharpe"
                    else str(solved.message)
                )
                candidates.append((solved.x, status))
    eligible = [
        (np.maximum(w, 0), status)
        for w, status in candidates
        if np.isfinite(w).all() and residual(w) <= TOLERANCE
    ]
    if not eligible:
        raise FinanceError("Solver did not find an eligible feasible allocation")
    w, status = min(eligible, key=lambda item: objective(item[0]))
    alloc = risk_allocation(data, w)
    risk_residual = None
    if method == "risk parity":
        if alloc.risk_weights is None:
            raise FinanceError("Risk parity requires nonzero volatility")
        risk_residual = float(max(abs(alloc.risk_weights - 1 / n)))
        if risk_residual > 1e-4:
            raise FinanceError(
                f"Equal risk budget unresolved (maximum residual {risk_residual:.4g})"
            )
        status = f"Equal risk shares within tolerance; maximum residual {risk_residual:.3g}"
    vol = alloc.volatility * math.sqrt(365)
    turnover = None if current is None else float(abs(w - weights_vector(current, n)).sum() / 2)
    return Solution(
        method,
        w,
        float(w @ mu),
        vol,
        float((w @ mu - annual_rf) / vol) if vol > EPS else None,
        alloc,
        turnover,
        float(residual(w)),
        status,
        risk_residual,
    )


@dataclass(frozen=True)
class Frontier:
    minimum_variance: Solution
    target_range: tuple[float, float]
    opportunity: tuple[Solution, ...]
    efficient: tuple[Solution, ...]
    failures: tuple[tuple[float, str], ...]


def efficient_frontier(data: Universe, *, lower=0.0, upper=1.0) -> Frontier:
    gmv = optimize(data, "minimum variance", lower=lower, upper=upper)
    n = len(data.labels)
    mu = data.returns.mean(axis=0) * 365
    order = np.argsort(mu, kind="stable")
    low = float(_bound_corner(order, n, lower, upper) @ mu)
    high = float(_bound_corner(order[::-1], n, lower, upper) @ mu)
    grid = sorted(
        set([*np.linspace(low, high, 21), gmv.expected, *np.linspace(gmv.expected, high, 21)])
    )
    points = []
    failures = []
    for target in grid:
        try:
            points.append(optimize(data, "frontier", target=target, lower=lower, upper=upper))
        except FinanceError as exc:
            failures.append((target, str(exc)))
    frontier = tuple(
        p
        for p in points
        if p.expected >= gmv.expected - 1e-10
        and not any(
            q.expected >= p.expected - 1e-10
            and q.annual_volatility <= p.annual_volatility + 1e-12
            and (
                q.expected > p.expected + 1e-10 or q.annual_volatility < p.annual_volatility - 1e-12
            )
            for q in points
        )
    )
    return Frontier(gmv, (low, high), tuple(points), frontier, tuple(failures))


def simulate_path(returns: np.ndarray, weights, *, rebalance: bool, cost=0.0) -> np.ndarray:
    """Unit wealth; rebalance after each period except the final liquidation-free mark."""
    matrix = np.asarray(returns, dtype=float)
    if matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all() or np.any(matrix <= -1):
        raise FinanceError("Scenario returns must be finite and greater than -100%")
    if not math.isfinite(cost) or not 0 <= cost < 1:
        raise FinanceError("Invalid proportional turnover cost")
    w = weights_vector(weights, matrix.shape[1])
    legs = w.copy()
    path = [1.0]
    for row in matrix:
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            legs *= 1 + row
            total = legs.sum()
        if not math.isfinite(total) or total <= 0:
            raise FinanceError("Scenario produced nonfinite or nonpositive wealth")
        path.append(total)
        if rebalance and len(path) <= len(matrix):
            turnover = np.abs(legs / total - w).sum() / 2
            legs = total * (1 - cost * turnover) * w
            path[-1] = legs.sum()
    return np.array(path)


@dataclass(frozen=True)
class MonteCarlo:
    percentile_paths: np.ndarray
    terminal: np.ndarray
    loss_probability: float
    probability_se: float
    median_drawdown: float
    median_investment_drawdown: float


def monte_carlo(
    data: Universe,
    weights,
    *,
    initial: float,
    days: int,
    paths: int,
    seed: int,
    rebalance: bool,
    cash_per_day: float = 0.0,
    return_shift: float = 0.0,
    dispersion_scale: float = 1.0,
) -> MonteCarlo:
    if (
        not math.isfinite(initial)
        or not math.isfinite(cash_per_day)
        or not math.isfinite(return_shift)
        or not math.isfinite(dispersion_scale)
        or not 0 < dispersion_scale <= 3
        or initial <= 0
        or cash_per_day < 0
        or not 1 <= days <= 365
        or not 100 <= paths <= 3000
        or not 0 <= seed < 2**32
    ):
        raise FinanceError("Invalid or oversized Monte Carlo settings")
    w = weights_vector(weights, len(data.labels))
    mean = data.returns.mean(axis=0)
    with np.errstate(over="ignore", invalid="ignore"):
        sample = mean + return_shift + dispersion_scale * (data.returns - mean)
    if not np.isfinite(sample).all():
        raise FinanceError("Scenario assumptions produce nonfinite returns")
    if np.any(sample <= -1):
        raise FinanceError("Scenario assumptions imply a return of -100% or worse")
    rng = np.random.default_rng(seed)
    holdings = np.broadcast_to(initial * w, (paths, len(w))).copy()
    values = np.empty((paths, days + 1))
    values[:, 0] = initial
    investment = np.ones(paths)
    highwater = investment.copy()
    investment_drawdown = np.zeros(paths)
    for day in range(1, days + 1):
        joint = sample[rng.integers(len(sample), size=paths)]
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            holdings *= 1 + joint
            preflow = holdings.sum(axis=1)
            investment *= preflow / values[:, day - 1]
            holdings += cash_per_day * w
            values[:, day] = holdings.sum(axis=1)
        if (
            not np.isfinite(values[:, day]).all()
            or np.any(values[:, day] <= 0)
            or not np.isfinite(investment).all()
            or np.any(investment <= 0)
        ):
            raise FinanceError("Scenario produced nonfinite or nonpositive wealth")
        highwater = np.maximum(highwater, investment)
        investment_drawdown = np.maximum(investment_drawdown, 1 - investment / highwater)
        if rebalance:
            holdings = values[:, day, None] * w
    terminal = values[:, -1]
    deposited = initial + days * cash_per_day
    if not math.isfinite(deposited):
        raise FinanceError("Scenario contributions overflowed")
    p = float(np.mean(terminal < deposited))
    drawdown = (1 - values / np.maximum.accumulate(values, axis=1)).max(axis=1)
    return MonteCarlo(
        np.percentile(values, [5, 50, 95], axis=0),
        terminal,
        p,
        math.sqrt(p * (1 - p) / paths),
        float(np.median(drawdown)),
        float(np.median(investment_drawdown)),
    )


def sensitivity(weight: float, shock: float) -> float:
    if not math.isfinite(shock) or not math.isfinite(weight) or not 0 <= weight <= 1 or shock < -1:
        raise FinanceError("Require a long-only allocation and shock of at least -100%")
    return weight * shock
