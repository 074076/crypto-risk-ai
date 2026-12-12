"""Bitemporal market identities and explicitly scoped cross-sectional arithmetic."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from statistics import mean, pstdev

from cryptorisk.onchain.contracts import ONE, ZERO, utc

SECTORS = frozenset(
    {
        "Layer 1",
        "Layer 2",
        "DeFi",
        "AI",
        "Infrastructure",
        "Gaming",
        "Meme",
        "Stablecoins",
        "Other",
    }
)
VERSION = "universe-v1"


class Basis(StrEnum):
    LATEST = "Latest revised (retrospective)"
    PUBLIC = "Reconstructed public availability"
    RECORDED = "Recorded acquisition"


@dataclass(frozen=True)
class Cutoff:
    decision: datetime
    recorded: datetime
    basis: Basis

    def __post_init__(self):
        if not isinstance(self.basis, Basis):
            raise ValueError("Explicit information mode required")
        if utc(self.decision) > utc(self.recorded):
            raise ValueError("Research decision follows the frozen receipt boundary")

    def admits(self, measured, acquired, public):
        if measured > self.decision or acquired > self.recorded:
            return False
        if self.basis == Basis.LATEST:
            return True
        if self.basis == Basis.PUBLIC and public is None:
            return False
        if self.basis == Basis.RECORDED and acquired > self.decision:
            return False
        return public is None or public <= self.decision


@dataclass(frozen=True)
class Witness:
    dataset: str
    source: str
    revision: str
    measured: datetime
    acquired: datetime
    public: datetime | None
    permission: str
    methodology: str
    fingerprint: str

    def __post_init__(self):
        if (
            not all((self.dataset, self.source, self.revision, self.permission, self.methodology))
            or utc(self.acquired) < utc(self.measured)
            or self.public is not None
            and utc(self.public) < self.measured
            or len(self.fingerprint) != 64
            or any(x not in "0123456789abcdef" for x in self.fingerprint)
        ):
            raise ValueError("Invalid versioned source witness")

    def visible(self, cutoff: Cutoff, permissions: frozenset[str]) -> bool:
        return self.permission in permissions and cutoff.admits(
            self.measured, self.acquired, self.public
        )


@dataclass(frozen=True)
class Listing:
    asset: str
    instrument: str
    economic_identity: str
    venue: str
    currency: str
    network: str
    contract: str
    existence: datetime
    listed: datetime | None
    first_price: datetime | None
    delisted: datetime | None = None
    sector: str | None = None
    tags: tuple[str, ...] = ()
    status: str = "active"
    role: str = "primary"
    predecessor: str | None = None
    action: str | None = None
    unit_ratio: Decimal | None = None
    first_trading: datetime | None = None
    existence_basis: str = "documented existence"

    def __post_init__(self):
        if (
            not all((self.asset, self.instrument, self.economic_identity, self.venue, self.network))
            or self.currency != "USD"
            or self.listed is not None
            and utc(self.existence) > utc(self.listed)
            or self.first_price is not None
            and utc(self.first_price) < (self.listed or self.existence)
            or self.delisted is not None
            and utc(self.delisted) <= (self.listed or self.existence)
            or self.sector is not None
            and self.sector not in SECTORS
            or len(set(self.tags)) != len(self.tags)
            or not set(self.tags) <= SECTORS
            or self.status not in {"active", "suspended", "failed"}
            or self.role not in {"primary", "wrapped", "bridged"}
            or self.action not in {None, "migration", "redenomination", "fork"}
            or bool(self.action) != bool(self.predecessor)
            or self.predecessor == self.asset
            or self.unit_ratio is not None
            and not valid(self.unit_ratio, positive=True)
            or self.action == "redenomination"
            and self.unit_ratio is None
        ):
            raise ValueError("Incompatible historical identity or action")

    def eligible(self, decision):
        return (
            self.status == "active"
            and self.first_price is not None
            and (self.listed or self.existence) <= self.first_price <= decision
            and (self.delisted is None or decision < self.delisted)
        )


@dataclass(frozen=True)
class Version:
    key: str
    effective: datetime
    witness: Witness
    row: Listing | None

    def __post_init__(self):
        utc(self.effective)
        if not self.key or self.row is not None and self.key != self.row.instrument:
            raise ValueError("A universe revision requires its stable instrument identity")


@dataclass(frozen=True)
class Universe:
    events: tuple[Version, ...] = ()

    def __post_init__(self):
        if len(self.events) > 40_000:
            raise ValueError("Universe event budget exceeded")
        by_revision = {}
        for event in self.events:
            existing = by_revision.setdefault(event.witness.revision, event)
            if existing != event:
                raise ValueError("Conflicting universe revision identity")

    def view(self, cutoff, permissions, *, eligible_only=False) -> tuple[Version, ...]:
        visible = defaultdict(list)
        for event in self.events:
            if event.effective <= cutoff.decision and event.witness.visible(cutoff, permissions):
                visible[event.key].append(event)
        result = []
        for versions in visible.values():
            by_time = {}
            for event in versions:
                clock = (
                    event.witness.public if cutoff.basis == Basis.PUBLIC else event.witness.acquired
                )
                key = (event.effective, clock)
                prior = by_time.setdefault(key, event)
                if prior != event:
                    raise ValueError(
                        "Conflicting universe events at the same effective and information time"
                    )
            latest = by_time[max(by_time)]
            if latest.row and (not eligible_only or latest.row.eligible(cutoff.decision)):
                result.append(latest)
        return tuple(sorted(result, key=lambda item: item.key))


def valid(value, *, positive=False):
    return (
        isinstance(value, Decimal)
        and value.is_finite()
        and abs(value) <= Decimal("1e40")
        and (not positive or value > ZERO)
    )


@dataclass(frozen=True)
class MarketRow:
    listing: Listing
    cap: Decimal | None
    beginning_cap: Decimal | None
    change: Decimal | None
    turnover: Decimal | None = None
    above_average: bool | None = None
    new_high: bool | None = None
    new_low: bool | None = None
    volatility: Decimal | None = None
    witnesses: tuple[Witness, ...] = ()

    def __post_init__(self):
        if (
            any(
                x is not None and (not valid(x) or x < ZERO)
                for x in (self.cap, self.beginning_cap, self.turnover, self.volatility)
            )
            or self.change is not None
            and (not valid(self.change) or self.change < -ONE)
        ):
            raise ValueError("Invalid market values or units")


@dataclass(frozen=True)
class Market:
    expected: int
    caps: int
    total: Decimal | None
    btc: Decimal | None
    eth: Decimal | None
    ex_btc_eth: Decimal | None
    alt: Decimal | None
    stable: Decimal | None
    stable_share: Decimal | None
    turnover: Decimal | None
    hhi: Decimal | None
    effective: Decimal | None
    top_share: Decimal | None
    advances: int
    declines: int
    unchanged: int
    ratio: Decimal | None
    advancing_share: Decimal | None
    net: Decimal | None
    equal_weight: Decimal | None
    weighted: Decimal | None
    dispersion: Decimal | None
    above_share: Decimal | None
    highs: int | None
    lows: int | None
    volatility: Decimal | None
    leaders: tuple[tuple[str, Decimal], ...]


def market(rows: tuple[MarketRow, ...]) -> Market:
    if len(rows) > 10_000 or len({r.listing.instrument for r in rows}) != len(rows):
        raise ValueError("Duplicate or excessive market instruments")
    active = tuple(r for r in rows if r.listing.role == "primary")
    if len({r.listing.economic_identity for r in active}) != len(active):
        raise ValueError("Duplicate primary economic exposures")
    n = len(active)
    caps = tuple(r for r in active if r.cap is not None)
    have = {r.listing.asset: r.cap for r in caps}
    total = sum((r.cap for r in caps), ZERO) if caps else None
    stable = (
        sum((r.cap for r in caps if r.listing.sector == "Stablecoins"), ZERO)
        if caps and all(r.listing.sector is not None for r in active) and len(caps) == n
        else None
    )
    ex = (
        sum((r.cap for r in caps if r.listing.asset not in {"BTC", "ETH"}), ZERO)
        if total is not None and len(caps) == n
        else None
    )
    fractions = tuple(r.cap / total for r in caps) if total else ()
    hhi = sum((f * f for f in fractions), ZERO) if fractions else None
    moves = tuple(r for r in active if r.change is not None)
    up = sum(r.change > ZERO for r in moves)
    down = sum(r.change < ZERO for r in moves)
    k = len(moves)
    denominator = (
        sum((r.beginning_cap for r in moves), ZERO)
        if moves and all(r.beginning_cap is not None for r in moves)
        else None
    )
    ma = tuple(r.above_average for r in active if r.above_average is not None)
    highs = tuple(r.new_high for r in active if r.new_high is not None)
    lows = tuple(r.new_low for r in active if r.new_low is not None)
    vol = tuple(r.volatility for r in active if r.volatility is not None)
    return Market(
        n,
        len(caps),
        total,
        have["BTC"] / total if total and "BTC" in have else None,
        have["ETH"] / total if total and "ETH" in have else None,
        ex,
        ex - stable if ex is not None and stable is not None else None,
        stable,
        stable / total if total and stable is not None else None,
        sum((r.turnover for r in active), ZERO)
        if n and all(r.turnover is not None for r in active)
        else None,
        hhi,
        ONE / hhi if hhi else None,
        max(fractions) if fractions else None,
        up,
        down,
        k - up - down,
        Decimal(up) / down if down else None,
        Decimal(up) / k if k else None,
        Decimal(up - down) / k if k else None,
        mean(r.change for r in moves) if k else None,
        sum((r.beginning_cap * r.change for r in moves), ZERO) / denominator
        if denominator
        else None,
        pstdev(r.change for r in moves) if k >= 2 else None,
        Decimal(sum(ma)) / len(ma) if ma else None,
        sum(highs) if highs else None,
        sum(lows) if lows else None,
        mean(vol) if vol else None,
        tuple(sorted(((r.listing.asset, r.change) for r in moves), key=lambda x: (-x[1], x[0]))),
    )


def sectors(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row.listing.sector or "Unclassified"].append(row)
    return {sector: market(tuple(group)) for sector, group in sorted(groups.items())}
