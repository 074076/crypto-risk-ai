"""Bounded historical index snapshots and an abstention-only prospective journal."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from cryptorisk.intelligence.research import authenticate
from cryptorisk.onchain.contracts import utc
from cryptorisk.predictive.history import ASSETS, HORIZONS, fingerprint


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

    def __post_init__(self):
        if (
            self.asset not in ASSETS
            or self.horizon not in HORIZONS
            or utc(self.decision) != utc(self.collected)
            or not self.protocol
            or len(self.protocol) > 100
            or len(self.inputs) > 200
            or any(
                len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
                for value in (*self.inputs, *((self.experiment,) if self.experiment else ()))
            )
        ):
            raise ValueError("Invalid prospective abstention record")

    @property
    def identity(self):
        return fingerprint(self.asset, self.horizon, self.decision.isoformat(), self.protocol)


def record_abstention(path: Path, event: Abstention):
    """Insert at most one immutable decision per asset, horizon, instant and protocol."""
    payload = json.dumps(asdict(event), default=lambda value: value.isoformat(), sort_keys=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS predictive_abstentions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        db.execute(
            """CREATE TRIGGER IF NOT EXISTS predictive_no_changes BEFORE UPDATE
               ON predictive_abstentions BEGIN SELECT RAISE(ABORT,'append-only'); END"""
        )
        db.execute(
            """CREATE TRIGGER IF NOT EXISTS predictive_no_removals BEFORE DELETE
               ON predictive_abstentions BEGIN SELECT RAISE(ABORT,'append-only'); END"""
        )
        added = db.execute(
            "INSERT INTO predictive_abstentions VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (event.identity, payload),
        ).rowcount
        if added:
            return True
        prior = db.execute(
            "SELECT payload FROM predictive_abstentions WHERE id = ?", (event.identity,)
        ).fetchone()
        if prior[0] != payload:
            raise ValueError("A prior prospective decision cannot be replaced")
    return False
