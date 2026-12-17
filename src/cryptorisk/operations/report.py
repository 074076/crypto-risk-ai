"""Deterministic private briefing backed by currently authorized receipt history."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from cryptorisk.intelligence.universe import Basis
from cryptorisk.predictive.events import Event
from cryptorisk.predictive.release_events import TAG

from .analytics import price_diagnostic
from .publications import BLS_SCOPE, FED_SCOPE

CONTINUOUS_RELEASE_SCOPE = "Continuous attributed Solana/Anza software release metadata"


def close_anomaly(rows):
    """Reuse the approved 90-return median/MAD diagnostic on a contiguous UTC grid."""
    return price_diagnostic(rows, 86400)


def briefing(store, day, now):
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    cutoff = min(now, end)
    return store.history(day, cutoff=cutoff)


def current_anomalies(store, now):
    for row in store.assessments(now):
        if (
            row["source"].startswith("spot-")
            and now.timestamp() - row["measured"] <= 52 * 3600
            and row["score"] is not None
            and abs(Decimal(row["score"])) >= 4
        ):
            yield (
                row["source"].removeprefix("spot-"),
                Decimal(row["change"]),
                Decimal(row["score"]),
                datetime.fromtimestamp(row["measured"], UTC),
            )


def eligible_releases(store, cutoff):
    boundary = (
        min(cutoff.recorded, cutoff.decision) if cutoff.basis == Basis.RECORDED else cutoff.recorded
    )
    events = []
    for row in store.releases_at(boundary):
        match = TAG.fullmatch(row["url"].rsplit("/", 1)[-1])
        public = datetime.fromtimestamp(row["published"], UTC)
        if match is None or public > cutoff.decision:
            continue
        events.append(
            Event(
                row["identity"],
                f"anza-xyz/agave:v{match[1]}.{match[2]}",
                "client software release",
                public,
                datetime.fromtimestamp(row["received"], UTC),
                row["precision"],
                row["url"],
                row["revision"],
                row["digest"],
                row["description"],
            )
        )
    return tuple(events)


def monitored_publications(store, cutoff):
    boundary = (
        min(cutoff.recorded, cutoff.decision) if cutoff.basis == Basis.RECORDED else cutoff.recorded
    )
    for source, scope in (("fed-monetary", FED_SCOPE), ("bls-bulletin", BLS_SCOPE)):
        for row in store.releases_at(boundary, source):
            public = datetime.fromtimestamp(row["published"], UTC)
            if public <= cutoff.decision:
                yield (
                    Event(
                        row["identity"],
                        row["identity"],
                        row["kind"].lower(),
                        public,
                        datetime.fromtimestamp(row["received"], UTC),
                        row["precision"],
                        row["url"],
                        row["revision"],
                        row["digest"],
                        row["description"],
                    ),
                    scope,
                )
