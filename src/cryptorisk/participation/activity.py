"""Observed trade-size and forced-order metrics with explicit population limits."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import median

from cryptorisk.participation.contracts import (
    ZERO,
    Clock,
    Instrument,
    Observation,
    derive,
    number,
    positive,
    utc,
)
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
    created: datetime | None = None
    cumulative_quote: Decimal | None = None
    cancelled: bool = False

    def __post_init__(self):
        if not self.event_id or self.order_side not in {"buy", "sell"}:
            raise ValueError("Missing forced-order identity or side")
        number(self.executed_quantity, minimum=ZERO)
        if self.executed_quantity:
            positive(self.average_price)
        else:
            number(self.average_price, minimum=ZERO)
        if self.created is not None and utc(self.created) > self.clock.observed:
            raise ValueError("Order creation follows update")
        if self.cumulative_quote is not None:
            number(self.cumulative_quote, minimum=ZERO)
            if bool(self.cumulative_quote) != bool(self.executed_quantity):
                raise ValueError("Quantity and executed notional disagree")


@dataclass(frozen=True)
class LiquidationWindow:
    totals: dict
    sampled: bool
    left_censored: tuple[str, ...]
    continuity_verified: bool
    revisions: tuple[str, ...]


def _executed_quote(row):
    if row.cumulative_quote is not None:
        return row.cumulative_quote
    return (
        exposure(row.instrument, row.executed_quantity, row.average_price).quote
        if row.executed_quantity
        else ZERO
    )


def liquidation_window(rows, cutoff, start, stop, *, continuity_verified=False):
    """Deduplicate cumulative execution updates within an explicitly bounded sample."""
    if not utc(start) < utc(stop) <= utc(cutoff):
        raise ValueError("Invalid forced-order window")
    rows = tuple(rows)
    if len(rows) > 10_000:
        raise ValueError("Forced-order observation budget exceeded")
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
                or _executed_quote(row) < _executed_quote(previous)
                or (
                    row.executed_quantity == previous.executed_quantity
                    and _executed_quote(row) != _executed_quote(previous)
                )
                or (
                    row.executed_quantity > previous.executed_quantity
                    and _executed_quote(row) <= _executed_quote(previous)
                )
                or (
                    previous.cancelled
                    and (not row.cancelled or previous.executed_quantity != row.executed_quantity)
                )
                or (
                    previous.created is not None
                    and row.created is not None
                    and previous.created != row.created
                )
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
    openings = {r.event_id for r in active if r.clock.observed >= start and not r.executed_quantity}
    creations = {}
    for row in active:
        if row.created is not None:
            existing = creations.setdefault(row.event_id, row.created)
            if existing != row.created:
                raise ValueError("Conflicting order creation times")
    censored = []
    for event, row in versions.items():
        previous = scopes.get(event)
        if row.clock.observed < start or row.executed_quantity <= (
            previous.executed_quantity if previous else ZERO
        ):
            continue
        if previous is None:
            creation = creations.get(event)
            if event not in openings and (creation is None or not start <= creation < stop):
                censored.append(event)
                continue
        prior = _executed_quote(previous) if previous else ZERO
        current = _executed_quote(row)
        if current <= prior:
            raise ValueError("Cumulative executed quote notional failed validation")
        t = totals["long" if row.order_side == "sell" else "short"]
        t["orders"] += 1
        t["native quantity"] += row.executed_quantity - (
            previous.executed_quantity if previous else ZERO
        )
        t["quote notional"] += current - prior
    return LiquidationWindow(
        totals,
        any(row.sampled for row in active),
        tuple(sorted(censored)),
        continuity_verified,
        tuple(dict.fromkeys(row.clock.revision for row in active)),
    )


def liquidation_activity(rows, cutoff, start, stop):
    result = liquidation_window(rows, cutoff, start, stop)
    return result.totals, result.sampled


def liquidation_features(rows, cutoff, start, stop, *, continuity_verified=False):
    """Only an evidence-grade lifecycle may supply an observed-event feature."""
    rows = tuple(rows)
    window = liquidation_window(rows, cutoff, start, stop, continuity_verified=continuity_verified)
    if not window.continuity_verified or window.left_censored or window.sampled:
        return ()
    witnesses = tuple(
        Observation(
            "forced-order cumulative notional",
            row.instrument,
            row.clock,
            _executed_quote(row),
            row.instrument.quote,
            stop - start,
            "forced order lifecycle",
        )
        for row in rows
        if row.clock.revision in window.revisions
    )
    if not witnesses or max(row.clock.available for row in witnesses) < stop:
        return ()
    inst = witnesses[0].instrument
    return tuple(
        derive(
            f"{side} liquidation execution notional",
            values["quote notional"],
            inst,
            inst.quote,
            stop - start,
            stop,
            witnesses,
            cutoff,
            population="verified within-window executions",
        )
        for side, values in window.totals.items()
    )
