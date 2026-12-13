"""Frozen chronological protocol, baselines and regularized CPU models."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256

import numpy as np
import scipy
from scipy.optimize import minimize
from scipy.special import expit

from cryptorisk.intelligence.universe import Basis
from cryptorisk.onchain.contracts import DAY, midnight
from cryptorisk.predictive.history import FEATURES, TRAIN_SCOPE, VENUE_DATASET, Sample, fingerprint

VERSION = "phase10-price-protocol-v1"
START = datetime(2016, 1, 1, tzinfo=UTC)
SELECTION_YEARS = (2019, 2020, 2021)
FINAL_VALIDATION = datetime(2022, 1, 1, tzinfo=UTC)
HOLDOUT = datetime(2024, 1, 1, tzinfo=UTC)
FLOOR = 20
MODELS = (
    "prevalence",
    "always-up",
    "always-down",
    "momentum",
    "moving-average",
    "mean-reversion",
    "volatility-conditioned",
    "logistic-0.01",
    "logistic-0.1",
)
CONTINUOUS = ("no-change", "historical-mean", "historical-median", "ridge")


def ratio(n, d):
    return n / d if d else None


@dataclass(frozen=True)
class Classification:
    tp: int
    fp: int
    tn: int
    fn: int
    eligible: int

    @property
    def coverage(self):
        return ratio(self.tp + self.fp + self.tn + self.fn, self.eligible)

    @property
    def abstention(self):
        return None if self.coverage is None else 1 - self.coverage

    @property
    def accuracy(self):
        return ratio(self.tp + self.tn, self.tp + self.fp + self.tn + self.fn)

    @property
    def precision(self):
        return ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self):
        return ratio(self.tp, self.tp + self.fn)

    @property
    def specificity(self):
        return ratio(self.tn, self.tn + self.fp)

    @property
    def fpr(self):
        return ratio(self.fp, self.fp + self.tn)

    @property
    def fnr(self):
        return ratio(self.fn, self.fn + self.tp)

    @property
    def balanced(self):
        return (
            None
            if self.recall is None or self.specificity is None
            else (self.recall + self.specificity) / 2
        )

    @property
    def f1(self):
        return ratio(2 * self.tp, 2 * self.tp + self.fp + self.fn)


def classification(actual, predicted):
    if len(actual) != len(predicted):
        raise ValueError("Prediction and outcome counts differ")
    if any(
        y not in (0, 1) or p not in (0, 1, None) for y, p in zip(actual, predicted, strict=True)
    ):
        raise ValueError("Invalid binary classification or abstention")
    n = {(1, 1): 0, (0, 1): 0, (0, 0): 0, (1, 0): 0}
    for y, p in zip(actual, predicted, strict=True):
        if p is not None:
            n[y, p] += 1
    return Classification(*n.values(), len(actual))


@dataclass(frozen=True)
class Calibration:
    lower: float
    count: int
    mean_probability: float
    observed_frequency: float


def probability_metrics(actual, probability):
    y, p = np.asarray(actual), np.asarray(probability, dtype=float)
    if (
        y.shape != p.shape
        or y.ndim != 1
        or not len(y)
        or not np.all(np.isin(y, (0, 1)))
        or not np.all(np.isfinite(p) & (p >= 0) & (p <= 1))
    ):
        raise ValueError("Malformed binary probability evaluation")
    limited = np.clip(p, 1e-9, 1 - 1e-9)
    bins = []
    for j in range(5):
        mask = (p >= j / 5) & ((p < (j + 1) / 5) if j < 4 else (p <= 1))
        if mask.any():
            bins.append(
                Calibration(j / 5, int(mask.sum()), float(p[mask].mean()), float(y[mask].mean()))
            )
    return (
        float(np.mean((y - p) ** 2)),
        float(-np.mean(y * np.log(limited) + (1 - y) * np.log(1 - limited))),
        tuple(bins),
    )


def nonoverlap(rows):
    kept = []
    for row in rows:
        if not kept or row.label.entry >= kept[-1].label.exit:
            kept.append(row)
    return tuple(kept)


@dataclass(frozen=True)
class Split:
    train: tuple
    evaluation: tuple
    purged: int


def split(rows, lower, upper, *, embargo=1, rolling_days=None):
    if (
        not lower < upper
        or not 0 <= embargo <= 30
        or (rolling_days is not None and not 365 <= rolling_days <= 4000)
    ):
        raise ValueError("Invalid chronological split configuration")
    if any(a.feature.decision >= b.feature.decision for a, b in zip(rows, rows[1:], strict=False)):
        raise ValueError("Rows must be unique and chronological")
    candidates = tuple(
        r
        for r in rows
        if r.feature.decision < lower
        and (rolling_days is None or r.feature.decision >= lower - rolling_days * DAY)
    )
    train = tuple(r for r in candidates if r.label.exit < lower - embargo * DAY)
    evaluation = tuple(r for r in rows if lower <= r.feature.decision and r.label.exit < upper)
    return Split(train, nonoverlap(evaluation), len(candidates) - len(train))


def matrix(rows):
    return np.asarray([r.feature.values for r in rows], dtype=float)


def binary(rows):
    return np.asarray([r.label.net > 0 for r in rows], dtype=int)


@dataclass(frozen=True)
class Fit:
    model: str
    center: tuple[float, ...]
    scale: tuple[float, ...]
    coefficients: tuple[float, ...]
    prevalence: float
    auxiliaries: tuple[float, ...] = ()

    def predict(self, inputs):
        x = np.asarray(inputs, dtype=float)
        if (
            x.ndim != 2
            or x.shape[1] != len(FEATURES)
            or not np.isfinite(x).all()
            or self.model not in (*MODELS, *CONTINUOUS)
        ):
            raise ValueError("Invalid model input or unregistered artifact")
        n = len(x)
        if self.model.startswith("logistic-") or self.model == "ridge":
            z = (x - self.center) / self.scale
            linear = self.coefficients[0] + z @ np.asarray(self.coefficients[1:])
            return expit(linear) if self.model != "ridge" else linear
        if self.model in {"momentum", "moving-average", "mean-reversion"}:
            j, direction = (
                (2, 1)
                if self.model == "moving-average"
                else (1, -1 if self.model == "mean-reversion" else 1)
            )
            return np.where(x[:, j] * direction >= 0, self.auxiliaries[0], self.auxiliaries[1])
        if self.model == "volatility-conditioned":
            return np.where(
                x[:, 3] >= self.auxiliaries[0], self.auxiliaries[1], self.auxiliaries[2]
            )
        return np.full(n, self.prevalence)


def _logistic(x, y, penalty):
    def objective(beta):
        z = x @ beta
        gradient = x.T @ (expit(z) - y) / len(y)
        gradient[1:] += penalty * beta[1:]
        loss = np.mean(np.logaddexp(0, z) - y * z) + penalty * np.dot(beta[1:], beta[1:]) / 2
        return loss, gradient

    result = minimize(
        objective, np.zeros(x.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 100}
    )
    if not result.success or not np.all(np.isfinite(result.x)):
        raise ValueError("Model fit did not converge within the bounded protocol")
    return tuple(map(float, result.x))


def fit(model, rows):
    if model not in (*MODELS, *CONTINUOUS) or not 30 <= len(rows) <= 6500:
        raise ValueError("Invalid model or insufficient training rows")
    x = matrix(rows)
    y = binary(rows)
    if not np.isfinite(x).all() or not 0 < y.sum() < len(y):
        raise ValueError("Training requires finite features and both outcome classes")
    means, scales = x.mean(axis=0), x.std(axis=0)
    scales = np.where(scales < 1e-12, 1, scales)
    prevalence = float(y.mean())
    design = np.column_stack((np.ones(len(x)), (x - means) / scales))
    beta, aux = (), ()
    ret = np.asarray([r.label.net for r in rows], dtype=float)
    if model.startswith("logistic-"):
        beta = _logistic(design, y, float(model.split("-")[-1]))
    elif model == "ridge":
        ridge = np.diag([0, 0.1, 0.1, 0.1, 0.1, 0.1])
        beta = tuple(
            map(float, np.linalg.solve(design.T @ design / len(x) + ridge, design.T @ ret / len(x)))
        )
    elif model in {"momentum", "moving-average", "mean-reversion", "volatility-conditioned"}:
        j, direction = (
            (2, 1) if model == "moving-average" else (1, -1 if model == "mean-reversion" else 1)
        )
        boundary = float(np.median(x[:, 3])) if model == "volatility-conditioned" else 0.0
        match = (
            x[:, 3] >= boundary if model == "volatility-conditioned" else direction * x[:, j] >= 0
        )
        odds = tuple(float((y[mask].sum() + 1) / (mask.sum() + 2)) for mask in (match, ~match))
        aux = (boundary, *odds) if model == "volatility-conditioned" else odds
    else:
        prevalence = {
            "always-up": 1.0,
            "always-down": 0.0,
            "no-change": 0.0,
            "historical-mean": float(np.mean(ret)),
            "historical-median": float(np.median(ret)),
        }.get(model, prevalence)
    return Fit(model, tuple(map(float, means)), tuple(map(float, scales)), beta, prevalence, aux)


@dataclass(frozen=True)
class ModelResult:
    name: str
    classification: Classification
    selective: Classification
    brier: float
    loss: float
    calibration: tuple[Calibration, ...]
    by_regime: tuple[tuple[str, int, float | None], ...]
    cumulative_signal_return: float
    net_exposure_returns: tuple[float, ...]


@dataclass(frozen=True)
class ReturnResult:
    name: str
    mae: float
    rmse: float
    median_absolute_error: float
    interval_coverage: float | None
    interval_width: float | None


@dataclass(frozen=True)
class Experiment:
    identity: str
    dataset: str
    horizon: int
    basis: Basis
    folds: tuple[tuple[int, int, int, int], ...]
    validation_scores: tuple[tuple[str, float], ...]
    selected: str | None
    train: int
    validation: int
    holdout: int
    purged: int
    prevalence: float | None
    rows: tuple[ModelResult, ...]
    returns: tuple[ReturnResult, ...]
    model: Fit | None
    platt: tuple[float, ...]
    paired_brier_interval: tuple[float, float] | None
    scope: frozenset[str]
    blockers: tuple[str, ...]


def _regimes(rows):
    trends = matrix(rows)[:, 2]
    return tuple(
        "Bullish trend proxy"
        if x >= 0.02
        else "Bearish trend proxy"
        if x <= -0.02
        else "Sideways trend proxy"
        for x in trends
    )


def _evaluation(name, rows, probability, in_domain):
    y = binary(rows)
    decision = tuple(int(x >= 0.5) for x in probability)
    selected = tuple(
        p if covered and abs(q - 0.5) >= 0.1 else None
        for p, q, covered in zip(decision, probability, in_domain, strict=True)
    )
    stats = classification(y, decision)
    brier, loss, bins = probability_metrics(y, probability)
    regimes = _regimes(rows)
    summary = []
    for regime in sorted(set(regimes)):
        subset = [i for i, item in enumerate(regimes) if item == regime]
        accuracy = (
            sum(y[i] == decision[i] for i in subset) / len(subset) if len(subset) >= FLOOR else None
        )
        summary.append((regime, len(subset), accuracy))
    active = tuple(
        float(r.label.net) if x == 1 else 0.0 for r, x in zip(rows, selected, strict=True)
    )
    return ModelResult(
        name,
        stats,
        classification(y, selected),
        brier,
        loss,
        bins,
        tuple(summary),
        float(np.prod(1 + np.asarray(active)) - 1),
        active,
    )


def paired_block_interval(losses, *, block=4, seed=10):
    """Descriptive paired loss difference, circular test blocks, no significance claim."""
    x = np.asarray(losses, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or not 2 <= block <= 15:
        raise ValueError("Invalid paired loss vector")
    if len(x) < max(40, block * 10):
        return None
    rng = np.random.default_rng(seed)
    first = rng.integers(0, len(x), size=(500, (len(x) + block - 1) // block))
    indexes = ((first[..., None] + np.arange(block)) % len(x)).reshape(500, -1)[:, : len(x)]
    return tuple(map(float, np.quantile(x[indexes].mean(axis=1), (0.05, 0.95))))


def fit_experiment(sample: Sample, *, rolling_days=None):
    """No final test sample enters preprocessing, model choice or calibration."""
    rows = sample.examples
    if TRAIN_SCOPE not in sample.permissions:
        raise ValueError("Enable attributed local noncommercial experimental fitting")
    governance = (
        "Release requires independently reviewed asset-specific point-in-time evidence",
        "Reference-close outcomes lack executable spreads, depth and fill evidence",
        "Representative dated listing, delisting and asset-action coverage is unavailable",
        "The permanent BTC/ETH/SOL predictive gate has not cleared",
    )
    sol = sample.instrument == VENUE_DATASET
    years = (2022, 2023, 2024) if sol else SELECTION_YEARS
    validation_start = datetime(2025, 1, 1, tzinfo=UTC) if sol else FINAL_VALIDATION
    holdout = datetime(2025, 11, 1, tzinfo=UTC) if sol else HOLDOUT
    identity = fingerprint(
        VERSION,
        sample.identity,
        rolling_days,
        MODELS,
        CONTINUOUS,
        years,
        validation_start,
        holdout,
        np.__version__,
        scipy.__version__,
    )
    final_end = midnight(max((r.label.exit.date() for r in rows), default=date(2024, 1, 2))) + DAY
    if final_end <= holdout:
        final_end = holdout + DAY
    parts = tuple(
        split(
            rows,
            datetime(year, 1, 1, tzinfo=UTC),
            datetime(year + 1, 1, 1, tzinfo=UTC),
            rolling_days=rolling_days,
        )
        for year in years
    )
    validation = split(rows, validation_start, holdout, rolling_days=rolling_days)
    test = split(rows, holdout, final_end)
    counts = tuple(
        (year, len(part.train), len(part.evaluation), part.purged)
        for year, part in zip(years, parts, strict=True)
    )
    base = (identity, sample.instrument, sample.horizon, sample.basis, counts)
    tail = (
        len(validation.train),
        len(validation.evaluation),
        len(test.evaluation),
        validation.purged,
    )
    if (
        min((*[len(p.evaluation) for p in parts], len(validation.evaluation), len(test.evaluation)))
        < FLOOR
        or min((*[len(p.train) for p in parts], len(validation.train))) < 30
    ):
        return Experiment(
            *base,
            (),
            None,
            *tail,
            None,
            (),
            (),
            None,
            (),
            None,
            sample.permissions,
            (*governance, f"At least {FLOOR} independent outcomes required in each cohort"),
        )
    columns = matrix(test.evaluation)
    val_x, val_y = matrix(validation.evaluation), binary(validation.evaluation)
    by_model = []
    for candidate in MODELS:
        scores = [
            probability_metrics(
                binary(part.evaluation), fit(candidate, part.train).predict(matrix(part.evaluation))
            )[0]
            for part in parts
        ]
        by_model.append((candidate, float(np.mean(scores))))
    chosen = min(by_model, key=lambda pair: pair[1])[0]
    final = fit(chosen, validation.train)
    fitted = tuple(fit(name, validation.train) for name in MODELS)
    low, high = np.quantile(matrix(validation.train), (0.005, 0.995), axis=0)
    within = np.all((columns >= low) & (columns <= high), axis=1)
    evaluations = [
        _evaluation(item.model, test.evaluation, item.predict(columns), within) for item in fitted
    ]
    platt = ()
    if chosen.startswith("logistic-") and len(val_y) >= 50 and 0 < val_y.sum() < len(val_y):

        def odds(values):
            p = np.clip(values, 1e-9, 1 - 1e-9)
            return np.column_stack((np.ones(len(p)), np.log(p / (1 - p))))

        platt = _logistic(odds(final.predict(val_x)), val_y, 0.01)
        evaluations.append(
            _evaluation(
                f"{chosen} with validation Platt",
                test.evaluation,
                expit(odds(final.predict(columns)) @ np.asarray(platt)),
                within,
            )
        )
    actual = np.asarray([r.label.net for r in test.evaluation], dtype=float)
    val_ret = np.asarray([r.label.net for r in validation.evaluation], dtype=float)
    continuous = []
    for name in CONTINUOUS:
        fitted_return = fit(name, validation.train)
        residual = actual - fitted_return.predict(columns)
        interval = (
            np.quantile(val_ret - fitted_return.predict(val_x), (0.1, 0.9))
            if len(val_ret) >= 50
            else None
        )
        continuous.append(
            ReturnResult(
                name,
                float(np.mean(abs(residual))),
                float(np.sqrt(np.mean(residual**2))),
                float(np.median(abs(residual))),
                float(np.mean((residual >= interval[0]) & (residual <= interval[1])))
                if interval is not None
                else None,
                float(interval[1] - interval[0]) if interval is not None else None,
            )
        )
    truth = binary(test.evaluation)
    paired = paired_block_interval(
        (truth - final.predict(columns)) ** 2
        - (truth - fit("prevalence", validation.train).predict(columns)) ** 2
    )
    return Experiment(
        *base,
        tuple(by_model),
        chosen,
        *tail,
        float(binary(test.evaluation).mean()),
        tuple(evaluations),
        tuple(continuous),
        final,
        platt,
        paired,
        sample.permissions,
        governance,
    )


@dataclass(frozen=True)
class PredictivePacket:
    asset: str
    horizon: int
    experiment: str | None
    blockers: tuple[str, ...]
    probability: None = None


def release_packet(asset, horizon, experiment=None, permissions=frozenset()):
    """No probability until release evidence is implemented and independently approved."""
    if experiment is None or not experiment.scope or not experiment.scope <= permissions:
        return PredictivePacket(
            asset, horizon, None, ("Required approved research or source permission unavailable",)
        )
    from cryptorisk.intelligence.research import CODES
    from cryptorisk.onchain.sources import SPECS

    if (
        asset not in CODES
        or experiment.dataset
        not in (
            {SPECS[CODES[asset]].dataset, VENUE_DATASET}
            if asset == "SOL"
            else {SPECS[CODES[asset]].dataset}
        )
        or horizon != experiment.horizon
    ):
        return PredictivePacket(
            asset, horizon, None, ("Experiment identity does not match asset or horizon",)
        )
    reasons = ("Retrospective archive research",) if experiment.basis == Basis.LATEST else ()
    return PredictivePacket(asset, horizon, experiment.identity, (*reasons, *experiment.blockers))


def artifact_fingerprint(experiment):
    """In-process, schema-bound identity. No arbitrary file loading or deserialization."""
    return sha256(
        repr(
            (
                VERSION,
                experiment.identity,
                experiment.model,
                experiment.platt,
                experiment.validation_scores,
                experiment.blockers,
            )
        ).encode()
    ).hexdigest()
