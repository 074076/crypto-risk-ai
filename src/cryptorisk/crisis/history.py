"""Complete crisis price paths and strictly mapped frozen-value replay."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from math import sqrt
from statistics import stdev

from cryptorisk.crisis.catalogue import MILESTONES, Case, Milestone
from cryptorisk.crisis.stress import Shock, stress
from cryptorisk.macro.markets import Mark, _market
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, midnight, utc
from cryptorisk.quant.analytics import drawdown
from cryptorisk.quant.portfolio import FIAT, Valuation

ASSET_START = {"BTC": date(2009, 1, 3), "ETH": date(2015, 7, 30), "SOL": date(2020, 4, 11)}
CANONICAL = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL"}


def gain_required(loss: Decimal) -> Decimal | None:
    if not loss.is_finite() or not ZERO <= loss <= ONE:
        raise ValueError("Drawdown magnitude must be between zero and one")
    return None if loss == ONE else loss / (ONE - loss)


@dataclass(frozen=True)
class Recovery:
    peak: datetime
    trough: datetime
    recovery: datetime | None
    to_trough_days: int
    from_trough_days: int
    underwater_days: int
    gain_required: Decimal | None
    gain_since_trough: Decimal | None
    censored: bool


def recover(path: tuple[tuple[datetime, Decimal], ...], *, terminal: Milestone | None = None):
    days = tuple(utc(d) for d, _ in path)
    values = tuple(p for _, p in path)
    if (
        not path
        or len(path) > 15000
        or any(b - a != DAY for a, b in zip(days, days[1:], strict=False))
        or any(not isinstance(p, Decimal) or not p.is_finite() or p < ZERO for p in values)
        or ZERO in values[:-1]
        or values[-1] == ZERO
        and (
            terminal is None
            or terminal.kind != "terminal"
            or terminal.day != days[-1].date()
            or terminal.witness.origin != "fixture"
            and terminal not in {r.milestone for r in MILESTONES}
        )
    ):
        raise ValueError(
            "A continuous positive daily path is required; zero needs verified terminal evidence"
        )
    result = drawdown(values)
    last = result.recovery if result.recovery is not None else len(days) - 1
    return result.maximum, Recovery(
        days[result.peak],
        days[result.trough],
        days[result.recovery] if result.recovery is not None else None,
        (days[result.trough] - days[result.peak]).days,
        (days[last] - days[result.trough]).days,
        (days[last] - days[result.peak]).days if result.maximum else 0,
        gain_required(result.maximum),
        values[last] / values[result.trough] - ONE if values[result.trough] else None,
        bool(result.maximum and result.recovery is None and values[-1] > ZERO),
    )


@dataclass(frozen=True)
class Outcome:
    case: str
    asset: str
    start: datetime
    end: datetime
    source: str | None
    path: tuple[Mark, ...]
    window_missing: int
    reason: str | None
    event_return: Decimal | None = None
    maximum_drawdown: Decimal | None = None
    recovery: Recovery | None = None
    pre_event_mark: Mark | None = None
    benchmark: Decimal | None = None
    baseline_missing: int = 0
    prior_volatility: float | None = None
    subsequent_volatility: float | None = None
    recovery_end: datetime | None = None
    pre_price_recovery: datetime | None = None
    benchmark_start: datetime | None = None
    benchmark_end: datetime | None = None


def _volatility(marks):
    if len(marks) < 11 or any(m is None for m in marks):
        return None
    return stdev(
        float(b.value / a.value - ONE) for a, b in zip(marks, marks[1:], strict=False)
    ) * sqrt(365)


def study(
    case: Case,
    asset: str,
    marks: tuple[Mark, ...],
    cutoff: datetime,
    *,
    permitted: bool,
    recorded: bool = False,
) -> Outcome:
    # UTC date labels here identify close timestamps. No announcement time is inferred from them.
    start, end = midnight(case.start), midnight(case.end)
    n = (end - start).days + 1
    if not 2 <= n <= 3000 or asset not in ASSET_START:
        raise ValueError("Unsupported benchmark window or asset")
    if not permitted:
        return Outcome(case.key, asset, start, end, None, (), n, "Local source permission required")
    if case.start < ASSET_START[asset]:
        return Outcome(
            case.key, asset, start, end, None, (), n, "Asset not eligible at crisis-window start"
        )
    cutoff = utc(cutoff)
    if any(mark.synthetic for mark in marks):
        raise ValueError("Synthetic marks cannot enter observed crisis studies")
    # Recorded replay needs marks already in hand at each reference session. A later acquisition
    # cannot be relabeled as executable. Keep the current retrospective archive separate.
    points = _market(marks, cutoff)
    if recorded:
        points = {stamp: p for stamp, p in points.items() if p.available <= stamp}
    if any(
        p.instrument.asset != asset
        or p.instrument.currency != "USD"
        or p.instrument.market != "continuous UTC"
        or p.instrument.kind != "crypto reference"
        or p.instrument.return_basis != "price"
        or p.close != midnight(p.close.date())
        for p in points.values()
    ):
        raise ValueError("Incompatible crypto close provenance")
    from cryptorisk.onchain.contracts import PERMISSION
    from cryptorisk.onchain.sources import SPECS

    spec = SPECS[asset.lower()]
    if any(
        not p.synthetic
        and (p.instrument.identity, p.instrument.source, p.instrument.permission)
        != (spec.dataset, spec.url, PERMISSION)
        for p in points.values()
    ):
        raise ValueError("Only the previously approved crypto archive is eligible")
    dates = tuple(start + i * DAY for i in range(n))
    scope = next(iter(points.values()), None)
    source = scope.instrument.source if scope else None
    rows = tuple(points.get(d) for d in dates)
    count_missing = sum(r is None for r in rows)
    if count_missing:
        return Outcome(
            case.key,
            asset,
            start,
            end,
            source,
            (),
            count_missing,
            "Missing exact UTC close path in this information view",
        )
    # Compare equal numbers of daily return intervals. The benchmark ends at
    # the pre-event close, so its last interval neither crosses nor shares the event start.
    benchmark_end = start - DAY
    benchmark_start = benchmark_end - (end - start)
    baseline = tuple(points.get(benchmark_start + i * DAY) for i in range(n))
    extended = list(rows)
    for i in range(1, 366):
        after = points.get(end + i * DAY)
        if after is None:
            break
        extended.append(after)
    with localcontext() as context:
        context.prec = 48
        depth, event_recovery = recover(tuple((m.close, m.value) for m in rows))
        # Track the crisis peak without resetting it to a new post-window maximum.
        final_recovery = event_recovery
        if depth and event_recovery.recovery is None:
            peak_value = points[event_recovery.peak].value
            trough_value = points[event_recovery.trough].value
            after = next((m for m in extended[len(rows) :] if m.value >= peak_value), None)
            last = after or extended[-1]
            final_recovery = Recovery(
                event_recovery.peak,
                event_recovery.trough,
                after.close if after else None,
                event_recovery.to_trough_days,
                (last.close - event_recovery.trough).days,
                (last.close - event_recovery.peak).days,
                gain_required(depth),
                last.value / trough_value - ONE,
                after is None,
            )
        pre = baseline[-1]
        pre_recovered = None
        if pre and depth:
            pre_recovered = next(
                (
                    m.close
                    for m in extended
                    if m.close > event_recovery.trough and m.value >= pre.value
                ),
                None,
            )
        baseline_missing = sum(m is None for m in baseline)
        return Outcome(
            case.key,
            asset,
            start,
            end,
            source,
            rows,
            0,
            None,
            rows[-1].value / rows[0].value - ONE,
            depth,
            final_recovery,
            pre,
            baseline[-1].value / baseline[0].value - ONE if not baseline_missing else None,
            baseline_missing,
            _volatility(tuple(points.get(start - i * DAY) for i in range(14, -1, -1))),
            _volatility(tuple(points.get(end + i * DAY) for i in range(15))),
            extended[-1].close,
            pre_recovered,
            benchmark_start,
            benchmark_end,
        )


def replay(valuation: Valuation, case: Case, histories, cutoff: datetime, *, permitted: bool):
    if not permitted or valuation.currency != "USD":
        raise ValueError(
            "Replay requires licensed historical price scope and a USD frozen valuation"
        )
    if any(m.synthetic for marks in histories.values() for m in marks):
        raise ValueError("Synthetic prices cannot support historical replay")
    assets = {p.holding.asset for p in valuation.positions if p.holding.asset not in FIAT}
    shocks = []
    for key in assets:
        asset = CANONICAL.get(key)
        if asset is None or asset not in histories:
            continue
        result = study(case, asset, histories[asset], cutoff, permitted=True)
        if result.event_return is not None:
            shocks.append(Shock(key, (result.event_return,)))
    return stress(valuation, tuple(shocks), historical=True)
