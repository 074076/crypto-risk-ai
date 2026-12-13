"""Paired exploratory comparisons using frozen chronological boundaries."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime

import numpy as np
from scipy.special import expit

from cryptorisk.onchain.contracts import DAY
from cryptorisk.predictive.evaluate import (
    FLOOR,
    _logistic,
    binary,
    classification,
    fit,
    paired_block_interval,
    probability_metrics,
    split,
)
from cryptorisk.predictive.history import ASSETS, HORIZONS, TRAIN_SCOPE, VENUE_DATASET, fingerprint
from cryptorisk.predictive.panels import (
    INDEX_FAMILIES,
    REGIME_FEATURES,
    build_decision_panel,
    build_panel,
)
from cryptorisk.predictive.robustness import boosted_stumps, calibration_audit

VERSION = "matched-validation-frozen-v3"
THRESHOLDS = (0.0, 0.025, 0.05, 0.10, 0.15)
COUNTS = {
    "technical": 5,
    "sentiment": 2,
    "blockchain": 2,
    "macro": 1,
    "derivatives": 1,
    "venue_ohlcv": 3,
    "macro_release": 3,
    "regime": len(REGIME_FEATURES),
    **dict.fromkeys(INDEX_FAMILIES, 1),
}


@dataclass(frozen=True)
class Selective:
    threshold: float
    either: int
    low_margin_only: int
    outside_domain_only: int
    both: int
    stats: object
    gross: float | None
    net: float | None
    drawdown: float | None


def risk_coverage(rows, odds, domain, threshold):
    if len(rows) != len(odds) or len(rows) != len(domain) or threshold not in THRESHOLDS:
        raise ValueError("Invalid risk-coverage inputs")
    y = binary(rows)
    low = np.abs(np.asarray(odds) - 0.5) < threshold
    outside = ~np.asarray(domain, dtype=bool)
    selected = tuple(
        int(p >= 0.5) if not blocked else None
        for p, blocked in zip(odds, low | outside, strict=True)
    )
    active = tuple(row for row, decision in zip(rows, selected, strict=True) if decision == 1)
    gross = net = dd = None
    if active:
        gross = float(np.prod([1 + float(r.label.gross) for r in active]) - 1)
        net = float(np.prod([1 + float(r.label.net) for r in active]) - 1)
        if all(len(r.label.equity_path) == (r.label.exit - r.label.entry).days + 1 for r in active):
            if any(a.label.exit > b.label.entry for a, b in zip(active, active[1:], strict=False)):
                raise ValueError("Overlapping positions cannot be valued as sequential trades")
            values = {rows[0].feature.decision: 1.0}
            cash = 1.0
            cursor = rows[0].feature.decision
            for row in active:
                target = row.label
                while cursor < target.entry:
                    values[cursor] = cash
                    cursor += DAY
                for i, value in enumerate(target.equity_path):
                    values[target.entry + i * DAY] = cash * float(value)
                cash = values[target.exit]
                cursor = target.exit + DAY
            while cursor <= rows[-1].label.exit:
                values[cursor] = cash
                cursor += DAY
            equity = np.r_[1.0, tuple(values.values())]
            dd = float(np.max(1 - equity / np.maximum.accumulate(equity)))
    return Selective(
        threshold,
        int(sum(low | outside)),
        int(sum(low & ~outside)),
        int(sum(outside & ~low)),
        int(sum(low & outside)),
        classification(y, selected),
        gross,
        net,
        dd,
    )


@dataclass(frozen=True)
class RegimeResult:
    regime: str
    state: str
    count: int
    brier: float | None
    baseline_brier: float | None
    accuracy: float | None


def regime_audit(states, actual, odds, baseline):
    actual, odds, baseline = map(np.asarray, (actual, odds, baseline))
    if not len(states) == len(actual) == len(odds) == len(baseline):
        raise ValueError("Regime observations must align to the evaluation dates")
    observations = tuple(dict(row) for row in states)
    output = []
    for name in REGIME_FEATURES:
        labels = np.array([row.get(name, "Insufficient evidence") for row in observations])
        for state in ("Supported", "Mixed", "Contradicted", "Insufficient evidence"):
            mask = labels == state
            count = int(mask.sum())
            keep = (
                count >= FLOOR and len(set(actual[mask])) == 2 and state != "Insufficient evidence"
            )
            output.append(
                RegimeResult(
                    name,
                    state,
                    count,
                    float(np.mean((actual[mask] - odds[mask]) ** 2)) if keep else None,
                    float(np.mean((actual[mask] - baseline[mask]) ** 2)) if keep else None,
                    float(np.mean(actual[mask] == (odds[mask] >= 0.5))) if keep else None,
                )
            )
    return tuple(output)


def adjust_familywise(values, *, budget):
    """Fixed Bonferroni budget covering all registered runs, even when run separately."""
    if budget < len(values) or any(p is not None and not 0 <= p <= 1 for p in values):
        raise ValueError("Invalid fixed testing budget or probability")
    return tuple(None if p is None else min(1.0, p * budget) for p in values)


def paired_block_pvalue(losses, block=4):
    """Exploratory two-sided paired sign permutation under symmetric independent blocks."""
    if len(losses) < 40:
        return None
    totals = np.add.reduceat(losses, np.arange(0, len(losses), block))
    signs = np.random.default_rng(17).choice((-1, 1), size=(4095, len(totals)))
    return float((1 + np.sum(np.abs(signs @ totals) >= abs(totals.sum()))) / 4096)


@dataclass(frozen=True)
class Model:
    name: str
    brier: float
    log_loss: float
    classification: object
    reliability: tuple
    validation_coverage: tuple[Selective, ...]
    test_at_frozen_threshold: Selective
    calibration_intercept_slope: tuple[float, float] | None
    by_regime: tuple[RegimeResult, ...] = ()


@dataclass(frozen=True)
class Comparison:
    families: tuple[str, ...]
    matched: int
    cohorts: tuple
    models: tuple[Model, ...] = ()
    paired_intervals: tuple = ()
    blocker: str | None = None
    expected_decisions: int = 0
    eligible_fraction: float = 0.0
    historical_folds: tuple = ()
    release_eligible: bool = False
    exploratory_pvalue: float | None = None
    familywise_pvalue: float | None = None


def probability(train, labels, sample):
    mean, scale = train.mean(axis=0), train.std(axis=0)
    scale = np.where(scale < 1e-12, 1, scale)
    design = np.column_stack((np.ones(len(train)), (train - mean) / scale))
    z = (sample - mean) / scale
    beta = np.asarray(_logistic(design, labels, 0.1))
    return expit(beta[0] + z @ beta[1:]), np.max(np.abs(z), axis=1) <= 4


def chronological_folds(dates, vectors, years):
    results = []
    for year in years:
        lower = datetime(year, 1, 1, tzinfo=UTC)
        upper = lower.replace(year=year + 1)
        partition = split(dates, lower, upper)
        train, test = partition.train, partition.evaluation
        eligible = min(len(train), len(test)) >= FLOOR and len(set(binary(train))) == 2
        pair = None
        if eligible:
            x, z = (
                np.asarray([vectors[r.feature.decision] for r in rows], dtype=float)
                for rows in (train, test)
            )
            y, actual = binary(train), binary(test)
            pair = tuple(
                probability_metrics(actual, probability(x[:, :width], y, z[:, :width])[0])[0]
                for width in (5, None)
            )
        results.append((year, len(train), len(test), partition.purged, pair))
    return tuple(results)


def boundaries(panel):
    if panel.sample.instrument == VENUE_DATASET:
        return datetime(2025, 1, 1, tzinfo=UTC), datetime(2025, 11, 1, tzinfo=UTC)
    return datetime(2022, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)


def validation_families(panel):
    """Freeze the eligible family set solely on matched train and validation data."""
    calibration, holdout = boundaries(panel)
    available = []
    for family in panel.families:
        dates = tuple(
            row
            for row, extra in zip(panel.sample.examples, panel.features, strict=True)
            if row.label.exit < holdout and sum(f.family == family for f in extra) == COUNTS[family]
        )
        part = split(dates, calibration, holdout)
        if (
            len(part.train) >= 30
            and len(part.evaluation) >= FLOOR
            and len(set(binary(part.train))) == 2
        ):
            available.append(family)
    return tuple(available)


def comparison(panel, families, *, match=None, advanced=False):
    required = families if match is None else match
    dates, vectors, states = [], {}, {}
    for row, extra in zip(panel.sample.examples, panel.features, strict=True):
        if any(sum(f.family == family for f in extra) != COUNTS[family] for family in required):
            continue
        dates.append(row)
        states[row.feature.decision] = tuple(
            (f.name, f.quality) for f in extra if f.family == "regime"
        )
        vectors[row.feature.decision] = (
            *row.feature.values,
            *(f.value for f in extra if f.family in families),
        )
    sol = panel.sample.instrument == VENUE_DATASET
    calibration, holdout = boundaries(panel)
    end = max(holdout + DAY, panel.sample.end + DAY)
    val, test = split(dates, calibration, holdout), split(dates, holdout, end)
    partitions = (val.train, val.evaluation, test.evaluation)
    cohorts = tuple(
        (
            len(rows),
            rows[0].feature.decision.date().isoformat() if rows else None,
            rows[-1].feature.decision.date().isoformat() if rows else None,
        )
        for rows in partitions
    )
    expected = max(0, (panel.sample.end - panel.sample.start).days - panel.sample.horizon)
    fraction = len(dates) / expected if expected else 0.0
    if (
        len(val.train) < 30
        or min(len(val.evaluation), len(test.evaluation)) < FLOOR
        or len(set(binary(val.train))) != 2
    ):
        return Comparison(
            families,
            len(dates),
            cohorts,
            blocker="Insufficient matched chronological outcomes or training classes",
            expected_decisions=expected,
            eligible_fraction=fraction,
        )
    y = binary(val.train)
    evaluation = (*val.evaluation, *test.evaluation)
    target = binary(test.evaluation)
    boundary = len(val.evaluation)
    reports, losses = [], []
    baseline = None
    test_context = tuple(states[r.feature.decision] for r in test.evaluation)
    expanded_odds = stump_odds = expanded_domain = None
    for name, width in (
        ("price-only", 5),
        ("expanded", None),
        ("boosted stumps", None),
        ("fixed probability ensemble", None),
        ("prevalence", 0),
        ("always-up", -1),
        ("always-down", -2),
        *(
            (name, -3)
            for name in ("momentum", "moving-average", "mean-reversion", "volatility-conditioned")
            if advanced
        ),
    ):
        if width is None and not families:
            continue
        if width is None or width > 0:
            train = np.asarray(
                [vectors[r.feature.decision][:width] for r in val.train], dtype=float
            )
            design = np.asarray(
                [vectors[r.feature.decision][:width] for r in evaluation], dtype=float
            )
            if name == "fixed probability ensemble":
                odds, domain = (expanded_odds + stump_odds) / 2, expanded_domain
            elif name == "boosted stumps":
                odds, domain = boosted_stumps(train, y).predict(design), expanded_domain
                stump_odds = odds
            else:
                odds, domain = probability(train, y, design)
                if name == "expanded":
                    expanded_odds, expanded_domain = odds, domain
        elif width == -3:
            established = fit(name, val.train)
            odds = established.predict(
                np.asarray([r.feature.values for r in evaluation], dtype=float)
            )
            domain = np.ones(len(evaluation), dtype=bool)
        else:
            odds = np.full(len(evaluation), {0: float(y.mean()), -1: 1.0, -2: 0.0}[width])
            domain = np.ones(len(evaluation), dtype=bool)
        p = odds[boundary:]
        brier, loss, bins = probability_metrics(target, p)
        if baseline is None:
            baseline = p
        reports.append(
            Model(
                name,
                brier,
                loss,
                classification(target, (p >= 0.5).astype(int)),
                bins,
                tuple(
                    risk_coverage(val.evaluation, odds[:boundary], domain[:boundary], t)
                    for t in THRESHOLDS
                ),
                risk_coverage(test.evaluation, p, domain[boundary:], 0.10),
                calibration_audit(target, p),
                regime_audit(test_context, target, p, baseline) if advanced else (),
            )
        )
        losses.append((target - p) ** 2)
    paired = (
        tuple(
            (block, paired_block_interval(losses[0] - losses[1], block=block)) for block in (4, 8)
        )
        if families
        else ()
    )
    folds = (
        chronological_folds(dates, vectors, (2022, 2023, 2024) if sol else (2019, 2020, 2021))
        if advanced
        else ()
    )
    return Comparison(
        families,
        len(dates),
        cohorts,
        tuple(reports),
        paired,
        expected_decisions=expected,
        eligible_fraction=fraction,
        historical_folds=folds,
        exploratory_pvalue=paired_block_pvalue(losses[0] - losses[1]) if families else None,
    )


def training_panel(panel):
    """Keep previously approved Phase 10 price-derived baselines and enforce source grants."""
    from cryptorisk.predictive.source_permissions import Use, permits_witness

    blocked = set()
    rows = []
    for row in panel.features:
        available = []
        for feature in row:
            if feature.family in {"technical", "venue_ohlcv"} or all(
                permits_witness(witness, Use.TRAIN) for witness in feature.witnesses
            ):
                available.append(feature)
            else:
                blocked.add(feature.family)
        rows.append(tuple(available))
    return replace(panel, features=tuple(rows), training_blocked=tuple(sorted(blocked)))


def evaluate_families(research, protocol, *, venue=(), panel_claim=None, advanced=False):
    if TRAIN_SCOPE not in research.permissions:
        raise ValueError("Explicit noncommercial fitting authorization required")
    builder = build_decision_panel if advanced else build_panel
    panel = training_panel(builder(research, protocol, venue=venue, claim=panel_claim))
    pairs = tuple(comparison(panel, (family,), advanced=advanced) for family in panel.families)
    supported = validation_families(panel)
    combined = ()
    if len(supported) > 1:
        combined = (
            comparison(panel, supported, advanced=advanced),
            *(
                comparison(
                    panel,
                    tuple(f for f in supported if f != removed),
                    match=supported,
                    advanced=advanced,
                )
                for removed in supported
            ),
        )
    reports = (*pairs, *combined)
    # Reserve the full asset/horizon/family and leave-one-out search, across both panel modes.
    budget = 2 * len(ASSETS) * len(HORIZONS) * (2 * len(COUNTS) + 1)
    adjusted = adjust_familywise(tuple(row.exploratory_pvalue for row in reports), budget=budget)
    return (
        fingerprint(
            VERSION, panel.identity, THRESHOLDS, np.__version__, advanced, supported, budget
        ),
        panel,
        tuple(replace(row, familywise_pvalue=p) for row, p in zip(reports, adjusted, strict=True)),
    )
