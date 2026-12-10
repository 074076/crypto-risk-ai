"""Descriptive technical evidence and explicit revision comparisons."""

from dataclasses import dataclass

from cryptorisk.technical.indicators import Study
from cryptorisk.technical.structure import Event


@dataclass(frozen=True)
class Assessment:
    topic: str
    finding: str
    qualification: str


def summarize(study: Study, events: tuple[Event, ...]) -> tuple[Assessment, ...]:
    if study.unavailable:
        return (Assessment("Data quality", study.unavailable, "Analysis unavailable."),)
    series = study.source
    bar = series.bars[-1]
    current_price = float(bar.candle.close)

    def last(name):
        return study.indicators[name].values[-1] if name in study.indicators else None

    def latest(*kinds):
        return next((event for event in reversed(events) if event.kind in kinds), None)

    def describe(event, missing):
        return f"{event.kind} · {event.confirmed:%Y-%m-%d %H:%M UTC}" if event else missing

    preferred = 50 if 50 in study.parameters.averages else min(study.parameters.averages)
    average = last(f"EMA {preferred}")
    slope = last(f"EMA {preferred} slope")
    trend = (
        f"Close {'above' if current_price > average else 'below' if current_price < average else 'at'} EMA {preferred}."
        if average is not None
        else f"EMA {preferred} needs more contiguous bars."
    )
    alternative = (
        f"EMA slope {slope:+.4g} {series.scope.currency} per bar."
        if slope is not None
        else "Slope unavailable."
    )
    rsi, histogram = last("RSI"), last("MACD histogram")
    relative = last("Relative volume")
    atr, bandwidth = last("ATR percentage"), last("Bandwidth")
    trend_event = latest(
        "Potential bullish structure",
        "Potential bearish structure",
        "Range-bound structure",
        "Ambiguous structure",
        "Transitional structure",
    )
    zone = latest("Resistance zone", "Support zone")
    if zone and any(
        item.parent == zone.id and item.state in {"expired", "invalidated"} for item in events
    ):
        zone = None
    breakout = latest(
        "Resistance breakout",
        "Support breakdown",
        "Failed breakout",
        "Failed breakdown",
        "High-side sweep candidate",
        "Low-side sweep candidate",
        "Unconfirmed penetration",
    )
    return (
        Assessment("Trend", trend, alternative),
        Assessment(
            "Momentum",
            f"RSI {rsi:.1f} / 100." if rsi is not None else "RSI unavailable.",
            f"MACD histogram {histogram:+.4g} {series.scope.currency}."
            if histogram is not None
            else "MACD histogram unavailable.",
        ),
        Assessment(
            "Volatility",
            f"ATR {atr:.2f}% of close." if atr is not None else "ATR unavailable.",
            f"Bollinger bandwidth {bandwidth:.2f}%."
            if bandwidth is not None
            else "Bandwidth unavailable.",
        ),
        Assessment(
            "Market structure",
            describe(trend_event, "Insufficient confirmed swing sequence."),
            "Mixed or opposing swing classifications may indicate a transition.",
        ),
        Assessment(
            "Support and resistance",
            describe(zone, "No confirmed reaction zone."),
            "Historical candidates can be invalidated.",
        ),
        Assessment(
            "Breakout behavior",
            describe(breakout, "No eligible breakout candidate."),
            "Wick penetration and closing breaches are distinct.",
        ),
        Assessment(
            "Volume",
            f"Reported volume {relative:.2f}× the preceding mean."
            if relative is not None
            else "Relative volume unavailable.",
            series.scope.volume_unit or "No eligible volume unit.",
        ),
        Assessment(
            "Data quality",
            f"{len(series.bars)}/{series.expected} eligible closed bars.",
            "Retrospective backfill."
            if series.scope.retrospective
            else "Availability checked as recorded.",
        ),
    )


def revision_delta(previous: tuple[Event, ...], revised: tuple[Event, ...]):
    """Identify changed versions without mutating either record set."""
    old = {event.id for event in previous}
    new = {event.id for event in revised}
    return tuple(sorted(old - new)), tuple(sorted(new - old))
