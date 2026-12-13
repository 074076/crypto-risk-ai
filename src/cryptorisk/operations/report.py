"""Deterministic private briefing backed by currently authorized receipt history."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from cryptorisk.intelligence.indices import robust
from cryptorisk.intelligence.universe import Basis
from cryptorisk.predictive.events import Event
from cryptorisk.predictive.release_events import TAG

from .store import ASSETS

CONTINUOUS_RELEASE_SCOPE = "Continuous attributed Solana/Anza software release metadata"


def close_anomaly(rows):
    """Reuse the approved 90-return median/MAD diagnostic on a contiguous UTC grid."""
    if (
        len(rows) != 92
        or any(
            after["measured"] - before["measured"] != 86400
            for before, after in zip(rows, rows[1:], strict=False)
        )
        or any(row["value"] is None or Decimal(str(row["value"])) <= 0 for row in rows)
    ):
        return None
    values = [Decimal(str(row["value"])) for row in rows]
    returns = tuple(after / before - 1 for before, after in zip(values, values[1:], strict=False))
    score = robust(returns[:-1], returns[-1])
    return (returns[-1], score) if score is not None else None


def briefing(store, day, now):
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    cutoff = min(now, end)
    return store.history(day, cutoff=cutoff)


def current_anomalies(store, now):
    for asset in ASSETS:
        rows = store.daily_closes(f"spot-{asset}", now)
        if not rows or now.timestamp() - rows[-1]["measured"] > 52 * 3600:
            continue
        result = close_anomaly(rows)
        if result and abs(result[1]) >= Decimal(4):
            yield asset, result[0], result[1], datetime.fromtimestamp(rows[-1]["measured"], UTC)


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
