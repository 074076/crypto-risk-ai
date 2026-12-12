"""Paired exploratory comparisons using frozen chronological boundaries."""

from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from scipy.special import expit

from cryptorisk.onchain.contracts import DAY
from cryptorisk.predictive.evaluate import (
    FLOOR,
    _logistic,
    binary,
    classification,
    paired_block_interval,
    probability_metrics,
    split,
)
from cryptorisk.predictive.history import TRAIN_SCOPE, VENUE_DATASET, fingerprint
from cryptorisk.predictive.panels import FAMILIES, build_panel
from cryptorisk.predictive.robustness import boosted_stumps, calibration_audit

VERSION = "matched-exploratory-comparison-v2"
THRESHOLDS = (0.0, 0.025, 0.05, 0.10, 0.15)
COUNTS = {
    "technical": 5,
    "sentiment": 2,
    "blockchain": 2,
    "macro": 1,
    "derivatives": 1,
    "venue_ohlcv": 3,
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
        wealth = np.r_[1.0, np.cumprod([1 + float(r.label.net) for r in active])]
        net = float(wealth[-1] - 1)
        dd = float(np.max(1 - wealth / np.maximum.accumulate(wealth)))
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
class Model:
    name: str
    brier: float
    log_loss: float
    classification: object
    reliability: tuple
    validation_coverage: tuple[Selective, ...]
    test_at_frozen_threshold: Selective
    calibration_intercept_slope: tuple[float, float] | None


@dataclass(frozen=True)
class Comparison:
    families: tuple[str, ...]
    matched: int
    cohorts: tuple
    models: tuple[Model, ...] = ()
    paired_intervals: tuple = ()
    blocker: str | None = None


def probability(train, labels, sample):
    mean, scale = train.mean(axis=0), train.std(axis=0)
    scale = np.where(scale < 1e-12, 1, scale)
    design = np.column_stack((np.ones(len(train)), (train - mean) / scale))
    z = (sample - mean) / scale
    beta = np.asarray(_logistic(design, labels, 0.1))
    return expit(beta[0] + z @ beta[1:]), np.max(np.abs(z), axis=1) <= 4


def comparison(panel, families, *, match=None):
    required = families if match is None else match
    dates, vectors = [], {}
    for row, extra in zip(panel.sample.examples, panel.features, strict=True):
        if any(sum(f.family == family for f in extra) != COUNTS[family] for family in required):
            continue
        dates.append(row)
        vectors[row.feature.decision] = (
            *row.feature.values,
            *(f.value for f in extra if f.family in families),
        )
    sol = panel.sample.instrument == VENUE_DATASET
    calibration = datetime(2025 if sol else 2022, 1, 1, tzinfo=UTC)
    holdout = datetime(2025, 11, 1, tzinfo=UTC) if sol else datetime(2024, 1, 1, tzinfo=UTC)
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
    if min(map(len, partitions)) < FLOOR or len(set(binary(val.train))) != 2:
        return Comparison(
            families,
            len(dates),
            cohorts,
            blocker="Insufficient matched chronological outcomes or training classes",
        )
    y = binary(val.train)
    evaluation = (*val.evaluation, *test.evaluation)
    target = binary(test.evaluation)
    boundary = len(val.evaluation)
    reports, losses = [], []
    expanded_odds = stump_odds = expanded_domain = None
    for name, width in (
        ("price-only", 5),
        ("expanded", None),
        ("boosted stumps", None),
        ("fixed probability ensemble", None),
        ("prevalence", 0),
        ("always-up", -1),
        ("always-down", -2),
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
        else:
            odds = np.full(len(evaluation), {0: float(y.mean()), -1: 1.0, -2: 0.0}[width])
            domain = np.ones(len(evaluation), dtype=bool)
        p = odds[boundary:]
        brier, loss, bins = probability_metrics(target, p)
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
    return Comparison(families, len(dates), cohorts, tuple(reports), paired)


def evaluate_families(research, protocol, *, venue=(), panel_claim=None):
    if TRAIN_SCOPE not in research.permissions:
        raise ValueError("Explicit noncommercial fitting authorization required")
    panel = build_panel(research, protocol, venue=venue, claim=panel_claim)
    pairs = tuple(comparison(panel, (family,)) for family in FAMILIES)
    supported = tuple(row.families[0] for row in pairs if not row.blocker)
    combined = ()
    if len(supported) > 1:
        combined = (
            comparison(panel, supported),
            *(
                comparison(panel, tuple(f for f in supported if f != removed), match=supported)
                for removed in supported
            ),
        )
    return (
        fingerprint(VERSION, panel.identity, THRESHOLDS, np.__version__),
        panel,
        (*pairs, *combined),
    )
