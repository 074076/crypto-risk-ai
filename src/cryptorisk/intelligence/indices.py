"""Versioned descriptive scores with past-only calibration and strict coverage."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median

from cryptorisk.intelligence.universe import Witness, valid
from cryptorisk.onchain.contracts import ONE, ZERO

D = Decimal
VERSION = "indices-v2"
WINDOWS = (90, 180, 365, 730)
HUNDRED = D(100)


@dataclass(frozen=True)
class Feature:
    name: str
    scope: str
    end: datetime
    value: Decimal
    unit: str
    witnesses: tuple[Witness, ...]


@dataclass(frozen=True)
class Method:
    unit: str
    family: str
    days: int = 1
    minimum: int = 30
    domain: tuple[Decimal, Decimal] | None = None
    cadence: str = "daily"


def fixed(unit, family, lower=0, upper=100, days=1):
    return Method(unit, family, days, domain=(D(lower), D(upper)))


METHODS = {
    "volatility": Method("fraction", "price"),
    "drawdown": Method("fraction", "price"),
    "downside": Method("fraction", "price"),
    "momentum": Method("fraction", "price"),
    "trend": Method("fraction", "price"),
    "rsi": fixed("points", "price"),
    "sentiment": fixed("points", "sentiment"),
    "funding": Method("fraction", "derivatives"),
    "oi": Method("fraction", "derivatives"),
    "premium": Method("fraction", "derivatives"),
    "sell_imbalance": fixed("fraction", "trade-side", -1, 1),
    "liquidations": Method("USD", "executions"),
    "search": Method("points", "public attention", 14, 12, cadence="weekly"),
    "social": Method("count", "public attention"),
    "small_turnover": Method("fraction", "trade sample"),
    "etf_flow": Method("fraction", "fund flows", 5, cadence="business"),
    "cftc": Method("fraction", "disclosures", 14, 12, cadence="weekly"),
    "inflation_acceleration": Method("percentage points", "inflation", 45, 12, cadence="monthly"),
    "real_yield": Method("percent", "rates", 5, cadence="business"),
    "unemployment": Method("percentage points", "labour", 45, 12, cadence="monthly"),
    "liquidity_change": Method("USD billion", "monetary liquidity", 8, 12, cadence="weekly"),
    "spread": Method("fraction", "execution liquidity"),
    "depth": Method("USD", "execution liquidity"),
    "peg": Method("fraction", "stablecoin"),
    "breadth": fixed("fraction", "universe", -1, 1),
    "above_average": fixed("fraction", "universe", 0, 1),
    "sector_participation": fixed("fraction", "sector coverage", 0, 1),
    "concentration": fixed("fraction", "capitalization", 0, 1),
}
UNAVAILABLE = {
    "search": "Eligible normalized historical search-interest series",
    "social": "Eligible representative social-attention history",
    "small_turnover": "Representative historical coverage beyond recent trade-size samples",
    "etf_flow": "Verified eligible reported net flows relative to beginning AUM",
    "cftc": "Compatible positioning series with verified publication vintages",
    "spread": "Eligible synchronized bid/ask observations",
    "depth": "Eligible comparable executable order-book depth",
    "liquidations": "Verified complete observed liquidation executions",
    "breadth": "Dated universe with at least 20 eligible assets and 80% return coverage",
    "above_average": "Eligible moving-average coverage for the dated breadth universe",
    "sector_participation": "Sufficient historical sector membership and comparable sector returns",
    "concentration": "Sufficient historical cross-sectional capitalization coverage",
}


@dataclass(frozen=True)
class Component:
    name: str
    weight: int
    direction: int = 1
    required: bool = True


@dataclass(frozen=True)
class Definition:
    code: str
    name: str
    parts: tuple[Component, ...]
    floor: Decimal = D(".8")
    independent_families: int = 2
    renormalize: bool = True
    divergence: bool = False

    def __post_init__(self):
        if (
            not self.parts
            or len(self.parts) > 12
            or len({p.name for p in self.parts}) != len(self.parts)
            or sum(p.weight for p in self.parts) != 100
            or any(
                type(p.weight) is not int
                or p.weight <= 0
                or p.direction not in {-1, 1}
                or p.name not in METHODS
                for p in self.parts
            )
            or not D(".8") <= self.floor <= ONE
            or not 1 <= self.independent_families <= len(self.parts)
        ):
            raise ValueError("Invalid experimental index definition")


C = Component
DEFINITIONS = (
    Definition(
        "IDX-01",
        "Market Risk Index",
        (
            C("volatility", 30),
            C("drawdown", 30),
            C("downside", 20),
            C("concentration", 10, required=False),
            C("premium", 10, required=False),
        ),
        independent_families=1,
    ),
    Definition(
        "IDX-02",
        "Speculative Euphoria Index",
        (
            C("momentum", 20),
            C("rsi", 15),
            C("sentiment", 20),
            C("funding", 25),
            C("oi", 20, required=False),
        ),
    ),
    Definition(
        "IDX-03",
        "Capitulation Pressure Index",
        (
            C("drawdown", 25),
            C("momentum", 15, -1),
            C("sentiment", 20, -1),
            C("sell_imbalance", 25),
            C("liquidations", 15, required=False),
        ),
    ),
    Definition(
        "IDX-04",
        "Retail Attention Index",
        (C("search", 50), C("social", 30), C("small_turnover", 20, required=False)),
        independent_families=1,
    ),
    Definition("IDX-05", "Institutional Flow Index", (C("etf_flow", 60), C("cftc", 40))),
    Definition(
        "IDX-06",
        "Leverage Fragility Index",
        (C("funding", 25), C("oi", 30), C("premium", 25), C("depth", 20, -1)),
        independent_families=2,
    ),
    Definition(
        "IDX-07",
        "Macroeconomic Risk Index",
        (
            C("inflation_acceleration", 25),
            C("real_yield", 20),
            C("unemployment", 25),
            C("liquidity_change", 30, -1),
        ),
    ),
    Definition(
        "IDX-08",
        "Liquidity Stress Index",
        (C("spread", 35), C("depth", 30, -1), C("peg", 20), C("liquidity_change", 15, -1, False)),
    ),
    Definition(
        "IDX-09",
        "Market Breadth Index",
        (
            C("breadth", 35),
            C("above_average", 25),
            C("sector_participation", 25),
            C("concentration", 15, -1, False),
        ),
    ),
    Definition(
        "IDX-10",
        "Market Sentiment Divergence Index",
        (C("momentum", 50), C("sentiment", 50)),
        divergence=True,
    ),
)


def percentile(values, current):
    if not values or not valid(current) or not all(valid(v) for v in values):
        raise ValueError("Percentile requires bounded finite values")
    below = sum(v < current for v in values)
    ties = sum(v == current for v in values)
    return (D(below) + D(".5") * ties) * HUNDRED / len(values)


def robust(values, current):
    if not values or not valid(current) or not all(valid(v) for v in values):
        raise ValueError("Robust normalization requires bounded finite values")
    center = median(values)
    mad = median(abs(v - center) for v in values)
    return None if not mad else (current - center) * D(".67448975") / mad


@dataclass(frozen=True)
class Normalized:
    feature: Feature
    score: Decimal
    calibration: tuple[Feature, ...]
    expected: int = 0
    variation: str = "fixed domain"


def period_key(stamp, cadence):
    day = stamp.date()
    if cadence == "weekly":
        return day.isocalendar()[:2]
    if cadence == "monthly":
        return day.year, day.month
    if cadence == "quarterly":
        return day.year, (day.month - 1) // 3
    return day


def expected_observations(end, days, cadence):
    if cadence == "irregular":
        # No inferred scheduled releases. The feature-specific minimum still applies.
        return 0
    if cadence == "weekly":
        return days // 7
    if cadence in {"monthly", "quarterly"}:
        current = period_key(end, cadence)
        return len(
            {period_key(end - timedelta(days=n), cadence) for n in range(1, days + 1)} - {current}
        )
    if cadence == "business":
        return sum((end - timedelta(days=n)).weekday() < 5 for n in range(1, days + 1))
    return days


def normalize(name, series, end, window, *, transform="percentile") -> Normalized | None:
    spec = METHODS[name]
    if window not in WINDOWS or transform not in {"percentile", "robust"}:
        raise ValueError("Unapproved calibration window or transformation")
    if (
        any(
            f.name != name or f.unit != spec.unit or not valid(f.value) or not f.witnesses
            for f in series
        )
        or len({f.end for f in series}) != len(series)
        or len({f.scope for f in series}) > 1
    ):
        raise ValueError("Incompatible feature calibration series")
    visible = sorted((f for f in series if f.end <= end), key=lambda f: f.end)
    if not visible or end - visible[-1].end >= timedelta(days=spec.days):
        return None
    current = visible[-1]
    if spec.domain:
        lower, upper = spec.domain
        if not lower <= current.value <= upper:
            raise ValueError("Feature outside fixed normalization domain")
        return Normalized(current, (current.value - lower) * HUNDRED / (upper - lower), ())
    start = current.end - timedelta(days=window)
    history = tuple(f for f in visible[:-1] if start <= f.end < current.end)
    expected = expected_observations(current.end, window, spec.cadence)
    periods = [period_key(f.end, spec.cadence) for f in (*history, current)]
    if len(periods) != len(set(periods)):
        raise ValueError("Multiple observations in one calibration period")
    if len(history) < max(spec.minimum, (expected * 4 + 4) // 5):
        return None
    values = tuple(f.value for f in history)
    z = robust(values, current.value) if transform == "robust" else None
    score = (
        min(HUNDRED, max(ZERO, D(50) + D(15) * z))
        if z is not None
        else percentile(values, current.value)
    )
    variation = (
        "constant sample"
        if min(values) == max(values)
        else ("zero MAD" if robust(values, current.value) is None else "variable")
    )
    return Normalized(current, score, history, expected, variation)


@dataclass(frozen=True)
class Input:
    name: str
    original_weight: Decimal
    directed: Decimal | None
    contribution: Decimal | None
    evidence: Normalized | None


@dataclass(frozen=True)
class Score:
    definition: Definition
    value: Decimal | None
    coverage: Decimal
    inputs: tuple[Input, ...]
    missing: tuple[str, ...]
    sensitivity: tuple[Decimal, Decimal] | None
    signed: Decimal | None
    dependence: tuple[str, ...]

    @property
    def scope(self):
        if self.definition.code == "IDX-01":
            names = {
                item.name
                for item in self.inputs
                if item.evidence is not None and item.original_weight
            }
            return (
                "asset price-risk subscore"
                if names <= {"volatility", "drawdown", "downside"}
                else "asset risk with eligible market overlays"
            )
        if self.definition.code == "IDX-09":
            return "covered-universe breadth"
        if self.definition.code == "IDX-07":
            return "US macroeconomic scope"
        return "configured evidence scope"


def normalized_weights(definition, weights):
    keys = {p.name for p in definition.parts}
    if weights is None:
        return {p.name: D(p.weight) / HUNDRED for p in definition.parts}
    if (
        set(weights) != keys
        or any(not valid(v) or v < ZERO for v in weights.values())
        or any(part.required and weights[part.name] == ZERO for part in definition.parts)
    ):
        raise ValueError("Provide finite nonnegative weights and positive core weights")
    if definition.divergence and len(set(weights.values())) != 1:
        raise ValueError("The signed divergence definition requires symmetric scores")
    total = sum(weights.values(), ZERO)
    if not total:
        raise ValueError("Index weights need a positive sum")
    ordered = tuple(p.name for p in definition.parts)
    normalized = {name: weights[name] / total for name in ordered[:-1]}
    normalized[ordered[-1]] = ONE - sum(normalized.values(), ZERO)
    return normalized


def compose(definition, features, weights=None) -> Score:
    """Low-level score arithmetic. Research reconstructs features before calling it."""
    w = normalized_weights(definition, weights)
    eligible = {
        p.name: features[p.name]
        for p in definition.parts
        if p.name in features and w[p.name] > ZERO
    }
    coverage = sum((w[name] for name in eligible), ZERO)
    families = [METHODS[name].family for name in eligible]
    missing = tuple(p.name for p in definition.parts if p.name not in eligible)
    allowed = (
        coverage >= definition.floor
        and (definition.renormalize or not missing)
        and all(p.name in eligible for p in definition.parts if p.required)
        and len(set(families)) >= definition.independent_families
    )
    vals = {
        p.name: eligible[p.name].score if p.direction > 0 else HUNDRED - eligible[p.name].score
        for p in definition.parts
        if p.name in eligible
    }
    if any(not valid(v) or not ZERO <= v <= HUNDRED for v in vals.values()):
        raise ValueError("Normalization must be finite and bounded")
    contributions = {k: w[k] * v / coverage for k, v in vals.items()} if allowed else {}
    signed = vals["momentum"] - vals["sentiment"] if allowed and definition.divergence else None
    value = (
        abs(signed)
        if signed is not None
        else sum(contributions.values(), ZERO)
        if allowed
        else None
    )
    if value is not None:
        value = max(ZERO, min(HUNDRED, value))
    sensitivity = None
    if value is not None and not definition.divergence:
        variants = [value]
        for name in eligible:
            # Move one unnormalized component weight by 20%, keeping others fixed.
            for shift in (D("-.2"), D(".2")):
                delta = shift * w[name]
                variants.append((value * coverage + delta * vals[name]) / (coverage + delta))
        sensitivity = (min(variants), max(variants))
    repeated = tuple(sorted({f for f in families if families.count(f) > 1}))
    if "sentiment" in eligible and "price" in families:
        repeated += ("Bitcoin-oriented sentiment incorporates market inputs",)
    return Score(
        definition,
        value,
        coverage,
        tuple(
            Input(
                p.name,
                w[p.name],
                vals.get(p.name),
                contributions.get(p.name) if not definition.divergence else None,
                eligible.get(p.name),
            )
            for p in definition.parts
        ),
        missing,
        sensitivity,
        signed,
        repeated,
    )
