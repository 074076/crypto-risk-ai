"""Instrument identities, bounded numbers and point-in-time evidence."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from hashlib import sha256

from cryptorisk.participation import VERSION

ZERO = Decimal(0)
ONE = Decimal(1)
DAY = timedelta(days=1)


def number(value, *, minimum=None) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):
        raise ValueError("Use exact integers or decimals")
    token = str(value)
    if not 1 <= len(token) <= 80:
        raise ValueError("Numeric field outside length limit")
    try:
        result = Decimal(token)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal") from exc
    if (
        not result.is_finite()
        or (result and not -24 <= result.adjusted() <= 24)
        or (minimum is not None and result < minimum)
    ):
        raise ValueError("Number outside research bounds")
    return result


def positive(value) -> Decimal:
    amount = number(value, minimum=ZERO)
    if not amount:
        raise ValueError("Expected a positive value")
    return amount


class Kind(StrEnum):
    SPOT = "spot"
    LINEAR = "linear perpetual"
    INVERSE = "inverse perpetual"
    DATED = "dated future"
    FUTURES_BOOK = "futures report across expiries"
    OPTION = "option"


@dataclass(frozen=True)
class Instrument:
    symbol: str
    venue: str
    asset: str
    quote: str
    margin: str
    settlement: str
    kind: Kind
    multiplier: Decimal | None
    quantity_unit: str
    expiry: datetime | None = None
    funding_hours: int | None = None
    inverse_dated: bool = False

    def __post_init__(self):
        if (
            self.asset not in {"BTC", "ETH"}
            or not all((self.symbol, self.venue, self.quote, self.margin, self.settlement))
            or self.quantity_unit not in {"base", "contracts"}
            or (
                self.quantity_unit == "contracts"
                and self.multiplier is None
                and self.kind != Kind.FUTURES_BOOK
            )
            or (self.quantity_unit == "base" and self.multiplier is not None)
            or (self.kind in {Kind.DATED, Kind.OPTION}) != (self.expiry is not None)
            or (self.expiry is not None and self.expiry.utcoffset() is None)
            or (self.funding_hours is not None and self.kind not in {Kind.LINEAR, Kind.INVERSE})
            or (self.funding_hours is not None and not 1 <= self.funding_hours <= 24)
            or (self.inverse_dated and self.kind != Kind.DATED)
            or (
                self.inverse
                and (self.quantity_unit != "contracts" or self.settlement != self.asset)
            )
        ):
            raise ValueError("Invalid instrument specification")
        if self.multiplier is not None:
            positive(self.multiplier)

    @property
    def inverse(self) -> bool:
        return self.kind == Kind.INVERSE or self.inverse_dated


def utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return value.astimezone(UTC)


def date_boundary(value: date) -> datetime:
    return datetime.combine(value + DAY, time.min, UTC)


@dataclass(frozen=True)
class Receipt:
    source: str
    origin: str
    permission: str
    retrieved: datetime
    fingerprint: str

    def __post_init__(self):
        utc(self.retrieved)
        if (
            self.origin not in {"direct", "imported", "synthetic"}
            or not self.source
            or not self.permission
            or not self.fingerprint
        ):
            raise ValueError("Invalid acquisition receipt")


@dataclass(frozen=True)
class Clock:
    observed: datetime
    receipt: Receipt
    revision: str
    published: datetime | None = None
    dependencies: tuple[str, ...] = ()

    def __post_init__(self):
        utc(self.observed)
        if not self.revision or self.observed > self.receipt.retrieved:
            raise ValueError("Invalid observation")
        if (
            self.published is not None
            and not self.observed <= utc(self.published) <= self.receipt.retrieved
        ):
            raise ValueError("Invalid publication")

    @property
    def available(self) -> datetime:
        return self.receipt.retrieved

    def visible(self, cutoff: datetime, *, retrospective=False) -> bool:
        cutoff = utc(cutoff)
        if not retrospective:
            return self.available <= cutoff
        release = self.published or date_boundary(utc(self.observed).date())
        return release <= cutoff


@dataclass(frozen=True)
class Observation:
    metric: str
    instrument: Instrument
    clock: Clock
    value: Decimal
    unit: str
    interval: timedelta | None = None
    population: str | None = None
    methodology: str = VERSION

    def __post_init__(self):
        number(self.value)
        if (
            not self.metric
            or not self.unit
            or (self.interval is not None and self.interval <= timedelta())
        ):
            raise ValueError("Invalid observation metadata")


def asof(rows, cutoff: datetime, *, max_age: timedelta, retrospective=False):
    """Latest visible revision for a single comparable series."""
    cutoff = utc(cutoff)
    if max_age < timedelta():
        raise ValueError("Freshness must be nonnegative")
    rows = tuple(rows)
    identities = {
        (
            row.metric,
            row.instrument,
            row.unit,
            row.interval,
            row.population,
            row.clock.receipt.origin,
            row.clock.receipt.source,
        )
        for row in rows
    }
    if len(identities) > 1:
        raise ValueError("Mixed research series")
    choices = [
        row
        for row in rows
        if row.clock.visible(cutoff, retrospective=retrospective)
        and timedelta() <= cutoff - row.clock.observed <= max_age
    ]
    if not choices:
        return None
    newest = max((row.clock.observed, row.clock.available) for row in choices)
    matching = {row for row in choices if (row.clock.observed, row.clock.available) == newest}
    if len(matching) != 1:
        raise ValueError("Conflicting revisions at the same availability")
    return matching.pop()


def rate_of_change(
    before: Observation, after: Observation, name: str, cutoff: datetime
) -> Observation | None:
    if (
        (
            before.metric,
            before.instrument,
            before.unit,
            before.interval,
            before.clock.receipt.origin,
        )
        != (after.metric, after.instrument, after.unit, after.interval, after.clock.receipt.origin)
        or after.interval is None
        or after.clock.observed - before.clock.observed != after.interval
        or not before.clock.visible(cutoff)
        or not after.clock.visible(cutoff)
    ):
        raise ValueError("Change requires exact adjacent comparable observations")
    if before.value <= ZERO:
        return None
    refs = before.clock.revision, after.clock.revision
    receipt = max((before.clock.receipt, after.clock.receipt), key=lambda item: item.retrieved)
    revision = sha256(f"{name}|{refs}".encode()).hexdigest()
    clock = Clock(after.clock.observed, receipt, revision, dependencies=refs)
    return Observation(
        name, after.instrument, clock, after.value / before.value - ONE, "fraction", after.interval
    )
