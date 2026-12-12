"""Bounded historical snapshots and immutable prospective research records."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from cryptorisk.intelligence.research import CODES, authenticate
from cryptorisk.intelligence.universe import Basis, Cutoff, valid
from cryptorisk.onchain.contracts import DAY, midnight, utc
from cryptorisk.onchain.sources import SPECS
from cryptorisk.predictive.history import (
    ASSETS,
    HORIZONS,
    VENUE_DATASET,
    VENUE_SCOPE,
    checked_index,
    fingerprint,
    label,
    reference_prices,
    venue_index,
)


def index_history(research, asset, anchors, *, window=180, claims=None):
    dates = tuple(utc(d) for d in anchors)
    if not 1 <= len(dates) <= 24 or tuple(sorted(set(dates))) != dates:
        raise ValueError("Select up to 24 unique ordered research boundaries")
    if claims is None:
        return tuple(research.snapshot(asset, stamp, window) for stamp in dates)
    if len(claims) != len(dates) or any(
        (row.asset, row.end, row.window) != (asset, stamp, window)
        for stamp, row in zip(dates, claims, strict=True)
    ):
        raise ValueError("Index snapshot claim does not match its declared schedule")
    return tuple(authenticate(row, research) for row in claims)


@dataclass(frozen=True)
class Abstention:
    asset: str
    horizon: int
    decision: datetime
    collected: datetime
    experiment: str | None
    inputs: tuple[str, ...]
    protocol: str
    instrument: str | None = None
    permissions: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    version: str = "abstention-v2"
    fee_bps: Decimal = Decimal(20)

    def __post_init__(self):
        object.__setattr__(self, "decision", utc(self.decision))
        object.__setattr__(self, "collected", utc(self.collected))
        object.__setattr__(self, "permissions", tuple(sorted(set(self.permissions))))
        if (
            self.asset not in ASSETS
            or self.horizon not in HORIZONS
            or utc(self.decision) != utc(self.collected)
            or not self.protocol
            or len(self.protocol) > 100
            or len(self.inputs) > 200
            or len(self.evidence) > 200
            or len(self.permissions) > 32
            or any(not v or len(v) > 160 for v in self.permissions)
            or self.version != "abstention-v2"
            or not valid(self.fee_bps)
            or not Decimal(0) <= self.fee_bps <= Decimal(500)
            or self.instrument is not None
            and self.instrument != SPECS[CODES[self.asset]].dataset
            and not (
                self.asset == "SOL"
                and self.instrument == VENUE_DATASET
                and VENUE_SCOPE in self.permissions
            )
            or any(
                len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
                for value in (
                    *self.inputs,
                    *self.evidence,
                    *((self.experiment,) if self.experiment else ()),
                )
            )
        ):
            raise ValueError("Invalid prospective abstention record")

    @property
    def identity(self):
        parts = (self.asset, self.horizon, self.decision.isoformat(), self.protocol)
        return (
            fingerprint(*parts, self.instrument)
            if self.instrument == VENUE_DATASET
            else fingerprint(*parts)
        )


def _encode(record):
    return json.dumps(
        asdict(record),
        default=lambda value: str(value) if isinstance(value, Decimal) else value.isoformat(),
        sort_keys=True,
    )


def _decoded(payload):
    fields = json.loads(payload)
    for key in ("decision", "collected"):
        fields[key] = datetime.fromisoformat(fields[key])
    for key in ("inputs", "permissions", "evidence"):
        fields[key] = tuple(fields.get(key, ()))
    fields["fee_bps"] = Decimal(fields.get("fee_bps", 20))
    return Abstention(**fields)


def _journal(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS predictive_abstentions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS predictive_outcomes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    for table in ("predictive_abstentions", "predictive_outcomes"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_changes BEFORE UPDATE
            ON {table} BEGIN SELECT RAISE(ABORT,'append-only'); END""")
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_removals BEFORE DELETE
            ON {table} BEGIN SELECT RAISE(ABORT,'append-only'); END""")


def _find(db, event):
    row = db.execute(
        "SELECT id, payload FROM predictive_abstentions WHERE id = ?", (event.identity,)
    ).fetchone()
    if row is None:
        # The previous journal keyed by the caller's offset. Check legacy records.
        candidates = db.execute(
            """SELECT id, payload FROM predictive_abstentions
               WHERE json_extract(payload,'$.version') IS NULL AND
               json_extract(payload,'$.asset') = ? AND json_extract(payload,'$.protocol') = ?
               AND json_extract(payload,'$.horizon') = ?""",
            (event.asset, event.protocol, event.horizon),
        )
        row = next((row for row in candidates if _decoded(row[1]).identity == event.identity), None)
    return row


def record_abstention(path: Path, event: Abstention):
    """Insert at most one immutable decision per asset, horizon, instant and protocol."""
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _journal(db)
        prior = _find(db, event)
        if prior:
            if _decoded(prior[1]) != event:
                raise ValueError("A prior prospective decision cannot be replaced")
            return False
        db.execute(
            "INSERT INTO predictive_abstentions VALUES (?, ?)", (event.identity, _encode(event))
        )
    return True


def capture_abstention(
    path, asset, horizon, research, *, venue=(), clock=lambda: datetime.now(UTC)
):
    """Record an actual local decision with the permitted receipts currently on hand."""
    stamp = utc(clock())
    scope = replace(research, cutoff=Cutoff(stamp, stamp, Basis.RECORDED))
    if venue and asset != "SOL":
        raise ValueError("SOL/USDT cannot substitute for another asset")
    marks = (
        tuple(venue_index(venue, scope.cutoff, scope.permissions).values())
        if venue
        else reference_prices(scope, asset)
    )
    evidence = tuple(p.witness.revision for p in marks[-31:])
    inputs = tuple(dict.fromkeys(p.witness.fingerprint for p in marks[-31:]))
    event = Abstention(
        asset,
        horizon,
        stamp,
        stamp,
        None,
        inputs,
        "prospective-abstention-only",
        instrument=VENUE_DATASET if venue else SPECS[CODES[asset]].dataset,
        permissions=tuple(scope.permissions),
        evidence=evidence,
    )
    record_abstention(path, event)
    return event


@dataclass(frozen=True)
class Matured:
    decision_id: str
    recorded: datetime
    instrument: str
    entry: datetime
    exit: datetime
    gross: Decimal
    net: Decimal
    revisions: tuple[str, ...]


def settle_abstention(path, event, research, *, venue=()):
    """Append a benchmark observation once the next-close path has actually matured."""
    stamp = research.cutoff.recorded
    anchor = midnight(event.decision.date())
    if (
        event.instrument is None
        or not set(event.permissions) <= research.permissions
        or anchor + (event.horizon + 1) * DAY > min(research.cutoff.decision, stamp)
    ):
        raise ValueError(
            "Matured settlement requires original permissions, instrument and elapsed horizon"
        )
    reference = replace(research, cutoff=Cutoff(research.cutoff.decision, stamp, Basis.LATEST))
    if venue and event.instrument != VENUE_DATASET:
        raise ValueError("Venue data cannot substitute for USD settlement")
    prices = (
        venue_index(venue, reference.cutoff, reference.permissions)
        if event.instrument == VENUE_DATASET
        else checked_index(reference_prices(reference, event.asset))
    )
    observed = label(prices, anchor, event.horizon, event.fee_bps, stamp)
    if observed is None:
        raise ValueError("Complete admitted outcome path is unavailable")
    outcome = Matured(
        event.identity,
        stamp,
        event.instrument,
        observed.entry,
        observed.exit,
        observed.gross,
        observed.net,
        observed.revisions,
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _journal(db)
        prior = _find(db, event)
        if prior is None or _decoded(prior[1]) != event:
            raise ValueError("Settlement requires the immutable original decision")
        existing = db.execute(
            "SELECT payload FROM predictive_outcomes WHERE id = ?", (event.identity,)
        ).fetchone()
        if existing:
            previous = json.loads(existing[0])
            data = json.loads(_encode(outcome))
            if {k: v for k, v in previous.items() if k != "recorded"} != {
                k: v for k, v in data.items() if k != "recorded"
            }:
                raise ValueError("A matured observation cannot be replaced")
            return False
        db.execute(
            "INSERT INTO predictive_outcomes VALUES (?, ?)", (event.identity, _encode(outcome))
        )
    return True
