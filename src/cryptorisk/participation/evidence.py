"""Predeclared participant and positioning hypotheses with applicability checks."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from cryptorisk.participation import VERSION
from cryptorisk.participation.contracts import DERIVATIVES, Kind, Observation, utc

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
        (
            up("daily funding", "0.0003"),
            up("OI quantity change", "0.03"),
            down("derivatives price return"),
        ),
        ("Liquidity", "Long executions"),
    ),
    Hypothesis(
        "Short squeeze vulnerability",
        (
            down("daily funding", "-0.0003"),
            up("OI quantity change", "0.03"),
            up("derivatives price return"),
        ),
        ("Liquidity", "Short executions"),
    ),
    Hypothesis(
        "Observed squeeze candidate",
        (
            up("derivatives price return", "0.02"),
            down("OI quantity change", "-0.03"),
            up("short liquidation execution notional"),
        ),
        ("Sample completeness", "Order book"),
        ALTERNATIVES + ("Voluntary closure", "Contract migration"),
    ),
    Hypothesis(
        "Observed long squeeze candidate",
        (
            down("derivatives price return", "-0.02"),
            down("OI quantity change", "-0.03"),
            up("long liquidation execution notional"),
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
            up("derivatives price return"),
            up("derivatives/spot turnover", "2"),
            up("derivatives taker imbalance", "0.1"),
        ),
        ("Verified lead-lag",),
    ),
    Hypothesis(
        "Spot-heavy rising activity",
        (
            up("spot price return"),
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
        (up("spot price return"), down("spot volume change")),
        ("Spot taker imbalance", "Liquidity"),
    ),
    Hypothesis(
        "Falling prices / rising exposure",
        (down("derivatives price return"), up("OI quantity change")),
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
        (up("derivatives price return"), up("OI quantity change")),
        ("Funding", "Basis", "Positioning", "Volume"),
    ),
    Hypothesis(
        "Rising prices / falling exposure",
        (up("derivatives price return"), down("OI quantity change")),
        ("Funding", "Executed short liquidations", "Volume"),
        ALTERNATIVES + ("Voluntary closure",),
    ),
    Hypothesis(
        "Falling prices / falling exposure",
        (down("derivatives price return"), down("OI quantity change")),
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
    coverage: tuple[str, ...] = ()


MARKET_COMPARISONS = {
    "Rising prices / weakening spot activity",
    "Derivatives-heavy rising activity",
    "Spot-heavy rising activity",
}
PRODUCT_COMPARISONS = {
    "Positive alignment",
    "Negative alignment",
    "Negative attention / positive product flows",
    "Positive attention / negative product flows",
}
CROWDING = {"Crowded long", "Crowded short"}


def evaluate(
    definition,
    facts: tuple[Observation, ...],
    cutoff,
    *,
    max_age=timedelta(days=2),
    historical_anchor=None,
):
    cutoff = utc(cutoff)
    anchor = utc(historical_anchor) if historical_anchor is not None else cutoff
    if anchor > cutoff or max_age < timedelta():
        raise ValueError("Invalid evidence anchor")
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
            if row.metric
            in {
                "product flow",
                "short liquidation execution notional",
                "long liquidation execution notional",
            }
            else "fraction"
        )
        and row.clock.visible(cutoff)
        and timedelta() <= anchor - row.clock.observed <= max_age
        and (
            row.clock.receipt.origin == "synthetic"
            or row.clock.inputs
            or (
                row.metric == "product flow"
                and row.instrument.kind == Kind.FUND
                and row.population == "reported covered product"
                and row.clock.published
            )
            or (
                row.metric.endswith("liquidation execution notional")
                and row.population == "verified within-window executions"
            )
            or (
                row.metric == "attention change"
                and row.population == "independent attention sample"
            )
        )
    ]
    scopes = {
        (
            r.instrument.asset,
            r.instrument.quote,
            r.clock.observed,
            r.interval,
            r.clock.receipt.origin == "synthetic",
        )
        for r in eligible
    }
    venues = {r.instrument.venue for r in eligible}
    futures = {r.instrument for r in eligible if r.instrument.kind in DERIVATIVES}
    spot = {r.instrument for r in eligible if r.instrument.kind == Kind.SPOT}
    methodologies = {r.methodology for r in eligible if r.clock.receipt.origin != "synthetic"}
    if definition.name in PRODUCT_COMPARISONS:
        compatible = not futures and all(
            r.instrument.kind == Kind.FUND
            if r.metric == "product flow"
            else r.population == "independent attention sample"
            or r.clock.receipt.origin == "synthetic"
            for r in eligible
        )
    else:
        compatible = (
            len(venues) <= 1 and len(futures) <= 1 and len(spot) <= 1 and len(methodologies) <= 1
        )
        if definition.name not in MARKET_COMPARISONS:
            compatible = compatible and all(r.instrument.kind in DERIVATIVES for r in eligible)
        underlying = {
            revision.instrument
            for r in eligible
            for revision in r.revisions
            if revision.instrument.kind in DERIVATIVES
        }
        witnessed_venues = {revision.instrument.venue for r in eligible for revision in r.revisions}
        compatible = compatible and len(underlying) <= 1 and len(witnessed_venues) <= 1
    if len(scopes) > 1 or not compatible:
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
    elif (
        definition.name in CROWDING and eligible and eligible[0].clock.receipt.origin != "synthetic"
    ):
        funding = inputs.get("funding streak")
        direction = 1 if definition.name == "Crowded long" else -1
        sustained = (
            funding is not None
            and funding.instrument == eligible[0].instrument
            and funding.clock.observed == eligible[0].clock.observed
            and funding.clock.visible(cutoff)
            and funding.value * direction >= 3
            and funding.clock.inputs
            and funding.unit == "events"
        )
        if sustained:
            support.append(f"Funding streak {funding.value} events")
            eligible.append(funding)
        else:
            missing.append("Three contiguous same-sign settled funding events")
        state = "Supporting observable evidence" if sustained else "Limited evidence"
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
        tuple(dict.fromkeys(w.revision for row in eligible for w in row.revisions)),
        coverage=tuple(
            sorted(
                {
                    f"{w.instrument.symbol} · {w.receipt.origin} · {w.receipt.source}"
                    for row in eligible
                    for w in row.revisions
                }
            )
        ),
    )
