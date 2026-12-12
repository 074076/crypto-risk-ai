"""Retrospective impact and anomaly diagnostics using admitted evidence only."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import median

from cryptorisk.crisis.catalogue import MILESTONES, chronology
from cryptorisk.intelligence.indices import robust
from cryptorisk.intelligence.universe import Basis
from cryptorisk.macro.events import GPO_RIGHTS, snapshot_view
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, midnight
from cryptorisk.predictive.history import checked_index, label

EVENT_SCOPE = "Phase 08 local crisis research"
VERSION = "historical-event-research-v1"


@dataclass(frozen=True)
class Event:
    identity: str
    family: str
    category: str
    public: datetime
    received: datetime
    precision: str
    source: str
    revision: str
    fingerprint: str
    description: str


def events(cutoff, permissions, *, source=MILESTONES):
    if EVENT_SCOPE not in permissions:
        return ()
    bound = (
        min(cutoff.decision, cutoff.recorded) if cutoff.basis == Basis.RECORDED else cutoff.recorded
    )
    # A later correction or withdrawn milestone may not replace an earlier recorded view.
    receipts = tuple(
        r
        for r in source
        if r.receipt.acquired <= bound
        and r.receipt.origin != "fixture"
        and (r.milestone.public if r.milestone is not None else r.receipt.acquired)
        <= cutoff.decision
    )
    return tuple(
        Event(
            m.key,
            m.case,
            m.kind,
            m.public,
            m.witness.acquired,
            "published UTC" if m.published else "publisher date upper bound",
            m.witness.source,
            m.version,
            m.witness.digest,
            m.description,
        )
        for m in chronology(receipts, cutoff.decision, recorded=False, permitted=True)
    )


def legislative_actions(snapshots, cutoff, permissions):
    """Import verified legislative actions as grouped context, not incident labels."""
    if GPO_RIGHTS not in permissions:
        return ()
    bound = cutoff.decision if cutoff.basis == Basis.RECORDED else cutoff.recorded
    return tuple(
        Event(
            row.identity,
            f"GPO:{row.root}",
            "legislative action",
            row.public_boundary,
            row.receipt.acquired,
            "reported action date; first publication unknown"
            if row.announced_at is None
            else "publisher UTC instant",
            row.receipt.source,
            row.version,
            row.receipt.fingerprint,
            f"{row.title}: {row.summary}",
        )
        for row in snapshot_view(snapshots, bound, permitted=True)
        if row.verified
        and row.public_boundary <= cutoff.decision
        and (cutoff.basis != Basis.PUBLIC or row.announced_at is not None)
    )


@dataclass(frozen=True)
class Impact:
    event: Event
    asset: str
    outcome: object
    benchmark: object | None
    relative: Decimal | None
    control_median: Decimal | None
    controls: int
    context: tuple[Decimal, Decimal] | None = None


def study(event, asset, prices, benchmark, cutoff, *, horizon=7):
    index = checked_index(prices)
    secondary = checked_index(benchmark)
    # First reference close strictly later than the verified publication boundary.
    boundary = max(event.public, event.received) if cutoff.basis == Basis.RECORDED else event.public
    anchor = midnight(boundary.date())
    target = label(index, anchor, horizon, ZERO, cutoff.recorded)
    if target is None or target.exit > cutoff.decision or event.received > cutoff.recorded:
        return None
    comparison = label(secondary, anchor, horizon, ZERO, cutoff.recorded)
    controls = []
    for j in range(1, 13):
        other = label(index, anchor - j * max(horizon + 1, 7) * DAY, horizon, ZERO, cutoff.recorded)
        if other and other.exit < boundary:
            controls.append(other.gross)
    pre_end = anchor if anchor < boundary else anchor - DAY
    prior = label(index, pre_end - 8 * DAY, 7, ZERO, cutoff.recorded)
    context = (prior.gross, prior.volatility) if prior else None
    return Impact(
        event,
        asset,
        target,
        comparison,
        target.gross - comparison.gross if comparison else None,
        median(controls) if len(controls) >= 5 else None,
        len(controls),
        context,
    )


@dataclass(frozen=True)
class Anomaly:
    end: datetime
    score: Decimal
    change: Decimal
    revision: str
    calibration: tuple[str, ...]


def anomalies(prices, *, window=90, threshold=Decimal(4)):
    """Returns-only diagnostic. Its archive measurement clock is not a live alert clock."""
    if not 30 <= window <= 365 or not Decimal(2) <= threshold <= Decimal(10):
        raise ValueError("Unsupported anomaly baseline or threshold")
    index = checked_index(prices)
    returns = {
        stamp: p.value / index[stamp - DAY].value - ONE
        for stamp, p in index.items()
        if stamp - DAY in index
    }
    output = []
    for end, current in sorted(returns.items()):
        dates = tuple(end - n * DAY for n in range(window, 0, -1))
        if not all(stamp in returns for stamp in dates):
            continue
        z = robust(tuple(returns[stamp] for stamp in dates), current)
        if z is not None and abs(z) >= threshold:
            output.append(
                Anomaly(
                    end,
                    z,
                    current,
                    index[end].witness.revision,
                    tuple(
                        index[stamp].witness.revision
                        for stamp in (end - (window + 1) * DAY, *dates)
                    ),
                )
            )
    return tuple(output)


def incident_matches(studied, alerts, *, days=3):
    """Descriptive proximity after the public event, grouped by event family."""
    if not 1 <= days <= 7:
        raise ValueError("Unsupported retrospective matching window")
    groups = {}
    for event in studied:
        groups[event.family] = min(groups.get(event.family, event.public), event.public)
    hit = {
        family
        for family, public in groups.items()
        if any(public < a.end <= public + days * DAY for a in alerts)
    }
    matched_alerts = tuple(
        a
        for a in alerts
        if any(public < a.end <= public + days * DAY for public in groups.values())
    )
    return len(groups), len(hit), len(matched_alerts), len(alerts) - len(matched_alerts)


@dataclass(frozen=True)
class IncidentAnalogue:
    identity: str
    family: str
    distance: Decimal
    baseline_differences: tuple[Decimal, Decimal]
    outcome: Decimal


def similar_incidents(query, history, *, same_category=True):
    """Compare pre-event seven-day return and volatility, excluding the query family."""
    closest = {}
    for candidate in history:
        older, target = candidate.event, query.event
        if (
            older.family == target.family
            or candidate.outcome.exit >= target.public
            or (same_category and older.category != target.category)
            or candidate.context is None
            or query.context is None
        ):
            continue
        delta = tuple(a - b for a, b in zip(candidate.context, query.context, strict=True))
        # Predeclared scales economically bound the effect of unlike feature units.
        d = abs(delta[0]) / Decimal(".10") + abs(delta[1]) / Decimal(".50")
        item = IncidentAnalogue(older.identity, older.family, d, delta, candidate.outcome.gross)
        if older.family not in closest or (d, older.identity) < (
            closest[older.family].distance,
            closest[older.family].identity,
        ):
            closest[older.family] = item
    if len(closest) < 5:
        return ()
    return tuple(sorted(closest.values(), key=lambda row: (row.distance, row.identity))[:5])
