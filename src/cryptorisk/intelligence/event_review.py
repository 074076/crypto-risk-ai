"""Deterministic review of events admitted by existing publisher adapters."""

from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from cryptorisk.intelligence.universe import Basis, Witness
from cryptorisk.onchain.contracts import midnight
from cryptorisk.predictive.diagnostics import detect, source_series
from cryptorisk.predictive.events import Event, study
from cryptorisk.predictive.history import VENUE_SCOPE, reference_prices, venue_index


@dataclass(frozen=True)
class Revision:
    event: Event
    permission: str
    assets: frozenset[str]
    action: str = "published"
    prior: str | None = None

    def witness(self):
        e = self.event
        return Witness(
            "event:" + e.family,
            e.source,
            e.revision,
            e.public,
            e.received,
            None if "unknown" in e.precision else e.public,
            self.permission,
            "event-assessment-v1",
            e.fingerprint,
        )


@dataclass(frozen=True)
class EventLedger:
    versions: tuple[Revision, ...] = ()

    def append(self, revision):
        event = revision.event
        witness = revision.witness()
        address = urlsplit(witness.source)
        previous = next(
            (r for r in reversed(self.versions) if r.event.identity == event.identity), None
        )
        if (
            len(self.versions) >= 512
            or address.scheme != "https"
            or not address.hostname
            or address.username
            or address.password
            or revision.action not in {"published", "corrected", "retracted"}
            or not revision.assets <= {"BTC", "ETH", "SOL"}
            or any(v.event.revision == event.revision for v in self.versions)
            or previous is None
            and (revision.action != "published" or revision.prior is not None)
            or previous is not None
            and (
                revision.action == "published"
                or revision.prior != previous.event.revision
                or event.received <= previous.event.received
                or event.public < previous.event.public
                or revision.permission != previous.permission
                or event.family != previous.event.family
                or urlsplit(previous.event.source).hostname != address.hostname
            )
        ):
            raise ValueError("Invalid publisher event revision")
        return EventLedger((*self.versions, revision))

    def visible(self, cutoff, permissions):
        active = {}
        for row in self.versions:
            if row.witness().visible(cutoff, permissions):
                active[row.event.identity] = row
        return tuple(active.values())


def changes(previous, current):
    """Explain revision changes without resurfacing withdrawn text."""
    if (
        previous.event.identity != current.event.identity
        or current.prior != previous.event.revision
    ):
        raise ValueError("Reassessment must identify the immediate prior revision")
    if current.action == "retracted":
        return "The publisher retracted this record. Withhold the previous interpretation."
    return (
        "The publisher corrected this record. Reassess asset mapping and supporting observations."
    )


@dataclass(frozen=True)
class Reaction:
    text: str
    inputs: tuple[Witness, ...] = ()


def reaction(research, revision, asset, horizon, venue=()):
    if revision.action == "retracted":
        return Reaction("Publisher retraction. Earlier impact interpretations are withheld.")
    if asset not in revision.assets:
        return Reaction(
            "An eligible mapping from this publication to the selected asset is missing."
        )
    if research.cutoff.basis != Basis.LATEST:
        return Reaction("This event outcome comparison requires retrospective reference closes.")
    if horizon not in {7, 14, 30}:
        return Reaction("Use 7, 14 or 30 days for the post-event return comparison.")
    use_venue = asset == "SOL" and bool(venue)
    if use_venue:
        marks = tuple(venue_index(venue, research.cutoff, {VENUE_SCOPE}).values())
    else:
        marks = reference_prices(research, asset)
    impact = study(revision.event, asset, marks, (), research.cutoff, horizon=horizon)
    if impact is None:
        return Reaction("The full post-event close path is unavailable at the selected cutoff.")
    keys = frozenset(impact.outcome.revisions)
    market = "Binance SOL/USDT Spot" if use_venue else f"{asset} USD reference"
    return Reaction(
        f"{market} returned {impact.outcome.gross:+.2%} over the eligible {horizon}-day reference path. "
        f"Maximum path drawdown was {impact.outcome.drawdown:.2%}. "
        "The fixed return window is descriptive.",
        tuple(p.witness for p in marks if p.witness.revision in keys),
    )


def select_event(ledger, cutoff, permissions, asset, query):
    """Resolve one explicit source identity or a recent eligible asset-mapped event."""
    entries = ledger.visible(cutoff, permissions)
    explicit = [r for r in entries if r.event.identity.casefold() in query.casefold()]
    if len(explicit) == 1:
        return explicit[0]
    recent = [
        r
        for r in entries
        if asset in r.assets
        and cutoff.decision - timedelta(days=30) <= r.event.public <= cutoff.decision
    ]
    if not recent and any(
        word in query.casefold() for word in ("legislation", "regulatory", "geopolitic")
    ):
        recent = [
            r
            for r in entries
            if r.event.category == "legislative action"
            and cutoff.decision - timedelta(days=30) <= r.event.public <= cutoff.decision
        ]
    return max(recent, key=lambda r: (r.event.public, r.event.identity)) if recent else None


def admitted_events(research, bills, releases, *, crisis):
    """Project trusted production adapters. Unattributed market movement stays separate."""
    from cryptorisk.macro.events import GPO_RIGHTS
    from cryptorisk.predictive.events import EVENT_SCOPE, events, legislative_actions
    from cryptorisk.predictive.release_events import RELEASE_SCOPE

    crisis_records = events(research.cutoff, {EVENT_SCOPE}) if crisis else ()
    laws = legislative_actions(bills, research.cutoff, {GPO_RIGHTS})
    ledger = EventLedger()
    allowed = set()
    for records, rights, assets in (
        (crisis_records, EVENT_SCOPE, frozenset()),
        (laws, GPO_RIGHTS, frozenset()),
        (releases, RELEASE_SCOPE, frozenset({"SOL"})),
    ):
        if records:
            allowed.add(rights)
        for record in records:
            ledger = ledger.append(Revision(record, rights, assets))
    return ledger, frozenset(allowed)


def anomaly_context(research, revision, asset, sol_venue=()):
    if (
        revision.action == "retracted"
        or asset not in revision.assets
        or research.cutoff.basis != Basis.LATEST
        or revision.witness().public is None
    ):
        return ()
    use_venue = asset == "SOL" and bool(sol_venue)
    prices = (
        tuple(venue_index(sol_venue, research.cutoff, {VENUE_SCOPE}).values())
        if use_venue
        else reference_prices(research, asset)
    )
    start = midnight(revision.event.public.date()) + timedelta(days=1)
    end = min(start + timedelta(days=2), midnight(research.cutoff.decision.date()))
    if start > end or not prices:
        return ()
    allowed = research.permissions | ({VENUE_SCOPE} if use_venue else set())
    observations = source_series(research, asset, prices, start, end)
    return tuple(
        (name, result)
        for name in (
            "price return",
            "venue base volume",
            "funding",
            "oi",
            "network activity change",
        )
        if observations.get(name)
        for result in detect(observations[name], start, end, research.cutoff, allowed)
        if result.state == "alert"
    )
