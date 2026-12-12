"""Economic observations with separate reference, vintage and receipt clocks."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from zoneinfo import ZoneInfo

from cryptorisk.onchain.contracts import DAY, decimal, midnight, revision, utc

THOUSAND = Decimal(1000)
MILLION = THOUSAND**2
BILLION = THOUSAND**3


class Frequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class Basis(StrEnum):
    LATEST = "Latest revised snapshot"
    PUBLIC = "Reconstructed public vintage"
    RECORDED = "Recorded application receipt"


@dataclass(frozen=True)
class SeriesSpec:
    key: str
    label: str
    country: str
    institution: str
    frequency: Frequency
    unit: str
    currency: str | None
    seasonality: str
    definition: str
    provider: str
    source: str
    rights: str
    timezone: str = "America/New_York"
    multiplier: Decimal = Decimal(1)
    family: str | None = None

    def period(self, day: date) -> tuple[date, date]:
        if self.key == "OMB_FY17_RECEIPTS":
            month = 7 if day.year + 1 <= 1976 else 10
            start = date(day.year, month, 1)
            stop = date(day.year + 1, month, 1)
            if day != start:
                raise ValueError("Invalid fiscal-year label")
            return start, stop
        if self.frequency in {Frequency.DAILY, Frequency.WEEKLY}:
            if self.frequency == Frequency.WEEKLY and day.weekday() != 2:
                raise ValueError("Wednesday observations required")
            # These weekly stock series represent an as-of Wednesday level.
            return day, day + DAY
        width = {Frequency.MONTHLY: 1, Frequency.QUARTERLY: 3, Frequency.ANNUAL: 12}[self.frequency]
        if day.day != 1 or (day.month - 1) % width:
            raise ValueError("Invalid period label")
        month = day.month - 1 + width
        return day, date(day.year + month // 12, month % 12 + 1, 1)


@dataclass(frozen=True)
class Receipt:
    acquired: datetime
    source: str
    fingerprint: str
    origin: Literal["direct", "imported", "fixture"]
    rights: str
    attested: bool = False
    series_identity: str | None = None

    def __post_init__(self):
        utc(self.acquired)
        if (
            not self.source.startswith("https://")
            or not self.rights
            or len(self.fingerprint) != 64
            or any(c not in "0123456789abcdef" for c in self.fingerprint)
            or self.origin not in {"direct", "imported", "fixture"}
            or self.origin == "imported"
            and not self.attested
        ):
            raise ValueError("Invalid source receipt")


def dated_boundary(day: date, timezone: str) -> datetime:
    """First instant after the entire publisher-local calendar date."""
    return utc(datetime.combine(day + DAY, datetime.min.time(), ZoneInfo(timezone)))


@dataclass(frozen=True)
class Observation:
    spec: SeriesSpec
    day: date
    value: Decimal | None
    receipt: Receipt
    published: datetime | None = None
    vintage: date | None = None
    vintage_end: date | None = None
    withdrawn: bool = False

    def __post_init__(self):
        _, stop = self.spec.period(self.day)
        reference_bound = (
            stop
            if self.spec.frequency in {Frequency.MONTHLY, Frequency.QUARTERLY, Frequency.ANNUAL}
            else self.day
        )
        if (
            self.receipt.rights != self.spec.rights
            or midnight(stop) > self.receipt.acquired
            or (self.value is None) != self.withdrawn
            or self.published is not None
            and utc(self.published).astimezone(ZoneInfo(self.spec.timezone)).date()
            < reference_bound
            or self.published is not None
            and utc(self.published) > self.receipt.acquired
            or self.vintage is not None
            and not reference_bound <= self.vintage <= self.receipt.acquired.date()
            or self.vintage_end is not None
            and (self.vintage is None or self.vintage_end < self.vintage)
        ):
            raise ValueError("Invalid reference period, receipt or public vintage")
        if self.value is not None:
            if type(self.value) is not Decimal:
                raise ValueError("Economic observations require exact Decimal values")
            decimal(self.value, signed=True)
            if self.spec.unit in {"price index", "positive level"} and self.value <= 0:
                raise ValueError("Level must be positive")
            if self.spec.unit == "people" and (
                self.value < 0 or self.value != self.value.to_integral_value()
            ):
                raise ValueError("Invalid person count")

    @property
    def period(self) -> tuple[date, date]:
        return self.spec.period(self.day)

    @property
    def public_at(self) -> datetime | None:
        if self.vintage is not None:
            boundary = dated_boundary(self.vintage, self.spec.timezone)
            return max(boundary, self.published or boundary)
        return self.published

    @property
    def available(self) -> datetime:
        return max(self.receipt.acquired, self.public_at or self.receipt.acquired)

    @property
    def identity(self) -> str:
        return revision(
            "macro-observation-v1",
            self.spec,
            self.day,
            self.value,
            self.receipt,
            self.published,
            self.vintage,
            self.vintage_end,
            self.withdrawn,
        )


def _select(rows, cutoff, basis):
    candidates = defaultdict(list)
    for row in rows:
        public = row.public_at
        if public is None or public > cutoff:
            continue
        if row.vintage_end not in (None, date.max) and cutoff >= dated_boundary(
            row.vintage_end + DAY, row.spec.timezone
        ):
            continue
        if basis == Basis.RECORDED and row.available > cutoff:
            continue
        candidates[(row.spec.key, row.day)].append((public, row))
    answer = []
    for series in candidates.values():
        if (
            len({row.spec for _, row in series}) != 1
            or len({row.receipt.origin == "fixture" for _, row in series}) != 1
        ):
            raise ValueError("Incompatible observation identities")
        by_clock = defaultdict(list)
        for clock, row in series:
            by_clock[clock].append(row)
        latest = None
        for clock in sorted(by_clock):
            group = by_clock[clock]
            if len({(r.value, r.withdrawn, r.vintage, r.published) for r in group}) != 1:
                raise ValueError("Conflicting same-time observation revisions")
            new = min(group, key=lambda r: (r.receipt.acquired, r.identity))
            if latest is None or (new.value, new.withdrawn, new.vintage, new.published) != (
                latest.value,
                latest.withdrawn,
                latest.vintage,
                latest.published,
            ):
                latest = new
        if latest is not None and not latest.withdrawn:
            answer.append(latest)
    return tuple(sorted(answer, key=lambda r: (r.spec.key, r.day)))


@dataclass(frozen=True)
class Dataset:
    spec: SeriesSpec
    receipt: Receipt
    rows: tuple[Observation, ...]
    mode: Literal["snapshot", "partial", "vintages"]
    missing: frozenset[date] = frozenset()

    def __post_init__(self):
        if (
            self.receipt.rights != self.spec.rights
            or self.mode not in {"snapshot", "partial", "vintages"}
            or len(self.rows) + len(self.missing) > 30_000
            or any(row.spec != self.spec or row.receipt != self.receipt for row in self.rows)
            or self.mode == "vintages"
            and any(r.public_at is None or r.vintage is None for r in self.rows)
            or self.mode != "vintages"
            and any(r.vintage is not None for r in self.rows)
            or self.missing & {r.day for r in self.rows}
        ):
            raise ValueError("Incompatible archive or import size")
        for stamp in self.missing:
            self.spec.period(stamp)


@dataclass(frozen=True)
class HistoryView:
    observations: tuple[Observation, ...]
    ambiguous: frozenset[date]


@dataclass(frozen=True)
class Book:
    snapshots: tuple[Dataset, ...] = ()

    def add(self, dataset: Dataset, *, permitted: bool):
        from cryptorisk.macro.registry import ALFRED_URL, SERIES

        source = (
            ALFRED_URL
            if dataset.mode == "vintages" and dataset.receipt.origin != "fixture"
            else dataset.spec.source
        )
        if (
            not permitted
            or dataset.spec != SERIES.get(dataset.spec.key)
            or dataset.receipt.source != source
        ):
            raise ValueError("Source permission and a registered identity are required")
        if dataset in self.snapshots:
            return self
        snapshots = (*self.snapshots, dataset)
        if len(snapshots) > 80 or sum(len(s.rows) + len(s.missing) for s in snapshots) > 200_000:
            raise ValueError("Session archive limit reached")
        return Book(snapshots)

    def view(self, key: str, cutoff: datetime, basis: Basis, *, permitted: bool) -> HistoryView:
        if not permitted:
            return HistoryView((), frozenset())
        cutoff = utc(cutoff)
        scoped = tuple(s for s in self.snapshots if s.spec.key == key)
        if (
            len({s.spec for s in scoped}) > 1
            or len({s.receipt.origin == "fixture" for s in scoped}) > 1
        ):
            raise ValueError("Incompatible dataset or synthetic provenance")
        if basis in {Basis.PUBLIC, Basis.RECORDED}:
            vintages = [
                s
                for s in scoped
                if s.mode == "vintages"
                and (s.receipt.origin == "fixture" or s.receipt.series_identity == key)
                and (basis == Basis.PUBLIC or s.receipt.acquired <= cutoff)
            ]
            partial = tuple(s for s in scoped if s.mode == "partial")
            if vintages:
                newest = max(s.receipt.acquired for s in vintages)
                latest = {s for s in vintages if s.receipt.acquired == newest}
                if len(latest) != 1:
                    raise ValueError("Conflicting same-time vintage archives")
                partial += (latest.pop(),)
            rows = tuple(r for s in partial for r in s.rows if r.public_at is not None)
            return HistoryView(_select(rows, cutoff, basis), frozenset())
        # Latest revised snapshots are rebuilt at the requested receipt cutoff. A blank
        # or omitted prior value is withheld until a replacement supplies it again.
        groups = defaultdict(list)
        for s in scoped:
            if s.mode != "vintages" and s.receipt.acquired <= cutoff:
                groups[s.receipt.acquired].append(s)
        current = {}
        ambiguous = set()
        for stamp in sorted(groups):
            sources = groups[stamp]
            if len(sources) > 1 and any(s.mode == "snapshot" for s in sources):
                if len({(s.receipt.fingerprint, s.mode) for s in sources}) != 1:
                    raise ValueError("Conflicting same-time archive replacements")
            delivered = defaultdict(list)
            missing = set()
            for s in sources:
                missing.update(s.missing)
                for row in s.rows:
                    delivered[row.day].append(row)
            if missing & delivered.keys():
                raise ValueError("Conflicting observation and ambiguous gap")
            if any(s.mode == "snapshot" for s in sources):
                missing.update(current.keys() - delivered.keys())
            for blank in missing:
                current.pop(blank, None)
            ambiguous.update(missing)
            for day, rows in delivered.items():
                if len({(r.value, r.withdrawn, r.published) for r in rows}) != 1:
                    raise ValueError("Conflicting same-time observation revisions")
                item = min(rows, key=lambda r: r.identity)
                if item.withdrawn:
                    current.pop(day, None)
                elif day not in current or (current[day].value, current[day].published) != (
                    item.value,
                    item.published,
                ):
                    current[day] = item
                ambiguous.discard(day)
        return HistoryView(tuple(current[d] for d in sorted(current)), frozenset(ambiguous))
