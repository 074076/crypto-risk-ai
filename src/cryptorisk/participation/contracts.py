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
    FUND = "investment product"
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
            self.asset not in {"BTC", "ETH", "SOL"}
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
    inputs: tuple["InputRevision", ...] = ()
    source_observed: datetime | None = None

    def __post_init__(self):
        utc(self.observed)
        # Binance candles report the inclusive last millisecond of a half-open interval.
        if self.source_observed is not None and not (
            -timedelta(milliseconds=1) <= utc(self.source_observed) - self.observed
            and self.source_observed <= self.receipt.retrieved
        ):
            raise ValueError("Invalid original observation clock")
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
        # This is the calendar-only hypothesis. Consumers must apply a separate receipt cutoff.
        release = self.published or date_boundary(utc(self.observed).date())
        return release <= cutoff

    def research_visible(self, decision_at: datetime, snapshot_at: datetime) -> bool:
        """Historical decision features freeze receipts at the actual decision clock."""
        decision_at, snapshot_at = utc(decision_at), utc(snapshot_at)
        if decision_at > snapshot_at:
            raise ValueError("Decision cutoff follows available snapshot")
        return self.visible(decision_at)


@dataclass(frozen=True)
class InputRevision:
    revision: str
    metric: str
    instrument: Instrument
    unit: str
    observed: datetime
    published: datetime | None
    receipt: Receipt
    interval: timedelta | None
    population: str | None
    methodology: str
    source_observed: datetime | None = None


PERPETUALS = {Kind.LINEAR, Kind.INVERSE}
DERIVATIVES = PERPETUALS | {Kind.DATED}
RATIOS = {
    "market account ratio": "venue accounts",
    "top-trader account ratio": "top-trader accounts",
    "top-trader position ratio": "top-trader positions",
    "reported taker ratio": "venue taker volume",
}
FUNDING = {
    "settled funding",
    "predicted funding",
    "daily funding",
    "funding percentile",
    "funding streak",
}
DERIVED_RATES = {
    "OI quantity change",
    "OI notional change",
    "premium",
    "spot price return",
    "derivatives price return",
    "spot volume change",
    "derivatives volume change",
    "derivatives/spot turnover",
    "spot taker imbalance",
    "derivatives taker imbalance",
    "attention change",
    "volatility expansion",
    "depth change",
    "OI percentile",
}


def validate_metric(row):
    metric, inst = row.metric, row.instrument
    quote = inst.quote
    known = (
        FUNDING
        | DERIVED_RATES
        | RATIOS.keys()
        | {
            "spot",
            "index",
            "mark",
            "last",
            "turnover",
            "base turnover",
            "taker buy",
            "taker sell",
            "signed taker volume",
            "reported open interest quantity",
            "reported open interest notional",
            "OI absolute quantity change",
            "OI valuation contribution",
            "OI quantity contribution",
            "product flow",
            "forced-order cumulative notional",
            "long liquidation execution notional",
            "short liquidation execution notional",
        }
    )
    if metric not in known:
        raise ValueError(f"Unregistered financial metric {metric}")
    if row.interval is None or not row.methodology:
        raise ValueError("Financial observations require an interval and methodology")
    if metric in FUNDING:
        valid = inst.kind in PERPETUALS and row.unit == (
            "events" if metric == "funding streak" else "fraction"
        )
    elif metric in RATIOS:
        valid = (
            inst.kind in DERIVATIVES and row.unit == "ratio" and row.population == RATIOS[metric]
        )
    elif metric in {"spot", "index", "mark", "last"}:
        valid = (
            row.unit == quote
            and row.value > ZERO
            and (
                inst.kind == Kind.SPOT if metric in {"spot", "index"} else inst.kind in DERIVATIVES
            )
        )
    elif metric in DERIVED_RATES:
        valid = row.unit == "fraction"
        if metric.startswith(("OI ", "derivatives")) or metric == "premium":
            valid = valid and inst.kind in DERIVATIVES
        if metric.startswith("spot "):
            valid = valid and inst.kind == Kind.SPOT
        if metric in {"spot price return", "derivatives price return"} and row.clock.inputs:
            expected = "spot" if metric == "spot price return" else "last"
            valid = (
                valid
                and len(row.clock.inputs) == 2
                and {w.observed for w in row.clock.inputs} == set(row.window)
                and all(
                    w.instrument == inst and w.metric == expected and w.interval == row.interval
                    for w in row.clock.inputs
                )
            )
    elif metric in {
        "base turnover",
        "reported open interest quantity",
        "OI absolute quantity change",
    }:
        oi = metric != "base turnover"
        valid = row.unit == ("contracts" if oi and inst.inverse else inst.asset) and (
            not oi or inst.kind in DERIVATIVES
        )
    elif metric in {"taker buy", "taker sell", "signed taker volume"}:
        valid = row.unit in {inst.asset, quote}
    else:
        valid = row.unit == quote and (
            not metric.startswith(("reported open", "OI ", "short liquidation", "long liquidation"))
            or inst.kind in DERIVATIVES
        )
    if not valid:
        raise ValueError(f"Incompatible instrument, unit or population for {metric}")
    if metric in RATIOS or metric in {
        "turnover",
        "base turnover",
        "taker buy",
        "taker sell",
        "reported open interest quantity",
        "reported open interest notional",
    }:
        number(row.value, minimum=ZERO)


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
        # Legacy synthetic/adversarial examples are admitted by their individual calculation gates.
        if self.clock.receipt.origin != "synthetic":
            if self.instrument.asset == "SOL":
                raise ValueError("SOL observed data has no approved instrument registry entry")
            validate_metric(self)

    @property
    def window(self):
        return (
            self.clock.observed - self.interval if self.interval else self.clock.observed,
            self.clock.observed,
        )

    @property
    def revisions(self) -> tuple[InputRevision, ...]:
        if self.clock.inputs:
            return self.clock.inputs
        return (
            InputRevision(
                self.clock.revision,
                self.metric,
                self.instrument,
                self.unit,
                self.clock.observed,
                self.clock.published,
                self.clock.receipt,
                self.interval,
                self.population,
                self.methodology,
                self.clock.source_observed,
            ),
        )


def series_key(row):
    clock = row.clock
    source = clock.receipt.source
    # Completed archive periods differ in URL while retaining the same official dataset family.
    if source.startswith("https://data.binance.vision/data/futures/um/"):
        source = source.rsplit("/", 1)[0]
    return (
        row.metric,
        row.instrument,
        row.unit,
        row.interval,
        row.population,
        row.methodology,
        source,
        clock.receipt.permission,
        clock.receipt.origin == "synthetic",
    )


def derive(metric, value, instrument, unit, interval, end, inputs, cutoff, *, population=None):
    inputs = tuple(inputs)
    if not inputs or any(not o.clock.visible(cutoff) or o.clock.observed > end for o in inputs):
        raise ValueError("Derived observations require visible inputs at the research cutoff")
    revisions = tuple(dict.fromkeys(r for item in inputs for r in item.revisions))
    scopes = {r.receipt.origin == "synthetic" for r in revisions}
    if len(scopes) != 1:
        raise ValueError("Synthetic and observed inputs cannot be combined")
    latest = max(r.receipt.retrieved for r in revisions)
    if latest < end:
        raise ValueError("Observation window has not closed")
    origins = {r.receipt.origin for r in revisions}
    origin = "synthetic" if True in scopes else "imported" if "imported" in origins else "direct"
    digest = sha256(
        repr((VERSION, metric, instrument, unit, interval, end, revisions)).encode()
    ).hexdigest()
    receipt = Receipt(
        "Derived witness",
        origin,
        " | ".join(sorted({r.receipt.permission for r in revisions})),
        latest,
        digest,
    )
    reference_ids = tuple(dict.fromkeys(r.revision for r in revisions))
    return Observation(
        metric,
        instrument,
        Clock(end, receipt, digest, dependencies=reference_ids, inputs=revisions),
        value,
        unit,
        interval,
        population,
    )


def asof(rows, cutoff: datetime, *, max_age: timedelta, retrospective=False):
    """Latest visible revision for a single comparable series."""
    cutoff = utc(cutoff)
    if max_age < timedelta():
        raise ValueError("Freshness must be nonnegative")
    rows = tuple(rows)
    identities = {series_key(row) for row in rows}
    if len(identities) > 1:
        raise ValueError("Mixed research series")
    choices = [
        row
        for row in rows
        if row.clock.available <= cutoff
        and row.clock.visible(cutoff, retrospective=retrospective)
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
        series_key(before) != series_key(after)
        or after.interval is None
        or after.clock.observed - before.clock.observed != after.interval
        or not before.clock.visible(cutoff)
        or not after.clock.visible(cutoff)
    ):
        raise ValueError("Change requires exact adjacent comparable observations")
    if before.value <= ZERO:
        return None
    return derive(
        name,
        after.value / before.value - ONE,
        after.instrument,
        "fraction",
        after.interval,
        after.clock.observed,
        (before, after),
        cutoff,
    )
