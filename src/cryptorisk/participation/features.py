"""Build typed feature facts from matched, eligible financial observations."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from cryptorisk.participation.contracts import (
    DAY,
    DERIVATIVES,
    ONE,
    RATIOS,
    ZERO,
    Kind,
    Observation,
    derive,
    series_key,
    utc,
    validate_metric,
)
from cryptorisk.participation.derivatives import (
    calibration_rows,
    normalize_funding,
    open_interest_change,
    premium,
    segments,
    taker_volume,
    turnover_ratio,
)
from cryptorisk.participation.institutional import FundReport, fund_observation


@dataclass(frozen=True)
class FeatureSet:
    end: datetime
    interval: timedelta
    cutoff: datetime
    facts: tuple[Observation, ...]
    conflicts: tuple[str, ...] = ()


def _single(rows):
    return rows[0] if len(rows) == 1 else None


def _compatible(left, right):
    a, b = left.instrument, right.instrument
    return (a.asset, a.venue, a.quote) == (b.asset, b.venue, b.quote)


def _select(rows, metric, timestamp, *, kind=None, unit=None, interval=None):
    return _single(
        [
            r
            for r in rows
            if r.metric == metric
            and r.clock.observed == timestamp
            and (kind is None or r.instrument.kind in kind)
            and (unit is None or r.unit == unit)
            and (interval is None or r.interval == interval)
        ]
    )


def construct(
    observations,
    *,
    asset: str,
    end: datetime,
    interval: timedelta,
    cutoff: datetime,
    decision_at: datetime | None = None,
    funds: tuple[FundReport, ...] = (),
    executions=(),
) -> FeatureSet:
    """A revised snapshot or explicitly frozen decision. All windows end at one anchor."""
    end, cutoff = utc(end), utc(cutoff)
    asof = utc(decision_at) if decision_at is not None else cutoff
    if interval <= timedelta() or not end <= asof <= cutoff:
        raise ValueError("Invalid feature window or decision cutoff")
    rows = tuple(
        row
        for row in observations
        if row.instrument.asset == asset and row.clock.observed <= end and row.clock.visible(asof)
    )
    for row in rows:
        validate_metric(row)
    if len({r.clock.receipt.origin == "synthetic" for r in rows}) > 1:
        raise ValueError("Mixed synthetic and observed research inputs")
    facts = {}

    def publish(name, value, row, *witnesses, unit="fraction", population=None):
        facts[name] = derive(
            name,
            value,
            row.instrument,
            unit,
            interval,
            end,
            (row, *witnesses),
            asof,
            population=population,
        )

    def change(raw_metric, name, kinds, *, exact_interval, quote_units=False):
        selection = tuple(
            row
            for row in rows
            if row.metric == raw_metric
            and row.instrument.kind in kinds
            and (not quote_units or row.unit == row.instrument.quote)
            and (not exact_interval or row.interval == interval)
        )
        first = _select(selection, raw_metric, end - interval)
        last = _select(selection, raw_metric, end)
        if first is None or last is None or series_key(first) != series_key(last):
            return None
        if first.value > ZERO:
            publish(name, last.value / first.value - ONE, last, first)
        return first, last

    spot, future = {Kind.SPOT}, DERIVATIVES
    change("spot", "spot price return", spot, exact_interval=True)
    change("last", "derivatives price return", future, exact_interval=True)
    change("turnover", "spot volume change", spot, exact_interval=True, quote_units=True)
    change("turnover", "derivatives volume change", future, exact_interval=True, quote_units=True)
    # A turnover ratio can exist without a preceding candle.
    trade_totals = {}
    for role, kinds in (("spot", spot), ("derivatives", future)):
        eligible = tuple(
            r
            for r in rows
            if r.instrument.kind in kinds
            and r.unit == r.instrument.quote
            and r.interval == interval
        )
        total = _select(eligible, "turnover", end)
        buy = _select(eligible, "taker buy", end)
        sell = _select(eligible, "taker sell", end)
        if total:
            trade_totals[role] = total
        if (
            buy
            and sell
            and total
            and (buy.instrument, buy.clock.receipt)
            == (sell.instrument, sell.clock.receipt)
            == (total.instrument, total.clock.receipt)
        ):
            result = taker_volume(buy.value, sell.value)
            if result.total == total.value and result.imbalance is not None:
                publish(f"{role} taker imbalance", result.imbalance, total, buy, sell)
    a, b = trade_totals.get("spot"), trade_totals.get("derivatives")
    if a and b and _compatible(a, b):
        ratio = turnover_ratio(a, b, asof)
        if ratio is not None:
            publish("derivatives/spot turnover", ratio, b, a)

    settlement = _select(rows, "settled funding", end)
    if settlement:
        facts["settled funding"] = settlement
        if settlement.interval == interval:
            publish(
                "daily funding",
                normalize_funding(settlement.value, settlement.interval)[0],
                settlement,
            )
        prior = calibration_rows(settlement, rows, asof)
        if len(prior) >= 20:
            rank = (
                sum(r.value < settlement.value for r in prior)
                + Decimal("0.5") * sum(r.value == settlement.value for r in prior)
            ) / len(prior)
            publish("funding percentile", rank, settlement, *prior)
        if settlement.value:
            compatible = [
                r
                for r in rows
                if series_key(r) == series_key(settlement)
                and r.clock.receipt.source == settlement.clock.receipt.source
                and r.clock.receipt.origin == settlement.clock.receipt.origin
            ]
            run = segments(compatible)[-1]
            reverse = []
            for row in reversed(run):
                if row.value * settlement.value <= ZERO:
                    break
                reverse.append(row)
            if reverse:
                publish(
                    "funding streak",
                    Decimal(len(reverse)).copy_sign(settlement.value),
                    reverse[0],
                    *reverse[1:],
                    unit="events",
                )
    if interval == DAY:
        funding = tuple(
            sorted(
                (
                    r
                    for r in rows
                    if r.metric == "settled funding" and end - DAY < r.clock.observed <= end
                ),
                key=lambda r: r.clock.observed,
            )
        )
        if funding and len({r.instrument for r in funding}) == 1:
            expected = end - DAY
            for row in funding:
                if row.clock.observed - row.interval != expected:
                    break
                expected = row.clock.observed
            else:
                if expected == end:
                    publish(
                        "daily funding",
                        sum((r.value for r in funding), ZERO),
                        funding[-1],
                        *funding[:-1],
                    )

    quantities = change(
        "reported open interest quantity", "OI quantity change", future, exact_interval=False
    )
    change("reported open interest notional", "OI notional change", future, exact_interval=False)
    if quantities:
        before, after = quantities
        publish(
            "OI absolute quantity change",
            after.value - before.value,
            after,
            before,
            unit=after.unit,
        )
        qprior = calibration_rows(after, rows, asof)
        if len(qprior) >= 20:
            rank = (
                sum(r.value < after.value for r in qprior)
                + Decimal("0.5") * sum(r.value == after.value for r in qprior)
            ) / len(qprior)
            publish("OI percentile", rank, after, *qprior)
        original = _select(rows, "mark", end - interval, kind=future)
        final = _select(rows, "mark", end, kind=future)
        if original and final and original.instrument == final.instrument == after.instrument:
            instrument = after.instrument
            # Binance USD-M reports native base quantity. Inverse rows must be in contract units.
            if instrument.inverse or instrument.quantity_unit == "base":
                result = open_interest_change(
                    instrument, before.value, original.value, after.value, final.value
                )
                for name, value in (
                    ("OI valuation contribution", result.valuation_change),
                    ("OI quantity contribution", result.quantity_contribution),
                ):
                    publish(name, value, after, before, original, final, unit=instrument.quote)
    spot_reference = _select(rows, "spot", end, kind=spot, interval=interval)
    mark = _select(rows, "mark", end, kind=future, interval=interval)
    last = _select(rows, "last", end, kind=future, interval=interval)
    reference = mark or last
    if spot_reference and reference and _compatible(spot_reference, reference):
        basis, _ = premium(reference, spot_reference, asof, skew=timedelta(), max_age=asof - end)
        publish("premium", basis, reference, spot_reference)
    for name, group in RATIOS.items():
        source = _select(rows, name, end)
        if source:
            publish(name, source.value, source, unit="ratio", population=group)

    for row in executions:
        if (
            row.metric
            in {"long liquidation execution notional", "short liquidation execution notional"}
            and row.population == "verified within-window executions"
            and row.instrument.asset == asset
            and row.window == (end - interval, end)
            and row.clock.visible(asof)
        ):
            validate_metric(row)
            facts[row.metric] = row

    # A verified issuer report can join only after explicit exact-date release and product admission.
    product_flow = _single(
        [
            r
            for r in funds
            if r.product.asset == asset
            and r.product.verified
            and r.kind == "reported"
            and r.clock.observed == end
            and r.clock.published
            and r.clock.visible(asof)
            and interval == DAY
        ]
    )
    if product_flow:
        facts["product flow"] = fund_observation(product_flow)
    if len({r.clock.receipt.origin == "synthetic" for r in facts.values()}) > 1:
        raise ValueError("Mixed synthetic and observed research inputs")
    return FeatureSet(end, interval, asof, tuple(facts.values()))
