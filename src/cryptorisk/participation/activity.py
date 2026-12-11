"""Observed trade-size and forced-order metrics with explicit population limits."""

from dataclasses import dataclass
from decimal import Decimal
from statistics import median

from cryptorisk.participation.contracts import ZERO, Clock, Instrument, number, positive, utc
from cryptorisk.participation.derivatives import exposure


@dataclass(frozen=True)
class Trade:
    instrument: Instrument
    clock: Clock
    event_id: str
    price: Decimal
    quantity: Decimal
    side: str

    def __post_init__(self):
        if not self.event_id or self.side not in {"buy", "sell"}:
            raise ValueError("Missing trade identity or side")
        positive(self.price)
        positive(self.quantity)


def small_trade_activity(rows, cutoff, start, stop, threshold):
    """Describe the supplied sample in the instrument quote currency."""
    if not utc(start) < utc(stop) <= utc(cutoff):
        raise ValueError("Invalid trade window")
    maximum = positive(threshold)
    trades = tuple(
        row for row in rows if start <= row.clock.observed < stop and row.clock.visible(cutoff)
    )
    if not trades:
        return None
    if (
        len(
            {(row.instrument, row.clock.receipt.source, row.clock.receipt.origin) for row in trades}
        )
        != 1
    ):
        raise ValueError("Trade size requires one instrument, unit and source")
    if len({row.event_id for row in trades}) != len(trades):
        raise ValueError("Duplicate trade identities")
    amounts = [exposure(row.instrument, row.quantity, row.price).quote for row in trades]
    small = [value for value in amounts if value <= maximum]
    return {
        "trades": len(amounts),
        "small trades": len(small),
        "median quote size": median(amounts),
        "small quote turnover": sum(small, ZERO),
        "relative small trade count": Decimal(len(small)) / len(amounts),
        "total quote turnover": sum(amounts, ZERO),
        "sample only": True,
    }


@dataclass(frozen=True)
class ForcedOrder:
    instrument: Instrument
    clock: Clock
    event_id: str
    order_side: str
    executed_quantity: Decimal
    average_price: Decimal
    sampled: bool

    def __post_init__(self):
        if not self.event_id or self.order_side not in {"buy", "sell"}:
            raise ValueError("Missing forced-order identity or side")
        number(self.executed_quantity, minimum=ZERO)
        positive(self.average_price)


def liquidation_activity(rows, cutoff, start, stop):
    """Deduplicate cumulative execution updates within an explicitly bounded sample."""
    if not utc(start) < utc(stop) <= utc(cutoff):
        raise ValueError("Invalid forced-order window")
    active = [row for row in rows if row.clock.observed < stop and row.clock.visible(cutoff)]
    if len({(r.instrument, r.clock.receipt.source, r.clock.receipt.origin) for r in active}) > 1:
        raise ValueError("Separate instruments and sources before computing executions")
    versions = {}
    scopes = {}
    for row in sorted(active, key=lambda r: (r.clock.observed, r.clock.available)):
        previous = versions.get(row.event_id)
        if previous is not None:
            if (
                previous.order_side != row.order_side
                or previous.executed_quantity > row.executed_quantity
                or (previous.clock.observed, previous.clock.available)
                == (row.clock.observed, row.clock.available)
                and previous != row
            ):
                raise ValueError("Inconsistent forced-order update")
        versions[row.event_id] = row
        if row.clock.observed < start:
            scopes[row.event_id] = row
    totals = {
        s: {"orders": 0, "native quantity": ZERO, "quote notional": ZERO} for s in ("long", "short")
    }
    for event, row in versions.items():
        previous = scopes.get(event)
        if row.clock.observed < start or row.executed_quantity <= (
            previous.executed_quantity if previous else ZERO
        ):
            continue
        prior = (
            exposure(previous.instrument, previous.executed_quantity, previous.average_price).quote
            if previous
            else ZERO
        )
        current = exposure(row.instrument, row.executed_quantity, row.average_price).quote
        if current <= prior:
            raise ValueError("Cumulative executed quote notional failed validation")
        t = totals["long" if row.order_side == "sell" else "short"]
        t["orders"] += 1
        t["native quantity"] += row.executed_quantity - (
            previous.executed_quantity if previous else ZERO
        )
        t["quote notional"] += current - prior
    return totals, any(row.sampled for row in active)
