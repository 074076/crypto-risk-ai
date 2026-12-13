"""Local anomaly research with authenticated histories and explicit missing coverage."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import median

from cryptorisk.intelligence.indices import robust
from cryptorisk.intelligence.integrations import derivative_history
from cryptorisk.intelligence.research import CODES, chain_witness
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness, valid
from cryptorisk.onchain.contracts import DAY, ONE, STABLES, Metric, midnight, utc
from cryptorisk.predictive.events import Event
from cryptorisk.predictive.history import checked_index


@dataclass(frozen=True)
class Measurement:
    end: datetime
    value: Decimal
    witnesses: tuple[Witness, ...]


@dataclass(frozen=True)
class Diagnostic:
    end: datetime
    state: str
    score: Decimal | None
    witnesses: tuple[Witness, ...] = ()


def detect(series, start, end, cutoff, permissions, *, window=90, threshold=Decimal(4)):
    start, end = utc(start), utc(end)
    if (
        not start <= end <= cutoff.decision
        or (end - start).days > 6499
        or not 30 <= window <= 365
        or not 2 <= threshold <= 10
    ):
        raise ValueError("Invalid bounded anomaly protocol")
    keyed = {row.end: row for row in series}
    if len(keyed) != len(series) or len(keyed) > 7000:
        raise ValueError("Duplicate or excess anomaly observations")
    if any(
        utc(row.end) != midnight(row.end.date())
        or not valid(row.value)
        or any(w.measured > row.end for w in row.witnesses)
        for row in series
    ):
        raise ValueError("Malformed measurement or later observation in source witnesses")
    if len({w.permission for row in series for w in row.witnesses}) > 1:
        raise ValueError("Compare only compatible anomaly histories")
    output = []
    for n in range((end - start).days + 1):
        stamp = start + n * DAY
        anchor = Cutoff(stamp, cutoff.recorded, cutoff.basis)
        current = keyed.get(stamp)
        if (
            not current
            or not current.witnesses
            or not all(w.visible(anchor, permissions) for w in current.witnesses)
        ):
            output.append(Diagnostic(stamp, "unavailable", None))
            continue
        path = tuple(keyed.get(stamp - i * DAY) for i in range(window, 0, -1))
        if any(
            not row
            or not row.witnesses
            or not all(w.visible(anchor, permissions) for w in row.witnesses)
            for row in path
        ):
            output.append(Diagnostic(stamp, "insufficient contiguous calibration", None))
            continue
        z = robust(tuple(row.value for row in path), current.value)
        state = (
            "flat or degenerate calibration"
            if z is None
            else "alert"
            if abs(z) >= threshold
            else "assessed"
        )
        output.append(
            Diagnostic(
                stamp,
                state,
                z,
                tuple(w for row in (*path, current) for w in row.witnesses)
                if state == "alert"
                else current.witnesses,
            )
        )
    return tuple(output)


def source_series(research, asset, prices, start, end):
    if research.cutoff.basis != Basis.LATEST:
        raise ValueError("Retrospective anomaly analysis requires an explicit latest evidence view")
    index = checked_index(prices)
    series = {
        "price return": tuple(
            Measurement(p.end, p.value / previous.value - ONE, (previous.witness, p.witness))
            for p in prices
            if (previous := index.get(p.end - DAY))
        ),
        "venue base volume": tuple(
            Measurement(p.end, p.bar.candle.volume, (p.witness,))
            for p in prices
            if p.bar is not None
        ),
    }
    points = research.points.get(CODES[asset], {})
    series["network activity change"] = tuple(
        Measurement(
            stamp, row.value / prior.value - ONE, (chain_witness(prior), chain_witness(row))
        )
        for (metric, stamp), row in points.items()
        if metric == Metric.TRANSACTIONS
        and (prior := points.get((metric, stamp - DAY)))
        and prior.value > 0
    )
    derivatives = derivative_history(
        research.derivatives, asset, start - 365 * DAY, end, research.cutoff, research.permissions
    )
    for name in ("funding", "oi"):
        series[name] = tuple(
            Measurement(row.end, row.value, row.witnesses)
            for row in derivatives
            if row.name == name
        )
    for code in STABLES:
        stable = research.closes(code.upper())
        series[f"{code.upper()} reference peg deviation"] = tuple(
            Measurement(stamp, abs(row.value - ONE), (chain_witness(row),))
            for stamp, row in sorted(stable.items())
        )
    if asset in {"BTC", "ETH"}:
        other = research.closes("ETH" if asset == "BTC" else "BTC")
        series["same-quote relative return"] = tuple(
            Measurement(
                stamp,
                row.value - (current.value / prior.value - ONE),
                (*row.witnesses, chain_witness(prior), chain_witness(current)),
            )
            for row in series["price return"]
            if (stamp := row.end) in other
            and (current := other[stamp])
            and (prior := other.get(stamp - DAY))
        )
    return series


@dataclass(frozen=True)
class EventAudit:
    independent_families: int
    assessable_families: int
    alerted_families: int
    unlabelled_alerts: int
    median_calendar_delay: Decimal | None


def assess_families(events: tuple[Event, ...], diagnostics, cutoff, *, days=3):
    """Count overlapping family windows once. Unmatched alerts lack negative labels."""
    by_day = {row.end: row for row in diagnostics}
    if not 1 <= days <= 14 or len(events) > 500 or len(by_day) != len(diagnostics):
        raise ValueError("Invalid event and diagnostic alignment")
    if len({event.identity for event in events}) != len(events):
        raise ValueError("Duplicate event identity")
    families = {}
    for event in events:
        if event.received <= cutoff.recorded and event.public <= cutoff.decision:
            families[event.family] = min(families.get(event.family, event.public), event.public)
    windows = sorted(families.values())
    covered = 0
    delays = []
    matched = set()
    previous = None
    independent = 0
    for event in windows:
        anchor = midnight(utc(event).date())
        if previous is not None and anchor + DAY <= previous:
            continue
        previous = anchor + days * DAY
        independent += 1
        window = tuple(by_day.get(anchor + i * DAY) for i in range(1, days + 1))
        if any(row is None or row.score is None for row in window):
            continue
        covered += 1
        alerts = tuple(row for row in window if row.state == "alert")
        if alerts:
            matched.update(row.end for row in alerts)
            delays.append((alerts[0].end - anchor).days)
    unlabelled = sum(row.state == "alert" and row.end not in matched for row in diagnostics)
    return EventAudit(
        independent,
        covered,
        len(delays),
        unlabelled,
        Decimal(str(median(delays))) if delays else None,
    )
