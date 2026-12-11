"""Bitcoin-only mining and educational UTXO references."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from cryptorisk.onchain.contracts import DAY, NATIVE, ZERO, Asset, Chain, Finality, decimal, utc

BTC = NATIVE[Chain.BTC]
HALVING = 210_000


def subsidy(height: int) -> Decimal:
    if type(height) is not int or height < 0:
        raise ValueError("A nonnegative Bitcoin block height is required")
    halvings = height // HALVING
    return BTC.from_atomic(0 if halvings >= 64 else 5_000_000_000 >> halvings)


def miner_revenue(height: int, fee_satoshis: int) -> tuple[Decimal, Decimal | None]:
    fees = BTC.from_atomic(fee_satoshis)
    total = subsidy(height) + fees
    return total, fees / total if total else None


def estimated_hashrate(difficulty, elapsed_seconds):
    difficulty, elapsed = decimal(difficulty), decimal(elapsed_seconds)
    if not difficulty or not elapsed:
        raise ValueError("Hash rate needs positive difficulty and measured elapsed seconds")
    with localcontext() as ctx:
        ctx.prec = 64
        return difficulty * 2**32 / elapsed


def target_work(compact: int) -> int:
    if type(compact) is not int or not 0 < compact < 2**32 or compact & 0x00800000:
        raise ValueError("Invalid compact proof-of-work target")
    exponent = compact >> 24
    coefficient = compact & 0x007FFFFF
    target = (
        coefficient >> (8 * (3 - exponent))
        if exponent <= 3
        else coefficient << (8 * (exponent - 3))
    )
    if not 0 < target <= 0xFFFF << (8 * (0x1D - 3)):
        raise ValueError("Target outside Bitcoin mainnet proof-of-work range")
    return (1 << 256) // (target + 1)


@dataclass(frozen=True)
class WorkPoint:
    height: int
    block_hash: str
    parent: str
    timestamp: datetime
    bits: int
    finality: Finality


def work_rate(blocks: tuple[WorkPoint, ...]):
    if len(blocks) < 2 or any(
        b.finality not in {Finality.FINALIZED, Finality.CONFIRMED} for b in blocks
    ):
        raise ValueError("Complete canonical block scope required")
    if any(
        b.height != a.height + 1 or b.parent != a.block_hash
        for a, b in zip(blocks, blocks[1:], strict=False)
    ):
        raise ValueError("Missing block, reorganization or invalid parent")
    elapsed = utc(blocks[-1].timestamp) - utc(blocks[0].timestamp)
    micros = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
    if micros <= 0:
        raise ValueError("Hash rate requires a positive signed observed interval")
    with localcontext() as ctx:
        ctx.prec = 64
        return Decimal(sum(target_work(b.bits) for b in blocks[1:]) * 1_000_000) / micros


@dataclass(frozen=True)
class Output:
    outpoint: str
    asset: Asset
    satoshis: int
    created: datetime
    creation_price_usd: Decimal
    mark_available: datetime
    known: datetime
    spent: datetime | None = None
    spent_price_usd: Decimal | None = None
    spending_mark_available: datetime | None = None
    finality: Finality = Finality.FINALIZED
    universe: str = "educational-btc-utxo"

    def __post_init__(self):
        if (
            self.asset != BTC
            or not self.outpoint
            or not self.universe
            or self.satoshis <= 0
            or decimal(self.creation_price_usd) <= ZERO
            or utc(self.created) > utc(self.known)
            or utc(self.mark_available) > self.created
            or (self.spent is None) != (self.spent_price_usd is None)
            or (self.spent is None) != (self.spending_mark_available is None)
        ):
            raise ValueError(
                "UTXO reference requires complete BTC output and compatible historical USD marks"
            )
        if self.spent is not None and (
            not self.created <= utc(self.spent) <= self.known
            or decimal(self.spent_price_usd) <= ZERO
            or utc(self.spending_mark_available) > self.spent
        ):
            raise ValueError("Invalid spend clock or matched mark")
        BTC.from_atomic(self.satoshis)

    @property
    def quantity(self):
        return BTC.from_atomic(self.satoshis)


def _outputs(rows, cutoff, *, universe, complete, spent):
    rows = tuple(rows)
    if not complete or not rows or len({x.outpoint for x in rows}) != len(rows):
        raise ValueError("Complete, unique Bitcoin output universe required")
    if any(
        (row.spent is not None) != spent
        or row.universe != universe
        or row.known > utc(cutoff)
        or row.finality != Finality.FINALIZED
        for row in rows
    ):
        raise ValueError("Incompatible UTXO scope or unavailable historical revision")
    return rows


@dataclass(frozen=True)
class RealizedValue:
    realized_cap: Decimal
    realized_price: Decimal
    covered_supply: Decimal
    mvrv: Decimal | None
    short_supply: Decimal
    long_supply: Decimal


def realized_value(
    rows,
    cutoff: datetime,
    *,
    universe: str,
    complete: bool,
    expected_supply,
    market_price=None,
    market_universe=None,
    holder_days=155,
):
    rows = _outputs(rows, cutoff, universe=universe, complete=complete, spent=False)
    if type(holder_days) is not int or holder_days < 1:
        raise ValueError("Holder threshold must be a positive calendar duration")
    with localcontext() as ctx:
        ctx.prec = 96
        supply = sum((x.quantity for x in rows), ZERO)
        if not supply or supply != decimal(expected_supply):
            raise ValueError("Realized capitalization requires a compatible supply denominator")
        cap = sum((x.quantity * x.creation_price_usd for x in rows), ZERO)
        older = sum(
            (x.quantity for x in rows if utc(cutoff) - x.created >= holder_days * DAY), ZERO
        )
        if market_price is not None and (market_universe != universe or not decimal(market_price)):
            raise ValueError("Market capitalization must value the same supply universe")
        mvrv = None if market_price is None else supply * decimal(market_price) / cap
        return RealizedValue(cap, cap / supply, supply, mvrv, supply - older, older)


def spent_value(rows, cutoff: datetime, *, universe: str, complete: bool, minimum_age_days=0):
    rows = _outputs(rows, cutoff, universe=universe, complete=complete, spent=True)
    if type(minimum_age_days) is not int or minimum_age_days < 0:
        raise ValueError("Spent-output age filter must be nonnegative")
    rows = tuple(r for r in rows if r.spent - r.created >= minimum_age_days * DAY)
    if not rows:
        return None
    with localcontext() as ctx:
        ctx.prec = 96
        spend = sum((x.quantity * x.spent_price_usd for x in rows), ZERO)
        cost = sum((x.quantity * x.creation_price_usd for x in rows), ZERO)
        days = sum(
            (
                x.quantity
                * (Decimal((x.spent - x.created) // timedelta(microseconds=1)) / 86400000000)
                for x in rows
            ),
            ZERO,
        )
        return spend / cost, days
