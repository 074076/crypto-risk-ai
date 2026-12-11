"""Conservation-based stablecoin, DeFi and exchange calculations."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext

from cryptorisk.onchain.contracts import ONE, ZERO, Asset, Chain, decimal, utc
from cryptorisk.onchain.network import transfers_asof


@dataclass(frozen=True)
class AddressLabel:
    chain: Chain
    address: str
    exchange: str
    source: str
    method: str
    version: str
    valid_from: datetime
    available: datetime
    uncertainty: str
    permission: str
    verified: bool

    def __post_init__(self):
        if not all(
            (
                self.address,
                self.exchange,
                self.source,
                self.method,
                self.version,
                self.uncertainty,
                self.permission,
            )
        ) or utc(self.valid_from) > utc(self.available):
            raise ValueError("Attribution must carry an independently reviewable lineage")


@dataclass(frozen=True)
class ExchangeFlows:
    inflow: Decimal
    outflow: Decimal
    net: Decimal
    internal: Decimal
    unclassified: int
    transfers: int


def exchange_flows(
    rows,
    labels,
    asset: Asset,
    start: datetime,
    stop: datetime,
    cutoff: datetime,
    *,
    covered: frozenset[str],
    labels_complete: bool,
    permission: str,
    exchange: str | None = None,
) -> ExchangeFlows:
    if (
        not labels_complete
        or not covered
        or not permission
        or exchange is not None
        and exchange not in covered
        or not utc(start) < utc(stop) <= utc(cutoff)
    ):
        raise ValueError("Verified label and transfer coverage are required")
    labels = tuple(labels)
    if any(label.chain != asset.chain for label in labels):
        raise ValueError("Exchange labels belong to a different chain")
    selected = transfers_asof(rows, asset, cutoff, economic=True)
    selected = tuple(r for r in selected if start <= r.measured < stop)
    by_address = defaultdict(list)
    for label in labels:
        if label.verified and label.permission == permission and label.exchange in covered:
            by_address[label.address].append(label)

    def owner(address, observed):
        # Future discovery or correction cannot label a past historically available transfer.
        latest = [
            x for x in by_address[address] if x.valid_from <= observed and x.available <= observed
        ]
        if not latest:
            return None
        newest = max(x.available for x in latest)
        names = {x.exchange for x in latest if x.available == newest}
        if len(names) != 1:
            raise ValueError("Conflicting eligible exchange label revisions")
        return names.pop()

    before, after = ZERO, ZERO
    internal = ZERO
    unknown = 0
    with localcontext() as ctx:
        ctx.prec = 96
        for row in selected:
            left, right = owner(row.sender, row.measured), owner(row.recipient, row.measured)
            if left is None and right is None:
                unknown += 1
                continue
            # For a named exchange, transfers between two different exchanges enter its
            # individual account. For the covered group they stay inside the perimeter.
            left_in = left == exchange if exchange else left in covered
            right_in = right == exchange if exchange else right in covered
            if left_in and right_in:
                internal += row.quantity
            elif right_in:
                before += row.quantity
            elif left_in:
                after += row.quantity
        return ExchangeFlows(before, after, before - after, internal, unknown, len(selected))


@dataclass(frozen=True)
class SupplyReconciliation:
    expected_outstanding: Decimal
    reported_outstanding: Decimal
    unexplained: Decimal
    circulating: Decimal | None


def reconcile_supply(
    beginning, minted, burned, ending, *, other_adjustments="0", verified_noncirculating=None
) -> SupplyReconciliation:
    beginning, minted, burned, ending = map(decimal, (beginning, minted, burned, ending))
    with localcontext() as ctx:
        ctx.prec = 96
        expected = beginning + minted - burned + decimal(other_adjustments, signed=True)
        if expected < ZERO:
            raise ValueError("Reconciled supply cannot be negative")
        excluded = None if verified_noncirculating is None else decimal(verified_noncirculating)
        if excluded is not None and excluded > ending:
            raise ValueError("Noncirculating inventory exceeds outstanding supply")
        return SupplyReconciliation(
            expected, ending, ending - expected, None if excluded is None else ending - excluded
        )


@dataclass(frozen=True)
class Bridge:
    canonical: Asset
    destination: Asset
    mechanism: str
    escrow: Decimal
    destination_supply: Decimal
    verified: bool

    def __post_init__(self):
        if (
            self.canonical.chain == self.destination.chain
            or self.canonical.symbol != self.destination.symbol
            or self.mechanism not in {"lock-and-mint", "burn-and-mint"}
            or self.mechanism == "lock-and-mint"
            and self.destination.kind not in {"wrapped", "bridged"}
            or type(self.escrow) is not Decimal
            or type(self.destination_supply) is not Decimal
        ):
            raise ValueError("Invalid bridge identity or mechanism")
        decimal(self.escrow)
        decimal(self.destination_supply)


def economic_outstanding(
    canonical: Asset, base_outstanding, bridges: tuple[Bridge, ...], *, complete: bool
) -> Decimal:
    if not complete or len({b.destination for b in bridges}) != len(bridges):
        raise ValueError("Complete and nonoverlapping bridge inventory required")
    supply = decimal(base_outstanding)
    escrowed = ZERO
    increment = ZERO
    with localcontext() as ctx:
        ctx.prec = 96
        for bridge in bridges:
            if not bridge.verified or bridge.canonical != canonical:
                raise ValueError("Unverified bridge relationship")
            if bridge.mechanism == "lock-and-mint":
                if bridge.destination_supply != bridge.escrow:
                    raise ValueError(
                        "Wrapped outstanding differs from independently verified escrow"
                    )
                escrowed += bridge.escrow
            else:
                if bridge.escrow:
                    raise ValueError("Burn-and-mint must have no backing escrow counted at origin")
                increment += bridge.destination_supply
        if escrowed > supply:
            raise ValueError("Verified locked quantity exceeds canonical supply")
        return supply + increment


def peg_deviation(mark, *, reference="1"):
    mark, reference = decimal(mark), decimal(reference)
    if not reference or not mark:
        raise ValueError("Peg research requires a positive observed USD mark and reference")
    return mark / reference - ONE


@dataclass(frozen=True)
class Deployment:
    chain: Chain
    protocol: str
    address: str
    sector: str
    source: str
    methodology: str

    def __post_init__(self):
        if not all((self.protocol, self.address, self.sector, self.source, self.methodology)):
            raise ValueError("Incomplete DeFi deployment identity")


@dataclass(frozen=True)
class LockedBalance:
    deployment: Deployment
    asset: Asset
    collateral_id: str
    quantity: Decimal
    usd_price: Decimal
    receipt_token: bool = False

    def __post_init__(self):
        if (
            not self.collateral_id
            or self.asset.chain != self.deployment.chain
            or type(self.quantity) is not Decimal
            or type(self.usd_price) is not Decimal
            or decimal(self.usd_price) <= ZERO
        ):
            raise ValueError("Invalid locked collateral or historical USD valuation")
        decimal(self.quantity)

    @property
    def identity(self):
        return self.deployment, self.asset, self.collateral_id, self.receipt_token


@dataclass(frozen=True)
class TVLChange:
    starting_value: Decimal
    ending_value: Decimal
    valuation: Decimal
    quantity: Decimal


def tvl_change(before: LockedBalance, after: LockedBalance) -> TVLChange:
    if before.identity != after.identity:
        raise ValueError(
            "Valuation and quantity require an unchanged deployment and asset universe"
        )
    with localcontext() as ctx:
        ctx.prec = 96
        return TVLChange(
            before.quantity * before.usd_price,
            after.quantity * after.usd_price,
            before.quantity * (after.usd_price - before.usd_price),
            after.usd_price * (after.quantity - before.quantity),
        )


def covered_tvl(rows: tuple[LockedBalance, ...], *, exposure_verified: bool, economic=False):
    if not rows or economic and not exposure_verified:
        raise ValueError("Deduplicated TVL requires independently resolved collateral lineage")
    if len({r.identity for r in rows}) != len(rows):
        raise ValueError("Duplicate deployment observation")
    if len({(r.deployment.source, r.deployment.methodology) for r in rows}) != 1:
        raise ValueError("TVL aggregation requires a common source and metric methodology")
    base_ids = {r.collateral_id for r in rows if not r.receipt_token}
    if economic and (
        len(base_ids) != sum(not r.receipt_token for r in rows)
        or any(r.receipt_token and r.collateral_id not in base_ids for r in rows)
    ):
        raise ValueError("Ambiguous or missing underlying collateral")
    chosen = [r for r in rows if not economic or not r.receipt_token]
    with localcontext() as ctx:
        ctx.prec = 96
        totals = defaultdict(lambda: ZERO)
        for item in chosen:
            totals[item.deployment.protocol] += item.quantity * item.usd_price
        total = sum(totals.values(), ZERO)
        shares = {protocol: value / total for protocol, value in totals.items()} if total else {}
        hhi = sum((s * s for s in shares.values()), ZERO) if len(shares) >= 2 else None
        return total, shares, hhi


@dataclass(frozen=True)
class PegEpisode:
    start: datetime
    last_deviation: datetime
    days: int
    extreme: Decimal
    recovered_at: datetime | None
    state: str


def peg_episodes(rows, asset: Asset, cutoff: datetime, *, tolerance="0.01"):
    """Find consecutive archived USD deviations, with recovery require an eligible next close."""
    from cryptorisk.onchain.contracts import DAY, STABLES
    from cryptorisk.onchain.evidence import compatible_marks

    if asset not in {item.asset for item in STABLES.values()}:
        raise ValueError("Peg analysis requires a verified USD stablecoin identity")
    tolerance = decimal(tolerance)
    if not ZERO < tolerance < ONE:
        raise ValueError("A positive fractional tolerance below 100% is required")
    result = []
    current = []

    def finish(recovered, state):
        result.append(
            PegEpisode(
                current[0][0],
                current[-1][0],
                len(current),
                max((value for _, value in current), key=abs),
                recovered,
                state,
            )
        )
        current.clear()

    previous = None
    for end, row in compatible_marks(rows, asset, utc(cutoff)).items():
        if current and previous and end - previous != DAY:
            finish(None, "interrupted by missing observation")
        change = peg_deviation(row.value)
        if abs(change) >= tolerance:
            current.append((end, change))
        elif current:
            finish(end, "recovered in observed daily mark")
        previous = end
    if current:
        finish(None, "right-censored at archive boundary")
    return tuple(result)
