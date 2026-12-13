"""Transparent multi-label regime rules and retrospective analogue studies."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import mean, median, stdev

from cryptorisk.intelligence.indices import Normalized, normalize
from cryptorisk.intelligence.universe import Basis
from cryptorisk.onchain.contracts import DAY, ONE, ZERO
from cryptorisk.quant.analytics import drawdown

D = Decimal
VERSION = "regimes-v2"


@dataclass(frozen=True)
class Test:
    feature: str
    threshold: Decimal
    direction: int
    percentile: bool = False


def up(name, value, percentile=False):
    return Test(name, D(value), 1, percentile)


def down(name, value, percentile=False):
    return Test(name, D(value), -1, percentile)


RULES = {
    "Bullish expansion": (up("trend", ".02"), up("momentum", ".02")),
    "Bearish contraction": (down("trend", "-.02"), down("momentum", "-.02")),
    "Sideways consolidation": (
        up("trend", "-.02"),
        down("trend", ".02"),
        up("momentum", "-.02"),
        down("momentum", ".02"),
    ),
    "High-volatility uncertainty": (up("volatility", 80, True),),
    "Low-volatility compression": (down("volatility", 20, True),),
    "Risk-on environment": (up("breadth", ".2"), up("momentum", ".02")),
    "Risk-off environment": (down("breadth", "-.2"), down("momentum", "-.02")),
    "Potential accumulation": (
        up("trend", "-.02"),
        down("trend", ".02"),
        down("sell_imbalance", "-.15"),
        up("etf_flow", ".01"),
    ),
    "Potential distribution": (
        up("trend", "-.02"),
        down("trend", ".02"),
        up("sell_imbalance", ".15"),
        down("etf_flow", "-.01"),
    ),
    "Deleveraging": (down("oi", "-.05"), down("momentum", "-.02")),
    "Speculative overheating": (up("rsi", 70), up("funding", 80, True), up("oi", ".05")),
    "Recovery": (up("drawdown", ".15"), up("momentum", ".04")),
}


@dataclass(frozen=True)
class Regime:
    name: str
    state: str
    supporting: tuple[Test, ...]
    contradictory: tuple[Test, ...]
    missing: tuple[Test, ...]
    evidence: tuple[Normalized, ...]
    scope: str


def classify(panel, asset, *, rules=None):
    rules = RULES if rules is None else rules
    if set(rules) != set(RULES) or any(
        len(rule) > 12
        or not rule
        or any(t.direction not in {-1, 1} or not t.threshold.is_finite() for t in rule)
        for rule in rules.values()
    ):
        raise ValueError("Supply one bounded predicate set for each registered regime")
    findings = []
    for name, rule in rules.items():
        support, conflict, missing = [], [], []
        for test in rule:
            if test.feature not in panel:
                missing.append(test)
                continue
            observation = panel[test.feature]
            if test.percentile and observation.variation == "constant sample":
                missing.append(test)
                continue
            value = observation.score if test.percentile else observation.feature.value
            (support if (value - test.threshold) * test.direction >= ZERO else conflict).append(
                test
            )
        state = (
            "Insufficient evidence"
            if missing
            else "Mixed"
            if support and conflict
            else "Supported"
            if support
            else "Contradicted"
        )
        evidence = tuple(
            panel[key] for key in dict.fromkeys(x.feature for x in rule) if key in panel
        )
        findings.append(
            Regime(name, state, tuple(support), tuple(conflict), tuple(missing), evidence, asset)
        )
    return tuple(findings)


ANALOGUE_FEATURES = ("momentum", "volatility", "drawdown")


@dataclass(frozen=True)
class Episode:
    reference: datetime
    exit: datetime
    distance: Decimal
    differences: tuple[tuple[str, Decimal], ...]
    performance: Decimal
    drawdown: Decimal
    volatility: Decimal
    revisions: tuple[str, ...]
    feature_witnesses: tuple[Normalized, ...]


@dataclass(frozen=True)
class Analogues:
    episodes: tuple[Episode, ...]
    benchmark: Decimal | None
    matched_benchmark: Decimal | None
    nonoverlapping_benchmark: int
    examined: int
    missing: int
    excluded_overlap: int
    reason: str | None
    matched_count: int = 0
    reference_witnesses: tuple[Normalized, ...] = ()

    @property
    def selected_outcomes(self):
        values = tuple(e.performance for e in self.episodes)
        if not values:
            return None
        return OutcomeDistribution(
            len(values),
            mean(values),
            median(values),
            stdev(values) if len(values) > 1 else None,
            min(values),
            max(values),
            D(sum(v > ZERO for v in values)) / len(values),
            tuple(sorted(v for v in values if v < ZERO)),
        )


@dataclass(frozen=True)
class OutcomeDistribution:
    count: int
    mean: Decimal
    median: Decimal
    sample_sd: Decimal | None
    minimum: Decimal
    maximum: Decimal
    positive_share: Decimal
    negative_outcomes: tuple[Decimal, ...]


def analogues(research, asset, end, *, horizon=14, limit=5, window=90, extended=False):
    """Same fixed feature mask and complete outcomes for candidates and baselines."""
    from cryptorisk.intelligence.research import volatility

    if horizon not in {7, 14, 30} or not 1 <= limit <= 10:
        raise ValueError("Unsupported analogue research horizon or limit")
    if research.cutoff.basis != Basis.LATEST:
        return Analogues(
            (), None, None, 0, 0, 0, 0, "Analogue outcomes require the retrospective research view"
        )
    panel = research.feature_panel(asset, end, 730)
    marks = research.closes(asset)
    subset = {name: panel[name] for name in ANALOGUE_FEATURES}
    reference = {name: normalize(name, rows, end, window) for name, rows in subset.items()}
    if extended:
        # Fix the mask using the reference boundary alone. Require that same
        # mask for every candidate, regardless of subsequent returns.
        for name in ("sentiment", "funding", "real_yield", "liquidity_change"):
            value = normalize(name, panel[name], end, window)
            if value is not None:
                subset[name], reference[name] = panel[name], value
    if not all(reference.values()):
        return Analogues((), None, None, 0, 0, 0, 0, "Full reference feature coverage required")
    candidates = []
    missing = 0
    evaluated = 0
    for offset in range(365, horizon, -1):
        date = end - offset * DAY
        evaluated += 1
        normalized = {name: normalize(name, rows, date, window) for name, rows in subset.items()}
        path = tuple(marks.get(date + i * DAY) for i in range(horizon + 1))
        if not all(normalized.values()) or not all(path):
            missing += 1
            continue
        differences = tuple(
            (name, normalized[name].score - reference[name].score) for name in subset
        )
        distance = sum((abs(difference) for _, difference in differences), ZERO) / len(subset)
        values = tuple(p.value for p in path)
        candidates.append(
            (
                Episode(
                    date,
                    path[-1].end,
                    distance,
                    differences,
                    values[-1] / values[0] - ONE,
                    drawdown(values).maximum,
                    volatility(values),
                    tuple(p.revision for p in path),
                    tuple(normalized.values()),
                ),
                (normalized["momentum"].feature.value >= ZERO)
                == (reference["momentum"].feature.value >= ZERO),
            )
        )
    selected = []
    benchmark, matched = [], []
    for episode, same_trend in candidates:
        if not benchmark or benchmark[-1].exit <= episode.reference:
            benchmark.append(episode)
        if same_trend and (not matched or matched[-1].exit <= episode.reference):
            matched.append(episode)
    overlaps = 0
    for episode, _ in sorted(candidates, key=lambda item: (item[0].distance, item[0].reference)):
        if any(
            episode.reference < picked.exit and picked.reference < episode.exit
            for picked in selected
        ):
            overlaps += 1
            continue
        selected.append(episode)
    return Analogues(
        tuple(selected[:limit]),
        mean(e.performance for e in benchmark) if len(benchmark) >= 10 else None,
        mean(e.performance for e in matched) if len(matched) >= 10 else None,
        len(benchmark),
        evaluated,
        missing,
        overlaps,
        None if selected else "No eligible complete nonoverlapping outcome",
        len(matched),
        tuple(reference.values()),
    )


def transition(previous, current):
    """Require two complete, opposing directional regimes at the compared boundaries."""
    direction = {"Bullish expansion", "Bearish contraction", "Sideways consolidation"}
    left = {r.name for r in previous if r.name in direction and r.state == "Supported"}
    right = {r.name for r in current if r.name in direction and r.state == "Supported"}
    if len(left) == len(right) == 1:
        a, b = next(iter(left)), next(iter(right))
        return f"Persisted: {a}" if a == b else f"Observed transition: {a} → {b}"
    return "Directional transition unclassified"
