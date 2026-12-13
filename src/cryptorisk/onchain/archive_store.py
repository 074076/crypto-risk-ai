"""Immutable Coin Metrics export storage with an asset and receipt-time index."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path

from cryptorisk.onchain.contracts import Receipt
from cryptorisk.onchain.sources import MAX_BYTES, SPECS, Spec, read_archive

STORE_BYTES = 384_000_000


@dataclass(frozen=True)
class StoredArchive:
    path: Path
    spec: Spec
    receipt: Receipt
    delivered: int
    first_date: date
    last_date: date

    def versions(self, cutoff):
        bound = (
            min(self.receipt.acquired, cutoff).astimezone(UTC).isoformat(timespec="microseconds")
        )
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                records = db.execute(
                    """SELECT acquired, digest FROM archive
                       WHERE code=? AND acquired<=? ORDER BY acquired LIMIT 257""",
                    (self.spec.code, bound),
                ).fetchall()
        except sqlite3.Error as exc:
            raise ValueError("Historical Coin Metrics index is unavailable") from exc
        if len(records) > 256:
            raise ValueError("Historical Coin Metrics version query exceeds its budget")
        return tuple((self, datetime.fromisoformat(stamp), digest) for stamp, digest in records)

    def load(self, stamp, digest, window=None):
        if self.path.is_symlink():
            raise ValueError("Linked Coin Metrics database is unsupported")
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                row = db.execute(
                    """SELECT body FROM archive WHERE code=? AND acquired=? AND digest=?
                       AND length(body)<=?""",
                    (self.spec.code, stamp.isoformat(timespec="microseconds"), digest, MAX_BYTES),
                ).fetchone()
        except sqlite3.Error as exc:
            raise ValueError("Historical Coin Metrics archive is unavailable") from exc
        if row is None or sha256(row[0]).hexdigest() != digest:
            raise ValueError("Historical Coin Metrics archive failed its fingerprint check")
        return read_archive(row[0], self.spec.code, stamp, permitted=True, window=window)


def store(root, archive, body):
    """Persist only verified, complete exports from the canonical direct route."""
    receipt = archive.receipt
    if (
        receipt.origin != "direct"
        or archive.partial
        or archive.spec != SPECS.get(archive.spec.code)
        or not 0 < len(body) <= MAX_BYTES
        or sha256(body).hexdigest() != receipt.fingerprint
    ):
        raise ValueError("Verified direct Coin Metrics export required")
    path = Path(root).resolve() / "coin-history.sqlite3"
    if path.is_symlink():
        raise ValueError("Linked Coin Metrics database is unsupported")
    path.touch(mode=0o600, exist_ok=True)
    stamp = receipt.acquired.astimezone(UTC).isoformat(timespec="microseconds")
    key = archive.spec.code, stamp
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("""CREATE TABLE IF NOT EXISTS archive (
            code TEXT NOT NULL, acquired TEXT NOT NULL, digest TEXT NOT NULL,
            body BLOB NOT NULL, PRIMARY KEY(code, acquired)
        )""")
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT digest FROM archive WHERE code=? AND acquired=?", key).fetchone()
        if old is None:
            size = db.execute("SELECT coalesce(sum(length(body)),0) FROM archive").fetchone()[0]
            if size + len(body) > STORE_BYTES:
                raise ValueError("Coin Metrics storage byte budget exceeded")
            db.execute("INSERT INTO archive VALUES (?, ?, ?, ?)", (*key, receipt.fingerprint, body))
        elif old[0] != receipt.fingerprint:
            raise ValueError("Conflicting Coin Metrics exports at the same receipt time")
    return StoredArchive(
        path, archive.spec, receipt, archive.delivered, archive.first_date, archive.last_date
    )
