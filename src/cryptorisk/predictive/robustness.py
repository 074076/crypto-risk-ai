"""Small nonlinear comparison and calibration audit for exploratory fits."""

from dataclasses import dataclass

import numpy as np
from scipy.special import expit, logit

from cryptorisk.predictive.evaluate import _logistic


@dataclass(frozen=True)
class Stump:
    column: int
    threshold: float
    left: float
    right: float

    def update(self, data):
        return np.where(data[:, self.column] <= self.threshold, self.left, self.right)


@dataclass(frozen=True)
class Boosted:
    intercept: float
    steps: tuple[Stump, ...]

    def predict(self, data):
        z = np.full(len(data), self.intercept)
        for step in self.steps:
            z += step.update(data)
        return expit(z)


def boosted_stumps(x, y):
    """Fixed 16 shallow gradient steps with bounded quantile grid and leaf size."""
    x, y = np.asarray(x, dtype=float), np.asarray(y)
    if (
        x.ndim != 2
        or y.shape != (len(x),)
        or not 30 <= len(x) <= 6500
        or not 1 <= x.shape[1] <= 32
        or not np.isfinite(x).all()
        or set(y) != {0, 1}
    ):
        raise ValueError("Nonlinear study requires bounded finite training data and both classes")
    candidates = []
    for column in range(x.shape[1]):
        for q in np.unique(np.quantile(x[:, column], [0.2, 0.4, 0.6, 0.8])):
            left = x[:, column] <= q
            if min(left.sum(), (~left).sum()) >= 10:
                candidates.append((column, float(q), left))
    initial = float(logit(y.mean()))
    z = np.full(len(y), initial)
    steps = []
    for _ in range(16):
        residual = y - expit(z)
        best = None
        for column, q, left in candidates:
            a, b = float(residual[left].mean()), float(residual[~left].mean())
            gain = float(left.sum() * a * a + (~left).sum() * b * b)
            if best is None or gain > best[0]:
                best = gain, Stump(column, q, 0.5 * a, 0.5 * b)
        if best is None or best[0] < 1e-12:
            break
        step = best[1]
        steps.append(step)
        z += step.update(x)
    return Boosted(initial, tuple(steps))


def calibration_audit(y, p):
    """Describe untouched predictions. Audit estimates are never used to recalibrate."""
    if len(y) < 40 or set(y) != {0, 1} or np.ptp(p) < 1e-5:
        return None
    logits = logit(np.clip(p, 1e-7, 1 - 1e-7))
    # Perfect ordering or unbounded estimates are uninformative on a thin sample.
    positive, negative = logits[y == 1], logits[y == 0]
    if max(positive) <= min(negative) or max(negative) <= min(positive):
        return None
    try:
        intercept, slope = _logistic(np.column_stack((np.ones(len(y)), logits)), y, 0)
    except ValueError:
        return None
    return (intercept, slope) if max(abs(intercept), abs(slope)) <= 50 else None
