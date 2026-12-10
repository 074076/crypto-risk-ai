"""Closed-candle eligibility, provenance and whole-interval aggregation."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import localcontext
from hashlib import sha256
from itertools import groupby

from cryptorisk.live import HISTORY_IDS, reference_dataset
from cryptorisk.models import Candle, Origin
from cryptorisk.store import MarketSnapshot

INTERVALS = {"15m": 900, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
# 1970-01-05 Monday for UTC calendar weeks.
WEEK_ORIGIN = 345600


def bucket(timestamp: datetime, seconds: int) -> datetime:
    origin = WEEK_ORIGIN if seconds == INTERVALS["1w"] else 0
    value = int(timestamp.timestamp())
    return datetime.fromtimestamp(value - (value - origin) % seconds, UTC)


@dataclass(frozen=True)
class Scope:
    dataset: str
    asset: str
    instrument: str
    provider: str
    venue: str
    currency: str
    volume_unit: str | None
    interval: int
    origin: Origin
    permitted: bool
    snapshot: str
    price_basis: str = "spot"
    retrospective: bool = True


@dataclass(frozen=True)
class Bar:
    candle: Candle
    end: datetime
    available: datetime
    retrieved: datetime
    refs: tuple[str, ...]

    def __post_init__(self):
        if (
            any(value.utcoffset() is None for value in (self.end, self.available, self.retrieved))
            or not self.candle.start < self.end <= self.available
            or self.end > self.retrieved
            or not self.refs
        ):
            raise ValueError("Invalid closed-candle provenance")

    @property
    def start(self):
        return self.candle.start


@dataclass(frozen=True)
class Series:
    scope: Scope
    start: datetime
    end: datetime
    cutoff: datetime
    bars: tuple[Bar, ...]
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        interval = self.scope.interval
        if (
            any(value.utcoffset() is None for value in (self.start, self.end, self.cutoff))
            or interval not in INTERVALS.values()
            or self.start >= self.end
            or bucket(self.start, interval) != self.start
            or bucket(self.end, interval) != self.end
            or self.end > self.cutoff
            or self.expected > 10_000
        ):
            raise ValueError("Invalid closed UTC grid or cutoff")
        previous = None
        for bar in self.bars:
            if (
                not self.start <= bar.start < self.end
                or bucket(bar.start, interval) != bar.start
                or bar.end - bar.start != timedelta(seconds=interval)
                or max(bar.available, bar.retrieved) > self.cutoff
                or (previous is not None and previous >= bar.start)
            ):
                raise ValueError("Ineligible, duplicate or unordered candle")
            previous = bar.start

    @property
    def expected(self) -> int:
        return (self.end - self.start) // timedelta(seconds=self.scope.interval)

    @property
    def coverage(self) -> float:
        return len(self.bars) / self.expected

    def eligibility(self) -> str | None:
        if not self.scope.permitted:
            return "No approval for this dataset and research use."
        if not self.bars:
            return "No eligible closed candles."
        if self.scope.origin == Origin.SYNTHETIC:
            return None
        if self.coverage < 0.95:
            return "Below 95% eligible coverage."
        step = self.scope.interval
        if step < 86400 and self.end - self.start < timedelta(days=90):
            return "Intraday claims require 90 calendar days."
        if step == 86400 and len(self.bars) < 365:
            return "Daily claims require 365 eligible closed bars."
        if step == 604800 and len(self.bars) < 52:
            return "Weekly claims require 52 complete weeks from an eligible source."
        return None

    def segments(self):
        step = timedelta(seconds=self.scope.interval)
        for _, group in groupby(enumerate(self.bars), lambda pair: pair[1].start - pair[0] * step):
            yield tuple(bar for _, bar in group)


def from_coinlore(snapshot: MarketSnapshot, cutoff: datetime) -> Series:
    """Read only the two already-approved local CoinLore daily reference identities."""
    dataset = snapshot.dataset
    if dataset.model_dump(mode="json") not in [
        reference_dataset(asset).model_dump(mode="json") for asset in HISTORY_IDS
    ]:
        raise ValueError("Unapproved CoinLore technical-analysis dataset")
    identity = dataset.instrument
    scope = Scope(
        dataset.dataset_id,
        identity.base.symbol,
        identity.instrument_id,
        dataset.provider,
        identity.venue,
        identity.quote.symbol,
        "USD reported volume",
        dataset.interval_seconds,
        Origin.OBSERVED,
        True,
        str(snapshot.token.commit_id),
        "aggregate reference",
    )
    chosen = {c.start: c.model_dump(mode="json") for c in snapshot.candles}
    events = {}
    for event in snapshot.events:
        revision = event.revision
        candle = revision.candle
        if candle is None or chosen.get(candle.start) != candle.model_dump(mode="json"):
            continue
        close = candle.start + timedelta(days=1)
        pulled = event.receipt.retrieved_at
        availability = max(revision.available_at, close)
        if pulled >= close and max(availability, pulled) <= cutoff:
            if candle.start in events:
                raise ValueError("Multiple eligible revision records for one candle")
            events[candle.start] = Bar(candle, close, availability, pulled, (event.event_id,))
    warnings = (
        (f"{len(snapshot.quarantined)} quarantined observation records in the source window.",)
        if snapshot.quarantined
        else ()
    )
    return Series(
        scope,
        snapshot.window.start,
        snapshot.window.end,
        cutoff,
        tuple(events[stamp] for stamp in sorted(events)),
        warnings,
    )


def aggregate(source: Series, interval: int) -> Series:
    """Aggregate complete constituent grids on the same source and quote basis."""
    step = source.scope.interval
    if interval not in INTERVALS.values() or interval <= step or interval % step:
        raise ValueError("Aggregation requires a supported larger integral interval")
    start = bucket(source.start, interval)
    if start < source.start:
        start += timedelta(seconds=interval)
    end = bucket(source.end, interval)
    if end <= start:
        raise ValueError("No complete target interval in the declared source window")
    output = []
    for anchor, members in groupby(source.bars, lambda bar: bucket(bar.start, interval)):
        group = tuple(members)
        if not start <= anchor < end or len(group) != interval // step:
            continue
        if any(bar.start != anchor + timedelta(seconds=i * step) for i, bar in enumerate(group)):
            continue
        with localcontext() as context:
            context.prec = 55
            volume = sum(bar.candle.volume for bar in group)
        candle = Candle(
            start=anchor,
            open=group[0].candle.open,
            close=group[-1].candle.close,
            high=max(bar.candle.high for bar in group),
            low=min(bar.candle.low for bar in group),
            volume=volume,
        )
        output.append(
            Bar(
                candle,
                group[-1].end,
                max(bar.available for bar in group),
                max(bar.retrieved for bar in group),
                tuple(ref for bar in group for ref in bar.refs),
            )
        )
    scope = replace(
        source.scope,
        interval=interval,
        snapshot=sha256(f"{source.scope.snapshot}/{interval}".encode()).hexdigest(),
        permitted=source.eligibility() is None,
    )
    return Series(scope, start, end, source.cutoff, tuple(output), source.warnings)


def aligned_as_of(higher: Series, at: datetime, lower: Series) -> Bar | None:
    """Select the most recent strictly available compatible higher-timeframe bar."""
    a, b = higher.scope, lower.scope
    if (
        higher.eligibility()
        or lower.eligibility()
        or at > min(higher.cutoff, lower.cutoff)
        or a.origin != b.origin
        or a.interval <= b.interval
        or (a.instrument, a.provider, a.venue, a.currency, a.price_basis)
        != (b.instrument, b.provider, b.venue, b.currency, b.price_basis)
    ):
        return None
    return next(
        (bar for bar in reversed(higher.bars) if max(bar.available, bar.retrieved, bar.end) <= at),
        None,
    )
