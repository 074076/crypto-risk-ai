"""Descriptive technical evidence and explicit revision comparisons."""

from dataclasses import dataclass

from cryptorisk.technical.indicators import Study
from cryptorisk.technical.structure import Event


@dataclass(frozen=True)
class Assessment:
    topic: str
    finding: str
    qualification: str


TERMINAL_STATES = frozenset({"expired", "invalidated", "filled", "superseded"})
REPLACED_KINDS = frozenset(
    {
        "Support zone",
        "Resistance zone",
        "Ascending support line",
        "Descending resistance line",
        "Fibonacci and range references",
    }
)


def retired_at(events: tuple[Event, ...]) -> dict[str, Event]:
    """First terminal or replacement event for each retireable parent."""
    parents = {event.id: event for event in events}
    retired = {}
    for event in events:
        previous = parents.get(event.parent)
        replaces = previous and event.kind in REPLACED_KINDS and event.kind == previous.kind
        resolves = event.kind in {"High-side sweep candidate", "Low-side sweep candidate"}
        if previous and (event.state in TERMINAL_STATES or replaces or resolves):
            retired.setdefault(previous.id, event)
    return retired


def current_events(study: Study, events: tuple[Event, ...]) -> tuple[Event, ...]:
    start = tuple(study.source.segments())[-1][0].start
    return tuple(event for event in events if event.confirmed > start)


def latest_status(result, segment_length: int, prior_segment: bool) -> str:
    if result.values and result.values[-1] is not None:
        return "Available at latest eligible bar"
    if segment_length < result.warmup:
        return (
            "Unavailable after gap · current warm-up" if prior_segment else "Insufficient warm-up"
        )
    return "Unavailable at latest eligible bar · input or denominator"


def summarize(study: Study, events: tuple[Event, ...]) -> tuple[Assessment, ...]:
    if study.unavailable:
        return (Assessment("Data quality", study.unavailable, "Analysis unavailable."),)
    series = study.source
    bar = series.bars[-1]
    recent = current_events(study, events)
    retired = retired_at(recent)
    current_price = float(bar.candle.close)

    def last(name):
        return study.indicators[name].values[-1] if name in study.indicators else None

    def latest(*kinds, active=False):
        return next(
            (
                event
                for event in reversed(recent)
                if event.kind in kinds and (not active or event.id not in retired)
            ),
            None,
        )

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
    if average is not None and slope is not None and (current_price - average) * slope < 0:
        alternative += " Slope and close location point in opposite directions."
    rsi, histogram = last("RSI"), last("MACD histogram")
    momentum_context = (
        f"MACD histogram {histogram:+.4g} {series.scope.currency}."
        if histogram is not None
        else "MACD histogram unavailable."
    )
    if rsi is not None and histogram is not None and (rsi - 50) * histogram < 0:
        momentum_context += " RSI and histogram point in opposite directions."
    relative = last("Relative volume")
    atr, bandwidth = last("ATR percentage"), last("Bandwidth")
    trend_event = latest(
        "Potential bullish structure",
        "Potential bearish structure",
        "Range-bound structure",
        "Ambiguous structure",
        "Transitional structure",
    )
    support = latest("Support zone", active=True)
    resistance = latest("Resistance zone", active=True)
    zones = [
        f"{item.kind} {item.price[0]:.6g}–{item.price[1]:.6g}"
        for item in (support, resistance)
        if item
    ]
    breakout = latest(
        "Resistance breakout",
        "Support breakdown",
        "Failed breakout",
        "Failed breakdown",
        "High-side sweep candidate",
        "Low-side sweep candidate",
        "Unconfirmed penetration",
        "Wick-only structural breach",
        active=True,
    )
    return (
        Assessment("Trend", trend, alternative),
        Assessment(
            "Momentum",
            f"RSI {rsi:.1f} / 100." if rsi is not None else "RSI unavailable.",
            momentum_context,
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
            " · ".join(zones) if zones else "No active reaction zone in the current segment.",
            "Expired, invalidated and superseded levels stay in the historical log.",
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
            (
                "Retrospective backfill. "
                if series.scope.retrospective
                else "Recorded availability. "
            )
            + f"{len(events) - len(recent)} earlier-segment signals kept as historical evidence.",
        ),
    )


def revision_delta(previous: tuple[Event, ...], revised: tuple[Event, ...]):
    """Identify changed versions without mutating either record set."""
    old = {event.id for event in previous}
    new = {event.id for event in revised}
    return tuple(sorted(old - new)), tuple(sorted(new - old))
