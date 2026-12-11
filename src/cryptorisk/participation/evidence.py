"""Predeclared participant and positioning hypotheses with applicability checks."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from cryptorisk.participation import VERSION
from cryptorisk.participation.contracts import Observation, utc

ALTERNATIVES = ("Hedging", "Arbitrage", "Inventory or defensive exposure")
D = Decimal


@dataclass(frozen=True)
class Rule:
    metric: str
    direction: int
    threshold: Decimal


@dataclass(frozen=True)
class Hypothesis:
    name: str
    rules: tuple[Rule, ...]
    corroboration: tuple[str, ...]
    alternatives: tuple[str, ...] = ALTERNATIVES


def up(metric, threshold="0"):
    return Rule(metric, 1, D(threshold))


def down(metric, threshold="0"):
    return Rule(metric, -1, D(threshold))


REGISTRY = (
    Hypothesis(
        "Crowded long",
        (up("daily funding", "0.0003"), up("OI quantity change", "0.03"), up("premium")),
        ("Top-trader position ratio", "Liquidity"),
    ),
    Hypothesis(
        "Crowded short",
        (down("daily funding", "-0.0003"), up("OI quantity change", "0.03"), down("premium")),
        ("Top-trader position ratio", "Liquidity"),
    ),
    Hypothesis(
        "Long squeeze vulnerability",
        (up("daily funding", "0.0003"), up("OI quantity change", "0.03"), down("price return")),
        ("Liquidity", "Long executions"),
    ),
    Hypothesis(
        "Short squeeze vulnerability",
        (down("daily funding", "-0.0003"), up("OI quantity change", "0.03"), up("price return")),
        ("Liquidity", "Short executions"),
    ),
    Hypothesis(
        "Observed squeeze candidate",
        (
            up("price return", "0.02"),
            down("OI quantity change", "-0.03"),
            up("short liquidation execution notional"),
        ),
        ("Sample completeness", "Order book"),
        ALTERNATIVES + ("Voluntary closure", "Contract migration"),
    ),
    Hypothesis(
        "Deleveraging candidate",
        (down("OI quantity change", "-0.03"),),
        ("Completed forced executions",),
        ALTERNATIVES + ("Expiry", "Migration", "Voluntary closure"),
    ),
    Hypothesis(
        "Derivatives-heavy rising activity",
        (
            up("price return"),
            up("derivatives/spot turnover", "2"),
            up("derivatives taker imbalance", "0.1"),
        ),
        ("Verified lead-lag",),
    ),
    Hypothesis(
        "Spot-heavy rising activity",
        (
            up("price return"),
            down("derivatives/spot turnover", "1"),
            up("spot taker imbalance", "0.1"),
        ),
        ("Verified lead-lag",),
    ),
    Hypothesis(
        "Cascade vulnerability",
        (
            up("OI quantity change", "0.03"),
            up("volatility expansion", "0.25"),
            down("depth change", "-0.2"),
        ),
        ("Observed liquidations", "Maintenance margin distribution"),
    ),
    Hypothesis(
        "Negative attention / positive product flows",
        (down("attention change"), up("product flow")),
        ("Search coverage", "Official creations"),
    ),
    Hypothesis(
        "Positive attention / negative product flows",
        (up("attention change"), down("product flow")),
        ("Search coverage", "Official redemptions"),
    ),
    Hypothesis(
        "Rising prices / weakening spot activity",
        (up("price return"), down("spot volume change")),
        ("Spot taker imbalance", "Liquidity"),
    ),
    Hypothesis(
        "Falling prices / rising exposure",
        (down("price return"), up("OI quantity change")),
        ("Funding", "Basis", "Positioning", "Volume"),
    ),
    Hypothesis(
        "Positive alignment", (up("attention change"), up("product flow")), ("Broad coverage",)
    ),
    Hypothesis(
        "Negative alignment", (down("attention change"), down("product flow")), ("Broad coverage",)
    ),
    Hypothesis(
        "Rising prices / rising exposure",
        (up("price return"), up("OI quantity change")),
        ("Funding", "Basis", "Positioning", "Volume"),
    ),
    Hypothesis(
        "Rising prices / falling exposure",
        (up("price return"), down("OI quantity change")),
        ("Funding", "Executed short liquidations", "Volume"),
        ALTERNATIVES + ("Voluntary closure",),
    ),
    Hypothesis(
        "Falling prices / falling exposure",
        (down("price return"), down("OI quantity change")),
        ("Funding", "Executed long liquidations", "Volume"),
        ALTERNATIVES + ("Expiry", "Voluntary closure"),
    ),
)


@dataclass(frozen=True)
class Assessment:
    name: str
    state: str
    supported: tuple[str, ...]
    contradictory: tuple[str, ...]
    missing: tuple[str, ...]
    corroboration: tuple[str, ...]
    alternatives: tuple[str, ...]
    confirmation: datetime | None
    revisions: tuple[str, ...]
    version: str = VERSION


def evaluate(definition, facts: tuple[Observation, ...], cutoff, *, max_age=timedelta(days=2)):
    cutoff = utc(cutoff)
    inputs = {o.metric: o for o in facts}
    if len(inputs) != len(facts):
        raise ValueError("Duplicate evidence metrics")
    required = [inputs.get(rule.metric) for rule in definition.rules]
    eligible = [
        row
        for row in required
        if row is not None
        and row.interval is not None
        and row.unit
        == (
            row.instrument.quote
            if row.metric in {"product flow", "short liquidation execution notional"}
            else "fraction"
        )
        and row.clock.visible(cutoff)
        and timedelta() <= cutoff - row.clock.observed <= max_age
    ]
    scopes = {
        (
            r.instrument.asset,
            r.instrument.quote,
            r.clock.observed,
            r.interval,
            r.clock.receipt.origin,
        )
        for r in eligible
    }
    if len(scopes) > 1:
        return Assessment(
            definition.name,
            "Insufficient evidence",
            (),
            (),
            ("Incomparable observation scopes",),
            definition.corroboration,
            definition.alternatives,
            None,
            (),
        )
    support, contradiction, missing = [], [], []
    for rule, row in zip(definition.rules, required, strict=True):
        if row not in eligible:
            missing.append(rule.metric)
        else:
            passes = (
                (row.value - rule.threshold) * rule.direction > 0
                if not rule.threshold
                else (row.value - rule.threshold) * rule.direction >= 0
            )
            (support if passes else contradiction).append(f"{rule.metric} {row.value} {row.unit}")
    if missing:
        state = "Limited evidence" if support or contradiction else "Insufficient evidence"
    elif contradiction:
        state = "Mixed evidence" if support else "Contradictory evidence"
    else:
        state = "Supporting observable evidence"
    return Assessment(
        definition.name,
        state,
        tuple(support),
        tuple(contradiction),
        tuple(missing),
        definition.corroboration,
        definition.alternatives,
        max((r.clock.available for r in eligible), default=None),
        tuple(r.clock.revision for r in eligible),
    )
