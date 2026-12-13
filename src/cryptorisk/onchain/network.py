"""Canonical block revisions and transaction-level reference analytics."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal, localcontext
from statistics import median

from cryptorisk.onchain.contracts import (
    NATIVE,
    ZERO,
    Asset,
    Chain,
    Finality,
    Metric,
    Observation,
    decimal,
    utc,
)

MAX_BLOCKS = 20_000
TX_CATEGORIES = {
    Chain.BTC: {"bitcoin"},
    Chain.ETH: {"ethereum transaction", "erc20 log", "internal trace"},
    Chain.SOL: {"solana vote", "solana non-vote"},
}


@dataclass(frozen=True)
class Block:
    chain: Chain
    height: int
    block_hash: str
    parent_hash: str | None
    measured: datetime
    included: datetime
    transactions: tuple[str, ...] = ()
    slot: int | None = None

    def __post_init__(self):
        if (
            self.chain not in TX_CATEGORIES
            or type(self.height) is not int
            or self.height < 0
            or not self.block_hash
            or self.parent_hash == self.block_hash
            or utc(self.measured) > utc(self.included)
            or len(set(self.transactions)) != len(self.transactions)
            or self.chain == Chain.SOL
            and (type(self.slot) is not int or self.slot < self.height)
            or self.chain != Chain.SOL
            and self.slot is not None
        ):
            raise ValueError("Invalid block identity, chronology or transaction set")


@dataclass(frozen=True)
class ChainRevision:
    acquired: datetime
    blocks: tuple[Block, ...]
    finalized: str | None
    confirmed: str | None
    replaced: frozenset[str]


@dataclass(frozen=True)
class CanonicalLedger:
    """An append-only bounded log of complete canonical checkpoint-to-tip views."""

    chain: Chain
    checkpoint_height: int
    checkpoint_hash: str
    _history: list[ChainRevision] = field(
        default_factory=list, init=False, repr=False, compare=False
    )

    @property
    def history(self) -> tuple[ChainRevision, ...]:
        return tuple(self._history)

    def publish(
        self, blocks: tuple[Block, ...], acquired: datetime, *, finalized=None, confirmed=None
    ) -> ChainRevision:
        acquired = utc(acquired)
        if not blocks or len(blocks) > MAX_BLOCKS or len(self.history) >= 32:
            raise ValueError("Canonical revision exceeds its budget or has no blocks")
        if (blocks[0].height, blocks[0].block_hash) != (
            self.checkpoint_height,
            self.checkpoint_hash,
        ):
            raise ValueError("Snapshot must begin at the configured trusted checkpoint")
        if any(b.chain != self.chain or b.included > acquired for b in blocks):
            raise ValueError("Wrong chain or block receipt predates inclusion")
        for parent, child in zip(blocks, blocks[1:], strict=False):
            if (
                child.height != parent.height + 1
                or child.parent_hash != parent.block_hash
                or (self.chain == Chain.SOL and child.slot <= parent.slot)
            ):
                raise ValueError("Broken block-parent continuity")
        by_hash = {b.block_hash: b for b in blocks}
        txids = {tx for b in blocks for tx in b.transactions}
        if len(by_hash) != len(blocks):
            raise ValueError("Canonical revision contains duplicate block identity")
        # Bitcoin's historical duplicate coinbase IDs can require outpoint-aware imports.
        if len(txids) != sum(len(b.transactions) for b in blocks):
            raise ValueError("Duplicate transaction in the supplied canonical scope")
        if any(
            root is not None and (self.chain == Chain.BTC or root not in by_hash)
            for root in (finalized, confirmed)
        ):
            raise ValueError("Explicit finality requires a canonical Ethereum or Solana root")
        if confirmed and finalized and by_hash[confirmed].height < by_hash[finalized].height:
            raise ValueError("The confirmed root cannot precede the finalized root")
        replaced = frozenset()
        if self.history:
            previous = self.history[-1]
            if acquired <= previous.acquired:
                raise ValueError("Revision acquisition times must increase")
            prior = {b.block_hash: b for b in previous.blocks}
            if any(prior[key] != by_hash[key] for key in prior.keys() & by_hash.keys()):
                raise ValueError("An existing block hash cannot be rewritten")
            if previous.finalized and (
                finalized not in by_hash
                or previous.finalized not in by_hash
                or by_hash[previous.finalized].height > by_hash[finalized].height
            ):
                raise ValueError("Finalized ancestry cannot be silently replaced")
            replaced = frozenset(prior.keys() - by_hash.keys())
        result = ChainRevision(acquired, blocks, finalized, confirmed, replaced)
        self._history.append(result)
        return result

    def view(self, cutoff: datetime) -> ChainRevision | None:
        cutoff = utc(cutoff)
        return next((r for r in reversed(self.history) if r.acquired <= cutoff), None)

    def status(self, block_hash: str, cutoff: datetime) -> Finality | None:
        snap = self.view(cutoff)
        if snap is None:
            return None
        current = {b.block_hash: b for b in snap.blocks}
        if block_hash not in current:
            if block_hash in snap.replaced:
                return Finality.REORGANIZED
            return (
                Finality.ORPHANED
                if any(
                    block_hash in old.replaced
                    for old in self.history
                    if old.acquired <= snap.acquired
                )
                else None
            )
        block = current[block_hash]
        if self.chain == Chain.BTC:
            # Six confirmations are a bounded research policy, not absolute consensus finality.
            return (
                Finality.CONFIRMED
                if snap.blocks[-1].height - block.height + 1 >= 6
                else Finality.INCLUDED
            )
        if snap.finalized and block.height <= current[snap.finalized].height:
            return Finality.FINALIZED
        if snap.confirmed and block.height <= current[snap.confirmed].height:
            return Finality.CONFIRMED
        return Finality.INCLUDED

    def eligible_blocks(self, cutoff: datetime) -> tuple[Block, ...]:
        snap = self.view(cutoff)
        if snap is None:
            return ()
        limit = (
            snap.blocks[-1].height - 5
            if self.chain == Chain.BTC
            else next((b.height for b in snap.blocks if b.block_hash == snap.finalized), -1)
        )
        return tuple(b for b in snap.blocks if b.height <= limit)

    def eligible_transactions(self, cutoff: datetime) -> frozenset[str]:
        return frozenset(tx for b in self.eligible_blocks(cutoff) for tx in b.transactions)


@dataclass(frozen=True)
class Transfer:
    asset: Asset
    txid: str
    leg: str
    sender: str
    recipient: str
    quantity: Decimal
    measured: datetime
    available: datetime
    finality: Finality
    category: str
    successful: bool
    change: bool | None = None
    block_hash: str | None = None

    def __post_init__(self):
        if (
            type(self.quantity) is not Decimal
            or decimal(self.quantity) <= ZERO
            or not all((self.txid, self.leg, self.sender, self.recipient))
            or utc(self.measured) > utc(self.available)
            or self.category not in TX_CATEGORIES.get(self.asset.chain, ())
            or type(self.successful) is not bool
            or self.change is not None
            and self.asset.chain != Chain.BTC
        ):
            raise ValueError("Invalid transfer quantity, category, clock or identity")


def canonical_transfers(ledger: CanonicalLedger, rows, asset: Asset, cutoff: datetime):
    """Rebuild the eligible activity input from the as-of canonical, finalized branch."""
    if asset.chain != ledger.chain:
        raise ValueError("Canonical ledger and transfer asset disagree")
    blocks = {b.block_hash: frozenset(b.transactions) for b in ledger.eligible_blocks(cutoff)}
    selected = []
    for row in rows:
        if row.asset != asset or not row.block_hash:
            raise ValueError("Block-qualified transfer and asset identity are required")
        if row.txid in blocks.get(row.block_hash, ()):
            status = Finality.CONFIRMED if asset.chain == Chain.BTC else Finality.FINALIZED
            selected.append(replace(row, finality=status))
    return transfers_asof(selected, asset, cutoff)


def transfers_asof(rows, asset: Asset, cutoff: datetime, *, economic=False) -> tuple[Transfer, ...]:
    cutoff = utc(cutoff)
    unique: dict[tuple[str, str], Transfer] = {}
    for row in rows:
        if row.asset != asset:
            raise ValueError("Incompatible transfer identities")
        if row.available > cutoff or (
            row.finality != Finality.FINALIZED
            and not (asset.chain == Chain.BTC and row.finality == Finality.CONFIRMED)
        ):
            continue
        key = (row.txid, row.leg)
        if key in unique and unique[key] != row:
            raise ValueError("Conflicting transfer or reorganization without a canonical view")
        unique[key] = row
    if economic and asset.chain == Chain.BTC and any(row.change is None for row in unique.values()):
        raise ValueError("Adjusted Bitcoin volume needs verified change-output classification")
    return tuple(
        sorted(
            (
                r
                for r in unique.values()
                if not economic
                or (
                    r.successful
                    and r.change is not True
                    and r.sender != r.recipient
                    and r.category != "solana vote"
                )
            ),
            key=lambda r: (r.measured, r.txid, r.leg),
        )
    )


@dataclass(frozen=True)
class Activity:
    transactions: int
    sending: int
    receiving: int
    active: int
    newly_observed: int | None
    economic_volume: Decimal | None
    transactions_per_second: Decimal


def address_activity(
    rows,
    asset: Asset,
    start: datetime,
    stop: datetime,
    cutoff: datetime,
    *,
    category: str,
    successful: bool | None = None,
    history: frozenset[str] | None = None,
    economic=False,
) -> Activity:
    if category not in TX_CATEGORIES.get(asset.chain, ()) or not utc(start) < utc(stop) <= utc(
        cutoff
    ):
        raise ValueError("Activity requires one documented category and a closed window")
    selected = tuple(
        r
        for r in transfers_asof(rows, asset, cutoff, economic=economic)
        if r.category == category
        and utc(start) <= r.measured < utc(stop)
        and (successful is None or r.successful == successful)
    )
    sending = {r.sender for r in selected}
    receiving = {r.recipient for r in selected}
    active = sending | receiving
    transactions = len({r.txid for r in selected})
    with localcontext() as ctx:
        ctx.prec = 64
        return Activity(
            transactions,
            len(sending),
            len(receiving),
            len(active),
            None if history is None else len(active - history),
            sum((r.quantity for r in selected), ZERO) if economic else None,
            Decimal(transactions) / decimal(str((stop - start).total_seconds())),
        )


@dataclass(frozen=True)
class FeeSummary:
    total: Decimal
    mean: Decimal
    median: Decimal
    spread: Decimal


def fee_summary(fees) -> FeeSummary | None:
    values = tuple(decimal(f) for f in fees)
    if not values:
        return None
    with localcontext() as ctx:
        ctx.prec = 64
        total = sum(values, ZERO)
        return FeeSummary(total, total / len(values), median(values), max(values) - min(values))


def ethereum_fee(
    gas_used: int, effective_wei: int, *, base_wei: int | None = None, blob_fee_wei: int = 0
) -> tuple[Decimal, Decimal | None, Decimal | None]:
    values = (
        (gas_used, effective_wei, blob_fee_wei)
        if base_wei is None
        else (gas_used, effective_wei, blob_fee_wei, base_wei)
    )
    if any(type(v) is not int or not 0 <= v < 2**64 for v in values) or (
        base_wei is not None and base_wei > effective_wei
    ):
        raise ValueError("Invalid actual gas or fee data")
    eth = NATIVE[Chain.ETH]
    return (
        eth.from_atomic(gas_used * effective_wei + blob_fee_wei),
        None if base_wei is None else eth.from_atomic(gas_used * base_wei + blob_fee_wei),
        None if base_wei is None else eth.from_atomic(gas_used * (effective_wei - base_wei)),
    )


def utilization(chain: Chain, used: int, capacity: int, *, basis: str) -> Decimal:
    valid = {
        Chain.BTC: ("block weight", 4_000_000),
        Chain.ETH: ("gas used / block gas limit", capacity),
        Chain.SOL: ("consumed compute units / verified block compute capacity", capacity),
    }
    if (
        type(used) is not int
        or type(capacity) is not int
        or not 0 <= used <= capacity
        or not capacity
        or valid[chain] != (basis, capacity)
    ):
        raise ValueError("Capacity and observation must use the chain-specific admissible basis")
    return Decimal(used) / capacity


def large_transfers(rows, asset: Asset, cutoff: datetime, threshold, *, prices=None):
    """Return inclusively selected legs and volume, using exact historical price witnesses."""
    threshold = decimal(threshold)
    selected = []
    observations = transfers_asof(rows, asset, cutoff, economic=True)
    with localcontext() as ctx:
        ctx.prec = 64
        for row in observations:
            value = row.quantity
            if prices is not None:
                mark: Observation | None = prices.get(row.measured.date())
                if (
                    mark is None
                    or mark.asset != asset
                    or mark.metric != Metric.PRICE
                    or mark.end > row.measured
                    or not mark.visible(min(utc(cutoff), row.measured))
                ):
                    raise ValueError(
                        "Historical transfer valuation requires a then-available approved USD mark"
                    )
                value *= mark.value
            if value >= threshold:
                selected.append((row, value))
        return tuple(selected), sum((value for _, value in selected), ZERO)


@dataclass(frozen=True)
class BalanceBracket:
    lower: Decimal
    upper: Decimal | None
    addresses: int
    native_balance: Decimal
    supply_share: Decimal | None


def balance_distribution(balances, thresholds, *, covered_supply=None):
    """Half-open native balance brackets over one named address snapshot."""
    balances = tuple(balances)
    if len({address for address, _ in balances}) != len(balances):
        raise ValueError("Balance distribution requires unique addresses")
    thresholds = tuple(decimal(x) for x in thresholds)
    if not thresholds or thresholds[0] != ZERO or thresholds != tuple(sorted(set(thresholds))):
        raise ValueError("Balance boundaries must be unique and start at zero")
    values = tuple(decimal(amount) for _address, amount in balances)
    supply = None if covered_supply is None else decimal(covered_supply)
    with localcontext() as ctx:
        ctx.prec = 96
        if supply is not None and sum(values, ZERO) > supply:
            raise ValueError("Observed balances exceed the verified supply denominator")
        result = []
        for lower, upper in zip(thresholds, (*thresholds[1:], None), strict=True):
            members = [v for v in values if v >= lower and (upper is None or v < upper)]
            total = sum(members, ZERO)
            result.append(
                BalanceBracket(
                    lower, upper, len(members), total, total / supply if supply else None
                )
            )
        return tuple(result)
