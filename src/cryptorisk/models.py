"""Validated identities, candle values, and recorded observation events."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, ClassVar, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

DAY = 86_400
REQUEST_DAYS = 365
ANALYTICAL_DAYS = 10_000
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Price = Annotated[Decimal, Field(gt=0, max_digits=38, decimal_places=18)]
Volume = Annotated[Decimal, Field(ge=0, max_digits=38, decimal_places=18)]


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Origin(StrEnum):
    OBSERVED = "observed"
    SYNTHETIC = "synthetic-test"


class ErrorCode(StrEnum):
    UNAPPROVED = "unapproved"
    TIMEOUT = "timeout"
    NETWORK = "network_denied_or_unavailable"
    RATE_LIMIT = "rate_limited"
    COOLDOWN = "provider_cooldown"
    OUTAGE = "provider_unavailable"
    RESPONSE = "response_rejected"
    SCHEMA = "schema_error"
    NO_DATA = "no_eligible_data"
    STORAGE = "storage_unavailable"


class Asset(FrozenModel):
    asset_id: Identifier
    symbol: Identifier
    kind: Literal["crypto", "fiat", "stablecoin"]


class Instrument(FrozenModel):
    instrument_id: Identifier
    venue: Identifier
    provider_symbol: Identifier
    base: Asset
    quote: Asset
    market: Literal["spot", "reference"] = "spot"

    @model_validator(mode="after")
    def currencies_differ(self):
        if self.base.asset_id == self.quote.asset_id:
            raise ValueError("Base and quote must be distinct assets")
        return self


class Dataset(FrozenModel):
    dataset_id: Identifier
    provider: Identifier
    instrument: Instrument
    interval_seconds: Annotated[int, Field(gt=0, le=DAY)]
    schema_version: Annotated[int, Field(ge=1)] = 1
    origin: Origin = Origin.OBSERVED


class MarketWindow(FrozenModel):
    """Bounded storage and analytical range on a half-open time grid."""

    max_days: ClassVar[int] = ANALYTICAL_DAYS
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def check_window(self):
        if not timedelta(0) < self.end - self.start <= timedelta(days=self.max_days):
            raise ValueError(f"Choose a positive window of at most {self.max_days} days")
        return self

    @field_validator("start", "end")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    def starts(self, seconds: int) -> tuple[datetime, ...]:
        step = timedelta(seconds=seconds)
        width = self.end - self.start
        if any(
            mark.microsecond or int(mark.timestamp()) % seconds for mark in (self.start, self.end)
        ):
            raise ValueError("Window must align with the UTC candle grid")
        if width // step > 10_000:
            raise ValueError("Window exceeds the supported number of intervals")
        return tuple(self.start + step * i for i in range(width // step))


class ProviderWindow(MarketWindow):
    max_days: ClassVar[int] = REQUEST_DAYS


class DisplayWindow(MarketWindow):
    max_days: ClassVar[int] = REQUEST_DAYS


def request_windows(window: MarketWindow) -> Iterator[ProviderWindow]:
    start = window.start
    while start < window.end:
        end = min(start + timedelta(days=REQUEST_DAYS), window.end)
        yield ProviderWindow(start=start, end=end)
        start = end


class QuarantineReason(StrEnum):
    INVALID = "invalid"
    CONFLICT = "conflict"
    DELAYED_CONFLICT = "delayed_conflict"


class Candle(FrozenModel):
    start: AwareDatetime
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Volume

    @field_validator("start")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @field_validator("open", "high", "low", "close", "volume", mode="before")
    @classmethod
    def numeric(cls, value):
        if not isinstance(value, (int, str, Decimal)) or isinstance(value, bool):
            raise ValueError("Expected a finite decimal")
        return value

    @field_validator("open", "high", "low", "close", "volume")
    @classmethod
    def canonical(cls, value: Decimal) -> Decimal:
        # String trimming avoids Decimal.normalize() rounding at the context precision.
        if value.is_zero():
            return Decimal(0)
        text = format(value, "f")
        return Decimal(text.rstrip("0").rstrip(".") if "." in text else text)

    @model_validator(mode="after")
    def check_bounds(self):
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("OHLC prices are outside the candle low/high bounds")
        return self


class Revision(FrozenModel):
    start: AwareDatetime
    available_at: AwareDatetime
    publication_at: AwareDatetime | None = None
    availability_basis: Literal["first_observed", "authoritative_source"]
    source_event: Identifier | None = None
    source_sequence: Annotated[int, Field(ge=0, le=2**63 - 1)] | None = None
    candle: Candle | None = None

    @model_validator(mode="after")
    def validate_event(self):
        if self.candle is not None and self.candle.start != self.start:
            raise ValueError("Revision and candle observation starts must match")
        if self.availability_basis == "authoritative_source":
            if self.source_event is None or self.publication_at is None:
                raise ValueError("Authoritative versions require an event ID and publication time")
        elif any(
            v is not None for v in (self.source_event, self.publication_at, self.source_sequence)
        ):
            raise ValueError("Unversioned data cannot supply authoritative event metadata")
        if self.publication_at and self.available_at < self.publication_at:
            raise ValueError("Availability cannot precede publication")
        return self

    def fingerprint(self, schema_version: int) -> str:
        payload = self.candle.model_dump_json() if self.candle else "retracted"
        return sha256(f"{schema_version}:{payload}".encode()).hexdigest()


class Receipt(FrozenModel):
    receipt_id: Identifier
    window: MarketWindow
    retrieved_at: AwareDatetime
    recorded_at: AwareDatetime | None = None
    raw_hashes: tuple[Digest, ...] = ()
    error: ErrorCode | None = None
    quarantined: tuple[AwareDatetime, ...] = ()
    conflicting: tuple[AwareDatetime, ...] = ()

    @model_validator(mode="after")
    def check_time(self):
        if self.recorded_at is not None and self.recorded_at < self.retrieved_at:
            raise ValueError("Recorded time cannot precede retrieval")
        if not set(self.conflicting) <= set(self.quarantined):
            raise ValueError("Conflicting starts must also be quarantined")
        return self
