"""Independent derivatives calculations. Rates are dimensionless fractions."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from statistics import median

from cryptorisk.participation.contracts import (
    DAY,
    ONE,
    ZERO,
    Instrument,
    Kind,
    Observation,
    number,
    positive,
    series_key,
)


@dataclass(frozen=True)
class Exposure:
    contracts: Decimal | None
    base: Decimal
    quote: Decimal


def exposure(contract: Instrument, quantity, price) -> Exposure:
    if contract.kind == Kind.OPTION:
        raise ValueError("Options require an exposure model")
    q = number(quantity, minimum=ZERO)
    price = positive(price)
    if contract.quantity_unit == "base":
        return Exposure(None, q, q * price)
    if contract.multiplier is None:
        raise ValueError("A verified contract multiplier is required")
    face = q * contract.multiplier
    return Exposure(
        q, face / price if contract.inverse else face, face if contract.inverse else face * price
    )


def normalize_funding(rate, interval: timedelta) -> tuple[Decimal, Decimal]:
    rate = number(rate)
    seconds = Decimal(interval // timedelta(seconds=1))
    if seconds <= ZERO or interval != timedelta(seconds=int(seconds)):
        raise ValueError("Funding interval must be positive in whole seconds")
    daily = rate * Decimal(86400) / seconds
    return daily, daily * 365


def funding_payment(contract: Instrument, quantity, mark, rate, *, long: bool) -> Decimal:
    """Signed payment from the position perspective under positive longs-pay convention."""
    if contract.kind not in {Kind.LINEAR, Kind.INVERSE}:
        raise ValueError("Perpetual contract required")
    if not contract.inverse and contract.quote != contract.settlement:
        raise ValueError("Settlement conversion required")
    position = exposure(contract, quantity, mark)
    return (
        number(rate) * (position.base if contract.inverse else position.quote) * (-1 if long else 1)
    )


def funding_total(contract: Instrument, settlements, *, long: bool) -> Decimal:
    return sum((funding_payment(contract, q, p, r, long=long) for q, p, r in settlements), ZERO)


@dataclass(frozen=True)
class OIChange:
    initial: Exposure
    final: Exposure
    quantity_change: Decimal
    valuation_change: Decimal
    quantity_contribution: Decimal
    quote_change: Decimal
    quote_pct: Decimal | None


def open_interest_change(
    contract: Instrument, initial_quantity, initial_price, final_quantity, final_price
):
    a = exposure(contract, initial_quantity, initial_price)
    b = exposure(contract, final_quantity, final_price)
    quantity = b.contracts - a.contracts if contract.inverse else b.base - a.base
    valuation = (
        ZERO if contract.inverse else a.base * (positive(final_price) - positive(initial_price))
    )
    change = b.quote - a.quote
    return OIChange(
        a, b, quantity, valuation, change - valuation, change, change / a.quote if a.quote else None
    )


def premium(
    future: Observation,
    reference: Observation,
    cutoff,
    *,
    skew=timedelta(minutes=5),
    max_age=timedelta(minutes=15),
):
    a, b = future.instrument, reference.instrument
    if (
        future.metric not in {"mark", "last"}
        or reference.metric not in {"spot", "index"}
        or a.kind not in {Kind.LINEAR, Kind.INVERSE, Kind.DATED}
        or b.kind != Kind.SPOT
        or a.asset != b.asset
        or a.quote != b.quote
        or future.unit != reference.unit
        or future.unit != a.quote
        or (future.clock.receipt.origin == "synthetic")
        != (reference.clock.receipt.origin == "synthetic")
        or a.venue != b.venue
        or skew < timedelta()
        or max_age < timedelta()
        or not future.clock.visible(cutoff)
        or not reference.clock.visible(cutoff)
        or abs(future.clock.observed - reference.clock.observed) > skew
        or max(cutoff - future.clock.observed, cutoff - reference.clock.observed) > max_age
    ):
        raise ValueError("Basis inputs are stale, ineligible or incomparable")
    result = positive(future.value) / positive(reference.value) - ONE
    if a.expiry is None:
        return result, None
    seconds = (a.expiry - future.clock.observed) // timedelta(seconds=1)
    if seconds < 86400 or a.expiry <= cutoff:
        raise ValueError("At least one full day to expiry required for annualization")
    return result, result * Decimal(365 * 86400) / seconds


def maturity_curve(pairs, cutoff, *, skew=timedelta(minutes=5)):
    pairs = tuple(pairs)
    result = sorted(
        (
            (future.instrument.expiry, *premium(future, spot, cutoff, skew=skew))
            for future, spot in pairs
        ),
        key=lambda row: row[0] or cutoff,
    )
    if (
        len(result) < 2
        or max(f.clock.observed for f, _ in pairs) - min(f.clock.observed for f, _ in pairs) > skew
        or len(
            {
                (f.metric, f.instrument.margin, f.instrument.settlement, f.instrument.inverse)
                for f, _ in pairs
            }
        )
        != 1
        or any(expiry is None for expiry, _, _ in result)
        or len({expiry for expiry, _, _ in result}) != len(result)
        or len({(f.instrument.venue, f.instrument.asset, f.instrument.quote, s) for f, s in pairs})
        != 1
    ):
        raise ValueError("Comparable distinct dated maturities required")
    values = [value for _, value, _ in result]
    if all(a < b for a, b in zip(values, values[1:], strict=False)):
        shape = "Contango candidate"
    elif all(a > b for a, b in zip(values, values[1:], strict=False)):
        shape = "Backwardation candidate"
    else:
        shape = "Mixed curve"
    return tuple(result), shape


def positioning_ratio(long, short, *, population: str, basis: str):
    if not population or basis not in {"accounts", "positions"}:
        raise ValueError("Document the positioning denominator and population")
    long, short = number(long, minimum=ZERO), number(short, minimum=ZERO)
    return long / short if short else None


@dataclass(frozen=True)
class Taker:
    buy: Decimal
    sell: Decimal
    total: Decimal
    signed: Decimal
    buy_fraction: Decimal | None
    sell_fraction: Decimal | None
    imbalance: Decimal | None


def taker_volume(buy, sell):
    buy, sell = number(buy, minimum=ZERO), number(sell, minimum=ZERO)
    total = buy + sell
    return Taker(
        buy,
        sell,
        total,
        buy - sell,
        buy / total if total else None,
        sell / total if total else None,
        (buy - sell) / total if total else None,
    )


def turnover_ratio(spot: Observation, derivative: Observation, cutoff):
    if (
        spot.metric != "turnover"
        or derivative.metric != "turnover"
        or spot.instrument.kind != Kind.SPOT
        or derivative.instrument.kind in {Kind.SPOT, Kind.OPTION}
        or (spot.instrument.asset, spot.instrument.quote, spot.instrument.venue)
        != (derivative.instrument.asset, derivative.instrument.quote, derivative.instrument.venue)
        or spot.unit != derivative.unit
        or spot.unit != spot.instrument.quote
        or spot.interval is None
        or spot.interval != derivative.interval
        or spot.clock.observed != derivative.clock.observed
        or (spot.clock.receipt.origin == "synthetic")
        != (derivative.clock.receipt.origin == "synthetic")
        or not spot.clock.visible(cutoff)
        or not derivative.clock.visible(cutoff)
    ):
        raise ValueError("Comparable aligned spot and futures turnover required")
    a, b = number(spot.value, minimum=ZERO), number(derivative.value, minimum=ZERO)
    return b / a if a else None


def concentration(rows, cutoff, *, expected_venues, max_age=DAY):
    expected_venues = frozenset(expected_venues)
    rows = tuple(rows)
    if not rows:
        return None
    venues = {row.instrument.venue: row for row in rows}
    if len(venues) != len(rows) or not venues.keys() <= expected_venues:
        raise ValueError("Venue scopes must be distinct and explicitly covered")
    if len(venues) < 2:
        return None
    if (
        any(
            row.unit != row.instrument.quote
            or row.metric not in {"turnover", "reported open interest notional"}
            for row in rows
        )
        or len(
            {
                (
                    row.metric,
                    row.instrument.asset,
                    row.instrument.quote,
                    row.instrument.kind,
                    row.unit,
                    row.interval,
                    row.clock.observed,
                    row.clock.receipt.origin,
                )
                for row in rows
            }
        )
        != 1
        or any(
            not row.clock.visible(cutoff) or cutoff - row.clock.observed > max_age for row in rows
        )
    ):
        raise ValueError("Venue comparisons require aligned, economically comparable observations")
    amounts = {venue: number(row.value, minimum=ZERO) for venue, row in venues.items()}
    total = sum(amounts.values(), ZERO)
    if not total:
        return None
    shares = {key: value / total for key, value in amounts.items()}
    hhi = sum((value**2 for value in shares.values()), ZERO)
    return shares, hhi, ONE / hhi, expected_venues - venues.keys()


def calibration_rows(
    target: Observation, prior, cutoff, *, lookback=DAY * 90, retrospective=False, decision_at=None
):
    if decision_at is not None:
        if not target.clock.research_visible(decision_at, cutoff):
            return ()
        cutoff = decision_at
    if target.clock.available > cutoff or not target.clock.visible(
        cutoff, retrospective=retrospective
    ):
        return ()
    versions = {}
    for item in prior:
        if (
            series_key(item) != series_key(target)
            or item.clock.available > cutoff
            or not target.clock.observed - lookback <= item.clock.observed < target.clock.observed
            or not item.clock.visible(cutoff, retrospective=retrospective)
        ):
            continue
        existing = versions.get(item.clock.observed)
        if (
            existing is not None
            and existing.clock.available == item.clock.available
            and existing != item
        ):
            raise ValueError("Conflicting percentile observations")
        if existing is None or item.clock.available > existing.clock.available:
            versions[item.clock.observed] = item
    return tuple(versions[key] for key in sorted(versions))


def percentile(
    target: Observation,
    prior,
    cutoff,
    *,
    lookback=DAY * 90,
    minimum=20,
    retrospective=False,
    decision_at=None,
):
    values = [
        item.value
        for item in calibration_rows(
            target,
            prior,
            cutoff,
            lookback=lookback,
            retrospective=retrospective,
            decision_at=decision_at,
        )
    ]
    if len(values) < minimum:
        return None
    return (
        sum(x < target.value for x in values)
        + Decimal("0.5") * sum(x == target.value for x in values)
    ) / len(values)


def segments(rows, *, variable_interval=False):
    """Partition one homogeneous, fixed-interval series at each missing interval."""
    rows = tuple(sorted(rows, key=lambda row: row.clock.observed))
    if not rows:
        return ()
    first = rows[0]
    if first.interval is None or any(
        (
            row.metric,
            row.instrument,
            row.unit,
            row.clock.receipt.origin,
            row.clock.receipt.source,
            row.population,
        )
        != (
            first.metric,
            first.instrument,
            first.unit,
            first.clock.receipt.origin,
            first.clock.receipt.source,
            first.population,
        )
        or row.interval is None
        or (not variable_interval and row.interval != first.interval)
        for row in rows
    ):
        raise ValueError("Incompatible series or missing interval")
    if len({row.clock.observed for row in rows}) != len(rows):
        raise ValueError("Duplicate intervals")
    runs = [[first]]
    for row in rows[1:]:
        previous = runs[-1][-1]
        if (
            row.interval != previous.interval
            or row.clock.observed - previous.clock.observed != row.interval
        ):
            runs.append([])
        runs[-1].append(row)
    return tuple(tuple(run) for run in runs)


def cumulative(rows, cutoff):
    eligible = tuple(row for row in rows if row.clock.visible(cutoff))
    result = []
    for run in segments(
        eligible, variable_interval=bool(eligible and eligible[0].metric == "settled funding")
    ):
        total = ZERO
        for row in run:
            if row.metric not in {"settled funding", "signed taker volume"}:
                raise ValueError("Use settled funding or observed signed volume")
            total += row.value
            result.append((row, total))
    return tuple(result)


def funding_summary(rows, cutoff, *, retrospective=False):
    eligible = [
        row
        for row in rows
        if row.metric == "settled funding"
        and row.clock.available <= cutoff
        and row.clock.visible(cutoff, retrospective=retrospective)
    ]
    runs = segments(eligible, variable_interval=True)
    if not runs:
        return None
    last = runs[-1]
    values = [row.value for row in last]
    directions = sum((a > 0 > b or a < 0 < b) for a, b in zip(values, values[1:], strict=False))
    return (
        last[-1],
        sum(values, ZERO) / len(values),
        median(values),
        len(last),
        len(runs),
        directions,
    )
