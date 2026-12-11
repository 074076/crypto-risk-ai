"""Exact trade research and separately labeled base-volume bar approximation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from typing import Literal

from cryptorisk.models import Origin
from cryptorisk.technical.inputs import Scope, Series, bucket


@dataclass(frozen=True)
class Trade:
    id: str
    instrument: str
    venue: str
    time: datetime
    available: datetime
    quantity: Decimal
    price: Decimal
    provider: str | None = None
    currency: str | None = None
    volume_unit: str | None = None
    retrieved: datetime | None = None

    @property
    def known_at(self) -> datetime:
        return max(self.available, self.retrieved) if self.retrieved is not None else self.available

    def __post_init__(self):
        if (
            not self.id
            or self.time.utcoffset() is None
            or self.available.utcoffset() is None
            or self.available < self.time
            or (
                self.retrieved is not None
                and (self.retrieved.utcoffset() is None or self.retrieved < self.time)
            )
            or any(
                not isinstance(value, Decimal)
                or not value.is_finite()
                or value <= 0
                or value.adjusted() > 20
                or value.as_tuple().exponent < -18
                for value in (self.quantity, self.price)
            )
        ):
            raise ValueError("Invalid trade evidence")


@dataclass(frozen=True)
class CoverageReceipt:
    """Provider adapter's continuity evidence for its declared trade interval."""

    start: datetime
    end: datetime
    retrieved: datetime
    dataset: str
    provider: str
    instrument: str
    venue: str
    currency: str
    volume_unit: str
    reference: str
    complete: bool


@dataclass(frozen=True)
class Trades:
    scope: Scope
    rows: tuple[Trade, ...]
    start: datetime
    cutoff: datetime
    end: datetime | None = None
    coverage: CoverageReceipt | None = None

    @property
    def interval_end(self):
        return self.cutoff if self.end is None else self.end

    @property
    def complete(self):
        return self.coverage is not None and self.coverage.complete

    def __post_init__(self):
        if (
            not self.scope.permitted
            or self.scope.price_basis != "spot"
            or self.scope.volume_unit != "base quantity"
            or self.start.utcoffset() is None
            or self.cutoff.utcoffset() is None
            or self.interval_end.utcoffset() is None
            or not self.start < self.interval_end <= self.cutoff
            or (self.scope.origin == Origin.OBSERVED and self.end is None)
            or not 0 < len(self.rows) <= 100_000
            or len({trade.id for trade in self.rows}) != len(self.rows)
            or any(
                (trade.instrument, trade.venue) != (self.scope.instrument, self.scope.venue)
                or not self.start <= trade.time < self.interval_end
                or trade.known_at > self.cutoff
                or (
                    self.scope.origin == Origin.OBSERVED
                    and (
                        trade.retrieved is None
                        or (trade.provider, trade.currency, trade.volume_unit)
                        != (self.scope.provider, self.scope.currency, self.scope.volume_unit)
                    )
                )
                or any(
                    value is not None and value != expected
                    for value, expected in (
                        (trade.provider, self.scope.provider),
                        (trade.currency, self.scope.currency),
                        (trade.volume_unit, self.scope.volume_unit),
                    )
                )
                for trade in self.rows
            )
        ):
            raise ValueError("Trade profile requires bounded, approved and compatible trades")
        evidence = self.coverage
        if evidence and (
            any(
                value.utcoffset() is None
                for value in (evidence.start, evidence.end, evidence.retrieved)
            )
            or not evidence.reference.strip()
            or (evidence.start, evidence.end) != (self.start, self.interval_end)
            or not evidence.end <= evidence.retrieved <= self.cutoff
            or (evidence.complete and any(row.known_at > evidence.retrieved for row in self.rows))
            or (
                evidence.dataset,
                evidence.provider,
                evidence.instrument,
                evidence.venue,
                evidence.currency,
                evidence.volume_unit,
            )
            != (
                self.scope.dataset,
                self.scope.provider,
                self.scope.instrument,
                self.scope.venue,
                self.scope.currency,
                self.scope.volume_unit,
            )
        ):
            raise ValueError(
                "Trade coverage receipt does not match the source or observation interval"
            )


@dataclass(frozen=True)
class Profile:
    width: Decimal
    bins: tuple[tuple[Decimal, Decimal], ...]
    control: Decimal
    value_low: Decimal
    value_high: Decimal
    value_fraction: Decimal
    high_nodes: tuple[Decimal, ...]
    low_nodes: tuple[Decimal, ...]
    coverage: str
    observation_start: datetime
    observation_end: datetime
    coverage_reference: str | None


def trade_vwap(trades: Trades, anchor: datetime, cutoff: datetime | None = None) -> Decimal | None:
    cutoff = trades.cutoff if cutoff is None else cutoff
    if (
        anchor.utcoffset() is None
        or cutoff.utcoffset() is None
        or not trades.start <= anchor < cutoff <= trades.cutoff
    ):
        return None
    rows = [row for row in trades.rows if anchor <= row.time < cutoff and row.known_at <= cutoff]
    with localcontext() as context:
        context.prec = 100
        qty = sum(row.quantity for row in rows)
        return sum(row.price * row.quantity for row in rows) / qty if qty else None


def approximate_bar_vwap(
    series: Series,
    anchor: datetime,
    method: Literal["date", "UTC session", "confirmed event"],
    *,
    event_available: datetime | None = None,
) -> tuple[Decimal | None, ...]:
    interval = series.scope.interval
    if (
        series.eligibility()
        or series.scope.price_basis != "spot"
        or series.scope.volume_unit != "base quantity"
        or method not in {"date", "UTC session", "confirmed event"}
        or anchor.utcoffset() is None
        or not series.start <= anchor < series.end
        or bucket(anchor, interval) != anchor
        or (
            method == "UTC session"
            and (interval > 86400 or anchor.astimezone(UTC).time() != datetime.min.time())
        )
        or (
            method == "confirmed event"
            and (
                event_available is None
                or event_available.utcoffset() is None
                or event_available > anchor
            )
        )
    ):
        return (None,) * len(series.bars)
    out = []
    with localcontext() as context:
        context.prec = 100
        total = qty = 0
        expected = anchor
        day = None
        valid = True
        for bar in series.bars:
            if bar.start < anchor:
                out.append(None)
                continue
            if method == "UTC session" and bar.start.date() != day:
                day = bar.start.date()
                expected = bar.start.replace(hour=0, minute=0, second=0, microsecond=0)
                total = qty = 0
                valid = True
            valid = valid and bar.start == expected
            expected = bar.end
            candle = bar.candle
            if valid:
                total += (candle.high + candle.low + candle.close) * candle.volume
                qty += candle.volume
            out.append(total / (3 * qty) if valid and qty else None)
    return tuple(out)


def volume_profile(trades: Trades, width: Decimal, area: Decimal = Decimal(".7")) -> Profile:
    if (
        not width.is_finite()
        or width <= 0
        or width.as_tuple().exponent < -18
        or not area.is_finite()
        or not 0 < area <= 1
    ):
        raise ValueError("Invalid profile bin width or value-area fraction")
    with localcontext() as context:
        context.prec = 100
        bins: dict[int, Decimal] = {}
        for row in trades.rows:
            index = int(row.price // width)
            bins[index] = bins.get(index, Decimal(0)) + row.quantity
        start, end = min(bins), max(bins)
        if end - start >= 2000:
            raise ValueError("Choose a wider bin (maximum 2,000 bins)")
        total = sum(bins.values())
        control = min(bins, key=lambda index: (-bins[index], index))
        lower = upper = control
        covered = bins[control]
        while covered < total * area and (lower > start or upper < end):
            below = bins.get(lower - 1, Decimal(0)) if lower > start else Decimal(-1)
            above = bins.get(upper + 1, Decimal(0)) if upper < end else Decimal(-1)
            if below >= above:
                lower -= 1
                covered += below
            else:
                upper += 1
                covered += above
        nodes = sorted(bins, key=lambda index: (bins[index], index))
        count = max(1, len(nodes) // 4)
        lows = tuple(i * width for i in nodes[:count]) if len(nodes) > 1 else ()
        highs = tuple(i * width for i in nodes[-count:]) if len(nodes) > 1 else ()
        return Profile(
            width,
            tuple((i * width, bins.get(i, Decimal(0))) for i in range(start, end + 1)),
            control * width,
            lower * width,
            (upper + 1) * width,
            covered / total,
            highs,
            lows,
            "Coverage-attested provider interval" if trades.complete else "Supplied trades only",
            trades.start,
            trades.interval_end,
            trades.coverage.reference if trades.coverage else None,
        )
