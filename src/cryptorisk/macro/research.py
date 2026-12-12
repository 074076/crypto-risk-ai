"""Retrospective macro and crypto research on complete, nonoverlapping price windows."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext

from cryptorisk.macro.analytics import fed_midpoint, liquidity_proxy, proportional, treasury_spread
from cryptorisk.macro.contracts import Basis, Book, Observation
from cryptorisk.macro.markets import Association, _market, association
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, midnight, utc

STUDIES = {
    "Fed midpoint transitions": ("DFEDTARL", "DFEDTARU"),
    "Liquidity proxy changes": ("WALCL", "WDTGAL", "RRPONTSYD"),
    "Headline inflation acceleration": ("CPIAUCSL",),
    "Real yield changes": ("DFII10",),
    "Yield curve spread": ("DGS10", "DGS2"),
    "Unemployment changes": ("UNRATE",),
    "Real GDP growth": ("GDPC1",),
}


@dataclass(frozen=True)
class MacroReturn:
    start: datetime
    end: datetime
    macro: Decimal
    result: Decimal
    economic_revisions: tuple[str, ...]
    price_revisions: tuple[str, ...]


@dataclass(frozen=True)
class MacroStudy:
    outcomes: tuple[MacroReturn, ...]
    exclusions: dict[str, int]
    statistics: Association | None
    benchmark: Decimal | None
    signed_groups: tuple[tuple[str, int, Decimal | None], ...]


def _signals(study, panel):
    keys = STUDIES[study]
    calendars = tuple(panel.get(key, {}) for key in keys)
    if any(not dates for dates in calendars):
        return [], 0, 0
    first = max(min(dates) for dates in calendars)
    last = min(max(dates) for dates in calendars)
    days = (first + n * DAY for n in range((last - first).days + 1))
    included = []
    missing = 0
    flat_fed = 0
    for day in days:
        # Fixed Wednesdays keep daily yield windows comparable to the liquidity study.
        if (
            study in {"Real yield changes", "Yield curve spread", "Liquidity proxy changes"}
            and day.weekday() != 2
        ):
            continue
        if study in {
            "Headline inflation acceleration",
            "Unemployment changes",
            "Real GDP growth",
        } and (day.day != 1 or (study == "Real GDP growth" and (day.month - 1) % 3)):
            continue
        rows = tuple(panel[k].get(day) for k in keys)
        if any(row is None for row in rows):
            missing += 1
            continue
        start = rows[0].period[1]
        if study == "Yield curve spread":
            value = treasury_spread(*rows)[0]
        else:
            if study in {
                "Fed midpoint transitions",
                "Liquidity proxy changes",
                "Real yield changes",
            }:
                prev = day - (DAY if study == "Fed midpoint transitions" else 7 * DAY)
            else:
                offset = 3 if study == "Real GDP growth" else 1
                month = day.year * 12 + day.month - 1 - offset
                prev = date(month // 12, month % 12 + 1, 1)
            previous = tuple(panel[k].get(prev) for k in keys)
            if any(r is None for r in previous):
                missing += 1
                continue
            if study == "Fed midpoint transitions":
                value = fed_midpoint(*rows) - fed_midpoint(*previous)
                if value == ZERO:
                    flat_fed += 1
                    continue
            elif study == "Liquidity proxy changes":
                value = (liquidity_proxy(*rows) - liquidity_proxy(*previous)) / Decimal(10**9)
            elif study == "Real GDP growth":
                value = proportional(rows[0].value, previous[0].value)
            elif study == "Headline inflation acceleration":
                base = panel[keys[0]].get(day.replace(year=day.year - 1))
                prior_base = panel[keys[0]].get(prev.replace(year=prev.year - 1))
                if base is None or prior_base is None:
                    missing += 1
                    continue
                value = 100 * (
                    proportional(rows[0].value, base.value)
                    - proportional(previous[0].value, prior_base.value)
                )
                previous += (prior_base, base)
            else:
                value = rows[0].value - previous[0].value
            rows = (*previous, *rows)
        included.append((midnight(start), value, rows))
    return included, missing, flat_fed


def retrospective_macro_study(
    book: Book, marks, study: str, cutoff: datetime, *, permitted: bool, basis: Basis
) -> MacroStudy:
    """Compare archived measurements and subsequent seven-day USD prices descriptively."""
    if not permitted or basis != Basis.LATEST or study not in STUDIES:
        raise ValueError("This study requires permitted latest-revised descriptive inputs")
    cutoff = utc(cutoff)
    panel: dict[str, dict[date, Observation]] = {
        key: {row.day: row for row in book.view(key, cutoff, basis, permitted=True).observations}
        for key in STUDIES[study]
    }
    prices = _market(marks, cutoff)
    if any(
        m.instrument.currency != "USD"
        or m.instrument.market != "continuous UTC"
        or m.instrument.kind != "crypto reference"
        or m.instrument.return_basis != "price"
        or m.close != midnight(m.close.date())
        for m in prices.values()
    ):
        raise ValueError("The study requires compatible daily UTC crypto reference marks")
    inputs, missing, flat = _signals(study, panel)
    exclusions = {
        "Missing measure or lag": missing,
        "Unchanged Fed range": flat,
        "Outside crypto coverage": 0,
        "Incomplete daily path": 0,
        "Overlapping return window": 0,
        "Older than latest 365 eligible": 0,
    }
    outcomes: list[MacroReturn] = []
    earliest, latest = min(prices, default=cutoff), max(prices, default=cutoff)
    price_origin = next(iter(prices.values())).synthetic if prices else False
    with localcontext() as ctx:
        ctx.prec = 48
        for start, value, rows in inputs:
            end = start + 7 * DAY
            if not prices or start < earliest or end > latest:
                exclusions["Outside crypto coverage"] += 1
                continue
            if any((row.receipt.origin == "fixture") != price_origin for row in rows):
                raise ValueError("Synthetic and observed studies must be separate")
            path = tuple(prices.get(start + i * DAY) for i in range(8))
            if any(x is None for x in path):
                exclusions["Incomplete daily path"] += 1
                continue
            if outcomes and outcomes[-1].end > start:
                exclusions["Overlapping return window"] += 1
                continue
            outcomes.append(
                MacroReturn(
                    start,
                    end,
                    value,
                    path[-1].value / path[0].value - ONE,
                    tuple(r.identity for r in rows),
                    tuple(p.witness for p in path),
                )
            )
        exclusions["Older than latest 365 eligible"] = max(0, len(outcomes) - 365)
        sample = tuple(outcomes[-365:])
        averages = []
        for name, group in (
            ("Negative", [r.result for r in sample if r.macro < ZERO]),
            ("Zero", [r.result for r in sample if r.macro == ZERO]),
            ("Positive", [r.result for r in sample if r.macro > ZERO]),
        ):
            averages.append(
                (name, len(group), sum(group, ZERO) / len(group) if len(group) >= 10 else None)
            )
        benchmark = (
            sum((r.result for r in sample), ZERO) / len(sample) if len(sample) >= 30 else None
        )
        try:
            statistic = association((r.macro, r.result) for r in sample)
        except ValueError:
            statistic = None
    return MacroStudy(sample, exclusions, statistic, benchmark, tuple(averages))
