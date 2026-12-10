"""Exact trade research and separately labeled base-volume bar approximation."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Literal

from cryptorisk.technical.inputs import Scope, Series


@dataclass(frozen=True)
class Trade:
    id: str
    instrument: str
    venue: str
    time: datetime
    available: datetime
    quantity: Decimal
    price: Decimal

    def __post_init__(self):
        if (
            not self.id
            or self.time.utcoffset() is None
            or self.available.utcoffset() is None
            or self.available < self.time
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
class Trades:
    scope: Scope
    rows: tuple[Trade, ...]
    start: datetime
    cutoff: datetime

    def __post_init__(self):
        if (
            not self.scope.permitted
            or self.scope.price_basis != "spot"
            or self.scope.volume_unit != "base quantity"
            or self.start.utcoffset() is None
            or self.cutoff.utcoffset() is None
            or self.start >= self.cutoff
            or not 0 < len(self.rows) <= 100_000
            or len({trade.id for trade in self.rows}) != len(self.rows)
            or any(
                (trade.instrument, trade.venue) != (self.scope.instrument, self.scope.venue)
                or not self.start <= trade.time < self.cutoff
                or trade.available > self.cutoff
                for trade in self.rows
            )
        ):
            raise ValueError("Trade profile requires bounded, approved and compatible trades")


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


def trade_vwap(trades: Trades, anchor: datetime, cutoff: datetime | None = None) -> Decimal | None:
    cutoff = trades.cutoff if cutoff is None else cutoff
    if (
        anchor.utcoffset() is None
        or cutoff.utcoffset() is None
        or not trades.start <= anchor < cutoff <= trades.cutoff
    ):
        return None
    rows = [row for row in trades.rows if anchor <= row.time < cutoff and row.available <= cutoff]
    with localcontext() as context:
        context.prec = 100
        qty = sum(row.quantity for row in rows)
        return sum(row.price * row.quantity for row in rows) / qty if qty else None


def approximate_bar_vwap(
    series: Series, anchor: datetime, method: Literal["date", "UTC session", "confirmed event"]
) -> tuple[Decimal | None, ...]:
    if (
        series.eligibility()
        or series.scope.price_basis != "spot"
        or series.scope.volume_unit != "base quantity"
        or method not in {"date", "UTC session", "confirmed event"}
        or anchor.utcoffset() is None
        or not series.start <= anchor < series.end
    ):
        return (None,) * len(series.bars)
    out = []
    from datetime import UTC, timedelta

    with localcontext() as context:
        context.prec = 100
        total = qty = 0
        end = day = None
        valid = False
        for bar in series.bars:
            candle = bar.candle
            utc_day = bar.start.astimezone(UTC).date()
            start_session = method == "UTC session" and utc_day != day
            if start_session or end is None:
                total = qty = 0
                session_open = bar.start.astimezone(UTC).hour == 0 and bar.start.minute == 0
                valid = start_session and session_open and series.scope.interval <= 86400
            if bar.start < anchor:
                out.append(None)
            else:
                if method != "UTC session" and anchor <= bar.start < anchor + timedelta(
                    seconds=series.scope.interval
                ):
                    valid = True
                elif not start_session and end != bar.start:
                    valid = False
                total += (candle.high + candle.low + candle.close) * candle.volume
                qty += candle.volume
                out.append(total / (3 * qty) if valid and qty else None)
            end, day = bar.end, utc_day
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
        )
