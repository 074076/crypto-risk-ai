"""Long-only risk allocation, ex-post optimization and joint path scenarios."""

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.optimize import minimize

from cryptorisk.quant.analytics import EPS, Evidence, Returns, align
from cryptorisk.quant.portfolio import FinanceError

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
    if method == "frontier":
        if target is None or not math.isfinite(target):
            raise FinanceError("Frontier requires a finite annual return target")
        constraints.append({"type": "eq", "fun": lambda w: w @ mu - target})

    def objective(w):
        variance = w @ cov @ w
        if method in ("minimum variance", "frontier"):
            return variance
        if method == "maximum Sharpe":
            return -(w @ mu - annual_rf) / math.sqrt(max(variance, EPS**2))
        risk_fraction = w * (cov @ w) / max(variance, EPS**2)
        return np.sum((risk_fraction - 1 / n) ** 2)

    solved = minimize(
        objective,
        np.full(n, 1 / n),
        method="SLSQP",
        bounds=[(lower, upper)] * n,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 400},
    )
    w = solved.x
    residual = max(
        abs(w.sum() - 1),
        float(np.max(lower - w)),
        float(np.max(w - upper)),
        abs(w @ mu - target) if method == "frontier" else 0,
    )
    if not solved.success or not np.isfinite(w).all() or residual > TOLERANCE:
        raise FinanceError("Solver did not find an eligible feasible allocation")
    alloc = risk_allocation(data, np.maximum(w, 0))
    if method == "risk parity" and (
        alloc.risk_weights is None or max(abs(alloc.risk_weights - 1 / n)) > 1e-4
    ):
        raise FinanceError("Equal risk contribution infeasible under these bounds")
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
        float(residual),
        str(solved.message),
    )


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
        legs *= 1 + row
        total = legs.sum()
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
    sample = mean + return_shift + dispersion_scale * (data.returns - mean)
    if not np.isfinite(sample).all() or np.any(sample <= -1):
        raise FinanceError("Scenario assumptions imply a return of -100% or worse")
    rng = np.random.default_rng(seed)
    holdings = np.broadcast_to(initial * w, (paths, len(w))).copy()
    values = np.empty((paths, days + 1))
    values[:, 0] = initial
    for day in range(1, days + 1):
        joint = sample[rng.integers(len(sample), size=paths)]
        holdings *= 1 + joint
        holdings += cash_per_day * w
        values[:, day] = holdings.sum(axis=1)
        if rebalance:
            holdings = values[:, day, None] * w
    if not np.isfinite(values).all() or np.any(values <= 0):
        raise FinanceError("Scenario produced nonfinite or nonpositive wealth")
    terminal = values[:, -1]
    p = float(np.mean(terminal < initial + days * cash_per_day))
    drawdown = (1 - values / np.maximum.accumulate(values, axis=1)).max(axis=1)
    return MonteCarlo(
        np.percentile(values, [5, 50, 95], axis=0),
        terminal,
        p,
        math.sqrt(p * (1 - p) / paths),
        float(np.median(drawdown)),
    )


def sensitivity(weight: float, shock: float) -> float:
    if not math.isfinite(shock) or not math.isfinite(weight) or not 0 <= weight <= 1 or shock < -1:
        raise FinanceError("Require a long-only allocation and shock of at least -100%")
    return weight * shock
