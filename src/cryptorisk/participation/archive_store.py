"""Private, immutable archive partitions with bounded, as-of reads."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

PROVIDER = "binance-vision"
FEEDS = frozenset({"funding", "futures daily", "positioning"})
MAX_BYTES = 256_000_000


@dataclass(frozen=True)
class Partition:
    path: Path
    asset: str
    feed: str
    period: str
    acquired: datetime
    fingerprint: str
    start: datetime
    end: datetime

    def asof(self, cutoff):
        bound = min(cutoff, self.acquired).astimezone(UTC)
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                row = db.execute(
                    """SELECT acquired, digest FROM archive WHERE asset=? AND feed=? AND period=?
                       AND acquired <= ? ORDER BY acquired DESC LIMIT 1""",
                    (self.asset, self.feed, self.period, bound.isoformat(timespec="microseconds")),
                ).fetchone()
        except sqlite3.Error as exc:
            raise ValueError("Historical archive index is unavailable") from exc
        if row is None:
            return None
        return replace(self, acquired=datetime.fromisoformat(row[0]), fingerprint=row[1])

    def load(self):
        from cryptorisk.predictive.acquisition import admit_payload, request

        item = request(PROVIDER, self.asset, self.feed, self.period)
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                row = db.execute(
                    """SELECT body, companion FROM archive
                       WHERE asset=? AND feed=? AND period=? AND acquired=? AND digest=?
                       AND length(body)<=? AND length(companion)<=512""",
                    (
                        self.asset,
                        self.feed,
                        self.period,
                        self.acquired.isoformat(timespec="microseconds"),
                        self.fingerprint,
                        item.limit,
                    ),
                ).fetchone()
        except sqlite3.Error as exc:
            raise ValueError("Stored archive is unavailable") from exc
        if row is None or sha256(row[0]).hexdigest() != self.fingerprint:
            raise ValueError("Stored archive is missing or changed")
        sample = admit_payload(item, row[0], self.acquired, row[1])
        if sample.start != self.start or sample.end != self.end:
            raise ValueError("Stored archive window changed")
        return sample


def store(root, item, sample, body, companion):
    from cryptorisk.predictive.acquisition import request, safe_directory

    if (
        item != request(PROVIDER, item.asset, item.feed, item.period)
        or item.feed not in FEEDS
        or not companion
        or not 0 < len(companion) <= 512
        or not 0 < len(body) <= item.limit
        or sample.receipt.origin != "direct"
        or sample.identity != "official checksum verified"
        or sample.source != item.url
        or sha256(body).hexdigest() != sample.receipt.fingerprint
    ):
        raise ValueError("A checksum-verified publisher partition is required")
    root = Path(root).expanduser().resolve()
    safe_directory(root, item)
    path = root / "derivative-history.sqlite3"
    if path.is_symlink():
        raise ValueError("Linked archive database is unsupported")
    path.touch(mode=0o600, exist_ok=True)
    acquired = sample.receipt.retrieved.astimezone(UTC)
    partition = Partition(
        path,
        item.asset,
        item.feed,
        item.period,
        acquired,
        sample.receipt.fingerprint,
        sample.start,
        sample.end,
    )
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("""CREATE TABLE IF NOT EXISTS archive (
            asset TEXT NOT NULL, feed TEXT NOT NULL, period TEXT NOT NULL,
            acquired TEXT NOT NULL, digest TEXT NOT NULL, body BLOB NOT NULL, companion BLOB NOT NULL,
            PRIMARY KEY(asset, feed, period, acquired)
        )""")
        db.execute("BEGIN IMMEDIATE")
        key = (item.asset, item.feed, item.period, acquired.isoformat(timespec="microseconds"))
        old = db.execute(
            "SELECT digest FROM archive WHERE asset=? AND feed=? AND period=? AND acquired=?",
            key,
        ).fetchone()
        if old is not None:
            if old[0] != partition.fingerprint:
                raise ValueError("Conflicting publisher archive at the same receipt time")
            return partition
        size = db.execute(
            "SELECT coalesce(sum(length(body)+length(companion)),0) FROM archive"
        ).fetchone()[0]
        if size + len(body) + len(companion) > MAX_BYTES:
            raise ValueError("Private archive byte budget exceeded")
        db.execute(
            "INSERT INTO archive VALUES (?, ?, ?, ?, ?, ?, ?)",
            (*key, partition.fingerprint, body, companion),
        )
    return partition
