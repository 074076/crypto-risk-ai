"""Fixed, versioned aggregate hypotheses. Each candidate carries its decision inputs."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from math import isfinite
from statistics import StatisticsError, correlation

from cryptorisk.behaviour import VERSION
from cryptorisk.behaviour.sentiment import DAY, History
from cryptorisk.behaviour.study import Prices
from cryptorisk.technical.indicators import calculate
from cryptorisk.technical.structure import pivots_at

ALTERNATIVES = ("Fundamental news or repricing", "Shared liquidity or macroeconomic exposures")
MISSING_CONTEXT = ("Leverage", "Market-wide breadth", "Independent investor attention")


@dataclass(frozen=True)
class Rule:
    feature: str
    threshold: float
    above: bool = True

    def evaluate(self, value: float) -> bool:
        return value >= self.threshold if self.above else value <= self.threshold

    def label(self, value: float) -> str:
        return f"{self.feature}: {value:.3g} ({'≥' if self.above else '≤'} {self.threshold:g} reference)"


@dataclass(frozen=True)
class Definition:
    name: str
    hypothesis: str
    rules: tuple[Rule, ...] = ()
    external: tuple[str, ...] = ()
    alternatives: tuple[str, ...] = ALTERNATIVES


def above(feature, threshold):
    return Rule(feature, threshold)


def below(feature, threshold):
    return Rule(feature, threshold, False)


UP = above("BTC 7d return %", 5)
DOWN = below("BTC 7d return %", -5)
STRONG = above("BTC 30d return %", 12)
WEAK = below("BTC 30d return %", -12)
RISING = above("Sentiment 7d points", 8)
FALLING = below("Sentiment 7d points", -8)
BUSY = above("BTC relative reported volume", 1.5)
VOLATILE = above("BTC relative ATR", 1.25)
DRAWN = below("BTC 30d distance from peak %", -20)
FEAR = above("Consecutive Extreme Fear days", 1)
GREED = above("Consecutive Extreme Greed days", 1)
COOL = below("BTC relative ATR", 0.9)
RECOVER = above("BTC 7d return %", 2)
STALL = below("BTC 7d return %", 1)
REGISTRY = (
    Definition(
        "Fear of Missing Out", "Speculative enthusiasm proxy", (UP, RISING, BUSY), MISSING_CONTEXT
    ),
    Definition(
        "Fear, uncertainty and doubt",
        "Negative sentiment and volatility proxy",
        (DOWN, FALLING, VOLATILE),
        ("Verified information and sentiment context",),
    ),
    Definition(
        "Herd behaviour",
        "Limited BTC/ETH co-movement",
        (
            above("BTC/ETH 30d return correlation", 0.8),
            above("BTC/ETH 30d same-direction fraction", 0.75),
        ),
        ("Market breadth",),
    ),
    Definition(
        "Panic selling",
        "Downside, volatility and elevated reported volume",
        (DOWN, FEAR, VOLATILE, BUSY),
        ("Trade-side quantities",),
    ),
    Definition(
        "Capitulation",
        "Drawdown with fear and downside pressure",
        (DRAWN, DOWN, FEAR, BUSY, VOLATILE),
        ("A later stabilization observation",),
    ),
    Definition(
        "Euphoria",
        "Sustained strength and speculative enthusiasm proxy",
        (STRONG, UP, GREED, BUSY),
        MISSING_CONTEXT,
    ),
    Definition(
        "Overconfidence",
        "Belief confidence exceeds calibration",
        external=("Consented forecast confidence and accuracy",),
    ),
    Definition(
        "Loss aversion",
        "Asymmetric choices relative to a reference point",
        external=("Matched consented choices and reference points",),
    ),
    Definition(
        "Anchoring bias",
        "Price proximity to a prior 30-day high is a descriptive reference interaction",
        (above("BTC 30d distance from peak %", -1),),
        ("Consented cognitive reference and choices",),
        ("Order placement conventions", "Technical strategies", "Liquidity clustering"),
    ),
    Definition(
        "Confirmation bias",
        "Selective response to belief-consistent information",
        external=("Prior beliefs and responses to contradictory evidence",),
    ),
    Definition(
        "Recency bias",
        "Exploratory recent-return/sentiment response",
        (above("BTC recent return / later sentiment correlation", 0.4),),
        ("Consented expectations and alternative long-horizon information",),
    ),
    Definition(
        "Disposition effect",
        "Asymmetry in realized gains and losses",
        external=("Consented trades, exposures and position cost bases",),
    ),
    Definition(
        "Gambler’s fallacy",
        "Belief that an independent run changes next-outcome odds",
        external=("Observed beliefs and defensible outcome model",),
    ),
    Definition(
        "Sunk cost fallacy",
        "Past expenses influence decisions after controlling forward value",
        external=("Consented decision reasoning and alternatives",),
    ),
    Definition(
        "Reflexivity",
        "Mutual lagged price and sentiment association",
        (
            above("BTC recent return / later sentiment correlation", 0.3),
            above("Sentiment / later BTC return correlation", 0.3),
        ),
        ("Exogenous shocks and participation evidence",),
    ),
    Definition(
        "Speculative bubbles",
        "Extended appreciation and speculative overheating proxy",
        (STRONG, UP, GREED, VOLATILE),
        ("Fundamental valuation and participation measures",),
    ),
    Definition(
        "Emotional exhaustion",
        "Weakening continuation following sustained extremes",
        (above("Consecutive extreme days", 5), below("BTC change in 7d momentum points", -4), COOL),
        ("Further confirmation",),
    ),
    Definition(
        "Contrarian market behaviour",
        "Subsequent outcomes conditional on extreme sentiment",
        (above("Consecutive extreme days", 1),),
        ("Eligible forward path and valid benchmark",),
    ),
)
CYCLE = (
    Definition("Disbelief", "Early rebound with very low sentiment", (RECOVER, WEAK, FEAR)),
    Definition("Hope", "Recovery associated with improving sentiment", (RECOVER, RISING, WEAK)),
    Definition("Optimism", "Rising prices and improving sentiment", (UP, STRONG, RISING)),
    Definition("Excitement", "Strong appreciation with elevated activity", (STRONG, UP, BUSY)),
    Definition(
        "Euphoria", "Strong appreciation during published extreme greed", (STRONG, UP, GREED)
    ),
    Definition(
        "Complacency",
        "Weak short-term continuation despite recent gains and high sentiment",
        (STRONG, STALL, GREED),
    ),
    Definition(
        "Anxiety",
        "Weakening price accompanied by lower sentiment and volatility expansion",
        (DOWN, FALLING, VOLATILE),
    ),
    Definition(
        "Denial", "Weak monthly prices with resilient short-term sentiment", (WEAK, DOWN, RISING)
    ),
    Definition("Fear", "Falling prices during published extreme fear", (DOWN, FEAR)),
    Definition(
        "Capitulation",
        "Deep drawdown, extreme fear and unusually high reported volume",
        (DRAWN, DOWN, FEAR, BUSY, VOLATILE),
    ),
    Definition(
        "Depression",
        "Quiet market after a deep decline, with persistent extreme fear",
        (DRAWN, COOL, above("Consecutive Extreme Fear days", 5)),
    ),
    Definition(
        "Recovery",
        "Positive recent returns after prior losses with rising sentiment",
        (RECOVER, WEAK, RISING, COOL),
    ),
)


@dataclass(frozen=True)
class Features:
    day: date
    confirmed_at: datetime
    available_at: datetime
    values: tuple[tuple[str, float], ...]
    revision: str
    source: str
    origin: str


@dataclass(frozen=True)
class Evidence:
    identifier: str
    definition: Definition
    observation: Features
    supporting: tuple[str, ...]
    contradictory: tuple[str, ...]
    missing: tuple[str, ...]
    status: str
    version: str = VERSION


@dataclass(frozen=True)
class Association:
    asset: str
    lead: str
    lag: int
    count: int
    missing: int
    first: date | None
    last: date | None
    coefficient: float | None


def classify(definition: Definition, features: Features) -> Evidence:
    values = dict(features.values)
    support, against, missing = [], [], []
    for rule in definition.rules:
        value = values.get(rule.feature)
        if value is None:
            missing.append(rule.feature)
        else:
            (support if rule.evaluate(value) else against).append(rule.label(value))
    if not definition.rules:
        status = "Unavailable measurement"
    elif missing:
        status = "Insufficient evidence"
    elif against:
        status = "Mixed evidence" if support else "Contradictory evidence"
    else:
        status = "Limited evidence" if definition.external else "Supporting observable evidence"
    identifier = sha256(f"{VERSION}|{definition!r}|{features.revision}".encode()).hexdigest()
    return Evidence(
        identifier,
        definition,
        features,
        tuple(support),
        tuple(against),
        tuple(missing) + definition.external,
        status,
    )


def coefficient(pairs):
    if len(pairs) >= 20:
        try:
            return correlation(*zip(*pairs, strict=True))
        except StatisticsError:
            pass
    return None


def associations(history: History, prices: Prices, cutoff: datetime) -> tuple[Association, ...]:
    if not history.permitted or history.latest.origin != prices.origin:
        raise ValueError("Incompatible association inputs")
    marks = prices.marks(cutoff)
    common = marks[0].keys() & marks[1].keys()
    if not common:
        return ()
    # Date-only sentiment is first used at a strictly later UTC mark.
    readings = {}
    for item in history.readings:
        if item.available_at <= cutoff:
            aligned_day = item.historical_boundary.astimezone(UTC).date() + DAY
            # An ambiguous collision cannot silently override earlier evidence.
            readings.setdefault(aligned_day, []).append(item.value)
    changes = {
        day: rows[0] - readings[day - DAY][0]
        for day, rows in readings.items()
        if len(rows) == 1 and len(readings.get(day - DAY, ())) == 1
    }
    grid = tuple(min(common) + i * DAY for i in range((max(common) - min(common)).days + 1))
    output = []
    for asset, series in zip(("BTC", "ETH"), marks, strict=True):
        returns = {
            day: float(series[day].candle.close / series[day - DAY].candle.close - 1)
            for day in common
            if day - DAY in common
        }
        for lead, early, late in (("Price", returns, changes), ("Sentiment", changes, returns)):
            for lag in (0, 1, 7) if lead == "Price" else (1, 7):
                offsets = [(day, day + lag * DAY) for day in grid if day + lag * DAY <= grid[-1]]
                points = [
                    (start, (early[start], late[end]))
                    for start, end in offsets
                    if start in early
                    and end in late
                    and isfinite(early[start])
                    and isfinite(late[end])
                ]
                output.append(
                    Association(
                        asset,
                        lead,
                        lag,
                        len(points),
                        len(offsets) - len(points),
                        points[0][0] if points else None,
                        points[-1][0] if points else None,
                        coefficient([pair for _, pair in points]),
                    )
                )
    return tuple(output)


def feature_history(history: History, prices: Prices, cutoff: datetime) -> tuple[Features, ...]:
    if not history.permitted or prices.origin != history.latest.origin:
        raise ValueError("Incompatible feature inputs")
    btc, eth = prices.marks(cutoff)
    tech = calculate(prices.btc)
    indexes = {bar.end.astimezone(UTC).date(): i for i, bar in enumerate(prices.btc.bars)}
    sentiment = {row.day: row for row in history.readings if row.available_at <= cutoff}
    output = []
    for day, row in sentiment.items():
        confirm = row.historical_boundary
        mark_day = confirm.astimezone(UTC).date()
        if confirm > cutoff or mark_day not in btc or mark_day not in eth:
            continue
        past = {mark_day - i * DAY for i in range(31)}
        bars = btc[mark_day], eth[mark_day]
        price = float(bars[0].candle.close)
        values = {}
        if not isfinite(price) or price <= 0:
            continue
        streak = 1
        while (
            (prev := sentiment.get(day - streak * DAY))
            and prev.historical_boundary <= confirm
            and prev.classification == row.classification
        ):
            streak += 1
        for label in ("Extreme Fear", "Extreme Greed"):
            values[f"Consecutive {label} days"] = streak if row.classification == label else 0
        values["Consecutive extreme days"] = max(values.values())
        if all(
            day - i * DAY in sentiment and sentiment[day - i * DAY].historical_boundary <= confirm
            for i in range(8)
        ):
            values["Sentiment 7d points"] = row.value - sentiment[day - 7 * DAY].value
        for asset, grid, periods in (("BTC", btc, (7, 14, 30)), ("ETH", eth, (7,))):
            for n in periods:
                if all(mark_day - i * DAY in grid for i in range(n + 1)):
                    close = float(grid[mark_day].candle.close)
                    old = float(grid[mark_day - n * DAY].candle.close)
                    if isfinite(close) and isfinite(old) and old > 0:
                        values[f"{asset} {n}d return %"] = 100 * (close / old - 1)
        if "BTC 14d return %" in values:
            a = float(btc[mark_day - 7 * DAY].candle.close)
            b = float(btc[mark_day - 14 * DAY].candle.close)
            values["BTC change in 7d momentum points"] = values["BTC 7d return %"] - 100 * (
                a / b - 1
            )
        for name in ("Relative volume", "ATR relative", "RSI"):
            result = tech.indicators.get(name)
            if result is not None and (value := result.values[indexes[mark_day]]) is not None:
                features = {
                    "Relative volume": "relative reported volume",
                    "ATR relative": "relative ATR",
                    "RSI": "RSI",
                }
                values[f"BTC {features[name]}"] = value
        common = past & btc.keys() & eth.keys()
        if past <= btc.keys():
            peak = max(float(btc[stamp].candle.close) for stamp in past)
            values["BTC 30d distance from peak %"] = 100 * (price / peak - 1)
        if past == common:
            pairs = [
                tuple(
                    float(source[stamp].candle.close / source[stamp - DAY].candle.close - 1)
                    for source in (btc, eth)
                )
                for stamp in sorted(past - {mark_day - 30 * DAY})
            ]
            if all(isfinite(value) for pair in pairs for value in pair):
                if (rho := coefficient(pairs)) is not None:
                    values["BTC/ETH 30d return correlation"] = rho
                values["BTC/ETH 30d same-direction fraction"] = (
                    sum(a * b > 0 for a, b in pairs) / 30
                )
                # Earlier daily price returns precede later sentiment changes, or conversely.
                daily = {mark_day - (29 - i) * DAY: pair[0] for i, pair in enumerate(pairs)}
                delta = {
                    stamp + 2 * DAY: reading.value - sentiment[stamp - DAY].value
                    for stamp in (day - i * DAY for i in range(30))
                    if (reading := sentiment.get(stamp))
                    and stamp - DAY in sentiment
                    and reading.published_at is None
                    and sentiment[stamp - DAY].published_at is None
                }
                for label, early, late in (
                    ("BTC recent return / later sentiment correlation", daily, delta),
                    ("Sentiment / later BTC return correlation", delta, daily),
                ):
                    if (
                        rho := coefficient(
                            [
                                (a, late[stamp + DAY])
                                for stamp, a in sorted(early.items())
                                if stamp + DAY in late
                            ]
                        )
                    ) is not None:
                        values[label] = rho
        if all(mark_day - i * DAY in btc for i in range(12)) and all(
            day - i * DAY in sentiment and sentiment[day - i * DAY].historical_boundary <= confirm
            for i in range(12)
        ):
            prices_at_pivots = [
                float(btc[mark_day - i * DAY].candle.close) for i in reversed(range(12))
            ]
            index_at_pivots = [sentiment[day - i * DAY].value for i in reversed(range(12))]
            for direction in pivots_at(prices_at_pivots, 11, 2, 2):
                if direction not in pivots_at(prices_at_pivots, 4, 2, 2):
                    continue
                price_change = 100 * (prices_at_pivots[9] / prices_at_pivots[2] - 1)
                points_change = index_at_pivots[9] - index_at_pivots[2]
                if direction * price_change >= 3 and direction * points_change <= -8:
                    values["Confirmed price-extremum divergence"] = direction

        # Snapshot identifiers are intentionally excluded so unrelated appended data cannot change versions.
        input_rows = tuple(
            (stamp, sentiment[stamp].revision)
            for stamp in sorted(sentiment.keys() & {day - i * DAY for i in range(max(31, streak))})
        )
        # Recursive Phase 03 indicators depend on the entire preceding eligible segment.
        refs = tuple(
            (item.refs, item.available, item.retrieved)
            for source in (btc, eth)
            for stamp, item in sorted(source.items())
            if stamp <= mark_day
        )
        available_at = max(
            row.available_at,
            *(sentiment[d].available_at for d, _ in input_rows),
            *(max(available, receipt) for _, available, receipt in refs),
        )
        values = tuple(sorted((name, val) for name, val in values.items() if isfinite(val)))
        revision = sha256(repr((VERSION, input_rows, refs, values)).encode()).hexdigest()
        output.append(
            Features(
                day,
                max(confirm, *(bar.end for bar in bars)),
                available_at,
                values,
                revision,
                f"{prices.btc.scope.provider} + {history.provider}",
                prices.origin,
            )
        )
    return tuple(output)


def divergences(features: tuple[Features, ...], asset: str = "BTC") -> tuple[Features, ...]:
    """Opposing rolling changes or independently confirmed BTC close extrema."""
    if asset not in ("BTC", "ETH"):
        raise ValueError("Unsupported divergence asset")
    result = []
    for item in features:
        values = dict(item.values)
        price = values.get(f"{asset} 7d return %")
        sentiment = values.get("Sentiment 7d points")
        if (asset == "BTC" and "Confirmed price-extremum divergence" in values) or (
            price is not None
            and sentiment is not None
            and ((price >= 5 and sentiment <= -8) or (price <= -5 and sentiment >= 8))
        ):
            result.append(item)
    return tuple(result)


@dataclass(frozen=True)
class Stabilization:
    pressure: Evidence
    confirmed: Features


def stabilization_candidates(features: tuple[Features, ...]) -> tuple[Stabilization, ...]:
    """A separate later observation, never a backdated upgrade of downside evidence."""
    definition = next(item for item in REGISTRY if item.name == "Capitulation")
    by_date = {item.day: item for item in features}
    output = []
    for row in features:
        previous = by_date.get(row.day - 3 * DAY)
        if previous is None or not all(row.day - i * DAY in by_date for i in (1, 2)):
            continue
        pressure = classify(definition, previous)
        current = dict(row.values)
        if (
            pressure.status == "Limited evidence"
            and current.get("BTC 7d return %", -1) >= 0
            and current.get("Sentiment 7d points", -1) >= 0
        ):
            output.append(Stabilization(pressure, row))
    return tuple(output)


def cycle_candidates(item: Features) -> tuple[Evidence, ...]:
    return tuple(
        evidence
        for definition in CYCLE
        if (evidence := classify(definition, item)).status == "Supporting observable evidence"
    )
