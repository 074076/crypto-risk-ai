"""Deterministic indicators on each contiguous eligible candle segment."""

from dataclasses import dataclass, fields
from math import isfinite
from statistics import fmean, pstdev

from cryptorisk.technical import VERSION
from cryptorisk.technical.inputs import Series


@dataclass(frozen=True)
class Parameters:
    averages: tuple[int, ...] = (9, 20, 21, 50, 100, 200)
    rsi: int = 14
    fast: int = 12
    slow: int = 26
    signal: int = 9
    stochastic: int = 14
    k: int = 3
    d: int = 3
    directional: int = 14
    momentum: int = 10
    bands: int = 20
    deviations: float = 2.0
    atr: int = 14
    volume: int = 20

    def __post_init__(self):
        periods = [
            getattr(self, item.name)
            for item in fields(self)
            if item.name not in {"averages", "deviations"}
        ]
        if (
            not 1 <= len(self.averages) <= 8
            or len(set(self.averages)) != len(self.averages)
            or any(
                type(period) is not int or not 2 <= period <= 250
                for period in (*self.averages, *periods)
            )
            or self.fast >= self.slow
            or not 0 < self.deviations <= 10
        ):
            raise ValueError("Use distinct average periods, valid lengths and fast < slow")


@dataclass(frozen=True)
class Indicator:
    name: str
    unit: str
    warmup: int
    values: tuple[float | None, ...]

    @property
    def valid_count(self):
        return sum(value is not None for value in self.values)


@dataclass(frozen=True)
class Study:
    source: Series
    parameters: Parameters
    indicators: dict[str, Indicator]
    unavailable: str | None
    methodology: str = VERSION


def trailing(values, n, fn=fmean):
    out = [None] * len(values)
    for i in range(n - 1, len(values)):
        sample = values[i - n + 1 : i + 1]
        if None not in sample:
            out[i] = fn(sample)
    return out


def smoothed(values, n, alpha):
    """Seed with the SMA of the first n contiguous values, reset after missing."""
    count = 0
    seed = 0.0
    previous = None
    out = []
    for value in values:
        if value is None:
            count, seed, previous = 0, 0.0, None
        elif previous is not None:
            previous = alpha * value + (1 - alpha) * previous
        else:
            count += 1
            seed += value
            if count == n:
                previous = seed / n
        out.append(previous)
    return out


def ema(values, n):
    return smoothed(values, n, 2 / (n + 1))


def wilder(values, n):
    return smoothed(values, n, 1 / n)


def transform(fn, *samples):
    return [None if None in values else fn(*values) for values in zip(*samples, strict=True)]


def segment_indicators(bars, p, price_unit, volume_unit):
    close = [float(bar.candle.close) for bar in bars]
    high = [float(bar.candle.high) for bar in bars]
    low = [float(bar.candle.low) for bar in bars]
    volume = [float(bar.candle.volume) for bar in bars]
    out = {}

    def add(name, unit, n, values):
        eligible = tuple(
            value if value is not None and isfinite(value) else None for value in values
        )
        out[name] = Indicator(name, unit, n, eligible)
        return eligible

    for n in p.averages:
        for name, values in (("SMA", trailing(close, n)), ("EMA", ema(close, n))):
            add(f"{name} {n}", price_unit, n, values)
            if name == "EMA":
                add(
                    f"EMA {n} slope",
                    price_unit,
                    n + 1,
                    transform(lambda a, b: a - b, values, [None, *values[:-1]]),
                )
                add(
                    f"EMA {n} distance",
                    "%",
                    n,
                    transform(lambda a, b: 100 * (a / b - 1), close, values),
                )
    changes = [None, *(b - a for a, b in zip(close[:-1], close[1:], strict=True))]
    gain = wilder([max(value, 0) if value is not None else None for value in changes], p.rsi)
    loss = wilder([max(-value, 0) if value is not None else None for value in changes], p.rsi)
    rsi = add(
        "RSI",
        "0–100",
        p.rsi + 1,
        transform(lambda g, loss: 100 * g / (g + loss) if g + loss else 50.0, gain, loss),
    )
    low_rsi, high_rsi = trailing(rsi, p.stochastic, min), trailing(rsi, p.stochastic, max)
    stochastic = add(
        "Stochastic RSI",
        "0–100",
        p.rsi + p.stochastic,
        transform(
            lambda x, lo, hi: 100 * (x - lo) / (hi - lo) if hi > lo else None,
            rsi,
            low_rsi,
            high_rsi,
        ),
    )
    k = add("Stochastic K", "0–100", p.rsi + p.stochastic + p.k - 1, trailing(stochastic, p.k))
    add("Stochastic D", "0–100", p.rsi + p.stochastic + p.k + p.d - 2, trailing(k, p.d))
    macd = add(
        "MACD",
        price_unit,
        p.slow,
        transform(lambda a, b: a - b, ema(close, p.fast), ema(close, p.slow)),
    )
    signal = add("MACD signal", price_unit, p.slow + p.signal - 1, ema(macd, p.signal))
    add(
        "MACD histogram",
        price_unit,
        p.slow + p.signal - 1,
        transform(lambda a, b: a - b, macd, signal),
    )
    lag = [close[i - p.momentum] if i >= p.momentum else None for i in range(len(close))]
    add("ROC", "%", p.momentum + 1, transform(lambda a, b: 100 * (a / b - 1), close, lag))
    add("Momentum", price_unit, p.momentum + 1, transform(lambda a, b: a - b, close, lag))
    middle = add("Bollinger middle", price_unit, p.bands, trailing(close, p.bands))
    deviation = trailing(close, p.bands, pstdev)
    upper = add(
        "Bollinger upper",
        price_unit,
        p.bands,
        transform(lambda a, b: a + p.deviations * b, middle, deviation),
    )
    lower = add(
        "Bollinger lower",
        price_unit,
        p.bands,
        transform(lambda a, b: a - p.deviations * b, middle, deviation),
    )
    add(
        "Percentage B",
        "%",
        p.bands,
        transform(
            lambda x, lo, hi: 100 * (x - lo) / (hi - lo) if hi > lo else None, close, lower, upper
        ),
    )
    add(
        "Bandwidth",
        "%",
        p.bands,
        transform(lambda avg, std: 200 * p.deviations * std / avg, middle, deviation),
    )
    tr = [high[0] - low[0]]
    positive, negative = [None], [None]
    for i in range(1, len(close)):
        tr.append(max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1])))
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        positive.append(up if up > max(0, down) else 0.0)
        negative.append(down if down > max(0, up) else 0.0)
    add("True range", price_unit, 1, tr)
    atr = add("ATR", price_unit, p.atr, wilder(tr, p.atr))
    add("ATR percentage", "%", p.atr, transform(lambda a, b: 100 * a / b, atr, close))
    add(
        "ATR relative",
        "ratio",
        p.atr + p.volume,
        transform(
            lambda value, avg: value / avg if avg else None,
            atr,
            trailing([None, *atr[:-1]], p.volume),
        ),
    )
    add("+DM", price_unit, 2, positive)
    add("-DM", price_unit, 2, negative)
    denominator = wilder([None, *tr[1:]], p.directional)
    plus = add(
        "+DI",
        "0–100",
        p.directional + 1,
        transform(
            lambda a, b: 100 * a / b if b else 0.0, wilder(positive, p.directional), denominator
        ),
    )
    minus = add(
        "-DI",
        "0–100",
        p.directional + 1,
        transform(
            lambda a, b: 100 * a / b if b else 0.0, wilder(negative, p.directional), denominator
        ),
    )
    dx = add(
        "DX",
        "0–100",
        p.directional + 1,
        transform(lambda a, b: 100 * abs(a - b) / (a + b) if a + b else 0.0, plus, minus),
    )
    add("ADX", "0–100", 2 * p.directional, wilder(dx, p.directional))
    if volume_unit:
        obv = [0.0]
        for movement, amount in zip(changes[1:], volume[1:], strict=True):
            obv.append(obv[-1] + (amount if movement > 0 else -amount if movement < 0 else 0))
        add("OBV", volume_unit, 1, obv)
        add(
            "Relative volume",
            "ratio",
            p.volume + 1,
            transform(
                lambda amount, average: amount / average if average else None,
                volume,
                trailing([None, *volume[:-1]], p.volume),
            ),
        )
    return out


def calculate(series: Series, parameters: Parameters = Parameters()) -> Study:
    issue = series.eligibility()
    if issue:
        return Study(series, parameters, {}, issue)
    values = {}
    for bars in series.segments():
        for name, result in segment_indicators(
            bars, parameters, series.scope.currency, series.scope.volume_unit
        ).items():
            if name in values:
                result = Indicator(
                    name, result.unit, result.warmup, values[name].values + result.values
                )
            values[name] = result
    return Study(series, parameters, values, None)
