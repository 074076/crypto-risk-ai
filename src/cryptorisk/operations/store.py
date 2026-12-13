"""Restart-safe collection checkpoints, revision history and local alert inbox."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from cryptorisk.predictive.source_permissions import Use, allows

from . import prospective

ASSETS = ("BTC", "ETH", "SOL")
SOURCES = {
    "sentiment": ("alternative-me", 6 * 3600, 36 * 3600),
    **{f"spot-{asset}": ("binance-vision", 4 * 3600, 72 * 3600) for asset in ASSETS},
    "solana-publications": ("solana-releases", 1800, 24 * 3600),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS worker (id INTEGER PRIMARY KEY CHECK(id=1), seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS feeds (
    source TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,
    generation INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0,
    lease INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
    success REAL, failure REAL, status TEXT, elapsed REAL, failures INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS observations (
    seq INTEGER PRIMARY KEY, source TEXT NOT NULL, generation INTEGER NOT NULL,
    identity TEXT NOT NULL, instrument TEXT NOT NULL, kind TEXT NOT NULL,
    measured REAL NOT NULL, published REAL, precision TEXT NOT NULL,
    received REAL NOT NULL, revision TEXT NOT NULL, digest TEXT NOT NULL,
    url TEXT NOT NULL, value TEXT, description TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS observation_head ON observations(source,generation,identity,seq);
CREATE INDEX IF NOT EXISTS observation_cutoff ON observations(source,generation,received,seq);
CREATE TABLE IF NOT EXISTS rules (
    instrument TEXT PRIMARY KEY, threshold REAL NOT NULL,
    quiet_start INTEGER NOT NULL, quiet_end INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, seq INTEGER NOT NULL UNIQUE,
    created REAL NOT NULL, change REAL NOT NULL, status TEXT NOT NULL,
    acknowledged REAL, previous_seq INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS alerts_created ON alerts(created);
"""


def _epoch(value):
    if value.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value.timestamp()


@dataclass(frozen=True)
class Observation:
    identity: str
    instrument: str
    kind: str
    measured: datetime
    published: datetime | None
    precision: str
    received: datetime
    revision: str
    digest: str
    url: str
    value: Decimal | None
    description: str

    def __post_init__(self):
        received = _epoch(self.received)
        if (
            _epoch(self.measured) > received
            or self.published is not None
            and _epoch(self.published) > received
            or self.value is not None
            and not Decimal(self.value).is_finite()
            or any(
                len(item) != 64 or any(c not in "0123456789abcdef" for c in item)
                for item in (self.revision, self.digest)
            )
        ):
            raise ValueError("Invalid admitted observation or clock")


@dataclass(frozen=True)
class Lease:
    source: str
    generation: int
    revision: int


class Store:
    def __init__(self, directory: Path, *, evidence_limit: int = 100_000):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "continuous-research-v1.sqlite3"
        self.evidence_limit = evidence_limit
        with self._transaction() as db:
            db.executescript(SCHEMA + prospective.SCHEMA)
            db.executemany(
                "INSERT OR IGNORE INTO feeds(source) VALUES (?)", ((source,) for source in SOURCES)
            )

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    def permission(self, source, enabled):
        if source not in SOURCES:
            raise ValueError("Unknown source")
        if enabled and not allows(
            SOURCES[source][0], Use.ACQUIRE, Use.RETAIN, Use.STORE, Use.DERIVE
        ):
            raise ValueError("Source scope does not allow ongoing local collection")
        with self._transaction() as db:
            changed = db.execute(
                """UPDATE feeds SET enabled=?, generation=generation+1, due=0,
                   success=NULL, failure=NULL, status=NULL, elapsed=NULL, failures=0
                   WHERE source=? AND enabled!=?""",
                (int(enabled), source, int(enabled)),
            ).rowcount
            if changed and not enabled:
                db.execute(
                    """UPDATE alerts SET status='withdrawn: source permission'
                       WHERE status='issued' AND seq IN
                       (SELECT seq FROM observations WHERE source=?)""",
                    (source,),
                )

    def authorization(self, source):
        with self._transaction() as db:
            row = db.execute(
                "SELECT generation FROM feeds WHERE source=? AND enabled=1", (source,)
            ).fetchone()
            if row is not None and allows(SOURCES[source][0], Use.ACQUIRE, Use.STORE, Use.RETAIN):
                return row["generation"]
        return None

    def reserve(self, source, now):
        epoch = _epoch(now)
        with self._transaction() as db:
            row = db.execute("SELECT * FROM feeds WHERE source=?", (source,)).fetchone()
            if (
                row is None
                or not row["enabled"]
                or row["due"] > epoch
                or not allows(SOURCES[source][0], Use.ACQUIRE, Use.STORE, Use.RETAIN, Use.DERIVE)
            ):
                return None
            number = row["lease"] + 1
            db.execute(
                "UPDATE feeds SET lease=?, attempts=attempts+1, due=? WHERE source=?",
                (number, epoch + 180, source),
            )
            return Lease(source, row["generation"], number)

    @staticmethod
    def _active(db, lease):
        return db.execute(
            "SELECT * FROM feeds WHERE source=? AND enabled=1 AND generation=? AND lease=?",
            (lease.source, lease.generation, lease.revision),
        ).fetchone()

    def fail(self, lease, now, status, elapsed, cooldown=0):
        epoch = _epoch(now)
        with self._transaction() as db:
            row = self._active(db, lease)
            if row is not None:
                retry = min(SOURCES[lease.source][1], 60 * 2 ** min(row["failures"], 8))
                db.execute(
                    """UPDATE feeds SET due=?, failure=?, status=?, elapsed=?,
                       failures=failures+1, lease=lease+1 WHERE source=?""",
                    (epoch + max(retry, cooldown), epoch, status, elapsed, lease.source),
                )

    def commit(self, lease, observations, now, elapsed):
        epoch = _epoch(now)
        if len(observations) > 512 or any(_epoch(item.received) > epoch for item in observations):
            raise ValueError("Collection exceeded its batch budget or receipt boundary")
        with self._transaction() as db:
            if self._active(db, lease) is None or not allows(
                SOURCES[lease.source][0], Use.STORE, Use.RETAIN, Use.RESEARCH, Use.DERIVE
            ):
                return 0
            count = 0
            available = (
                self.evidence_limit - db.execute("SELECT count(*) FROM observations").fetchone()[0]
            )
            for item in observations:
                head = db.execute(
                    """SELECT seq, revision, received FROM observations
                       WHERE source=? AND generation=? AND identity=? ORDER BY seq DESC LIMIT 1""",
                    (lease.source, lease.generation, item.identity),
                ).fetchone()
                if head is not None:
                    if head["revision"] == item.revision:
                        continue
                    if head["received"] >= _epoch(item.received):
                        raise ValueError("Conflicting revision arrived without a later receipt")
                if count >= available:
                    raise ValueError("Local evidence capacity reached")
                seq = db.execute(
                    """INSERT INTO observations(source,generation,identity,instrument,kind,
                       measured,published,precision,received,revision,digest,url,value,description)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        lease.source,
                        lease.generation,
                        item.identity,
                        item.instrument,
                        item.kind,
                        _epoch(item.measured),
                        _epoch(item.published) if item.published else None,
                        item.precision,
                        _epoch(item.received),
                        item.revision,
                        item.digest,
                        item.url,
                        str(item.value) if item.value is not None else None,
                        item.description,
                    ),
                ).lastrowid
                if head is not None:
                    db.execute(
                        """UPDATE alerts SET status='withdrawn: observation revised'
                           WHERE status='issued' AND (seq=? OR previous_seq=?)""",
                        (head["seq"], head["seq"]),
                    )
                self._alert(db, lease, item, seq, now)
                count += 1
            prospective.advance(db, lease, now)
            interval = SOURCES[lease.source][1]
            if count and lease.source.startswith("spot-"):
                # Advance bounded archive backfill after a productive cycle, then settle
                # to the ordinary cadence when no newly reachable partitions remain.
                recent = db.execute(
                    """SELECT count(DISTINCT identity) FROM observations
                       WHERE source=? AND generation=? AND measured>=?""",
                    (lease.source, lease.generation, epoch - epoch % 86400 - 92 * 86400),
                ).fetchone()[0]
                if recent < 92:
                    interval = 180
            db.execute(
                """UPDATE feeds SET success=?, due=?, status='Validated', elapsed=?, failures=0, lease=lease+1
                   WHERE source=?""",
                (epoch, epoch + interval, elapsed, lease.source),
            )
            return count

    @staticmethod
    def _alert(db, lease, item, seq, now):
        if item.kind != "Completed spot close" or item.value is None or item.value <= 0:
            return
        if now - item.measured > timedelta(hours=52):
            return
        rule = db.execute("SELECT * FROM rules WHERE instrument=?", (item.instrument,)).fetchone()
        if rule is None:
            return
        hour = now.astimezone(UTC).hour
        start, end = rule["quiet_start"], rule["quiet_end"]
        quiet = start <= hour < end if start <= end else hour >= start or hour < end
        if quiet:
            return
        previous = db.execute(
            """SELECT seq,value FROM observations WHERE source=? AND generation=?
               AND kind=? AND instrument=? AND measured=? ORDER BY seq DESC LIMIT 1""",
            (
                lease.source,
                lease.generation,
                item.kind,
                item.instrument,
                _epoch(item.measured - timedelta(days=1)),
            ),
        ).fetchone()
        if previous is None or Decimal(str(previous["value"])) <= 0:
            return
        change = (Decimal(item.value) / Decimal(str(previous["value"])) - 1) * 100
        if abs(change) < Decimal(str(rule["threshold"])):
            return
        epoch = _epoch(now)
        count = db.execute(
            "SELECT count(*) FROM alerts WHERE created>?", (epoch - 86400,)
        ).fetchone()[0]
        if count < 12:
            db.execute(
                """INSERT INTO alerts(seq,created,change,status,previous_seq)
                   VALUES (?,?,?,'issued',?)""",
                (seq, epoch, float(change), previous["seq"]),
            )

    def alert_rule(self, asset, threshold, quiet_start=0, quiet_end=0):
        if (
            asset not in ASSETS
            or not 0.1 <= threshold <= 100
            or any(type(hour) is not int or not 0 <= hour < 24 for hour in (quiet_start, quiet_end))
        ):
            raise ValueError("Invalid close-to-close alert rule")
        with self._transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO rules VALUES (?,?,?,?)",
                (f"Binance Spot {asset}/USDT", threshold, quiet_start, quiet_end),
            )

    def remove_rule(self, asset):
        if asset not in ASSETS:
            raise ValueError("Unknown alert asset")
        with self._transaction() as db:
            db.execute("DELETE FROM rules WHERE instrument=?", (f"Binance Spot {asset}/USDT",))

    def acknowledge(self, alert_id, now):
        with self._transaction() as db:
            db.execute(
                "UPDATE alerts SET acknowledged=? WHERE id=? AND acknowledged IS NULL",
                (_epoch(now), alert_id),
            )

    def history(self, day: date, *, cutoff: datetime):
        start = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
        left, right = _epoch(start), _epoch(start + timedelta(days=1))
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT o.* FROM observations o JOIN feeds f
                       ON f.source=o.source AND f.enabled=1 AND f.generation=o.generation
                       WHERE o.received>=? AND o.received<? AND o.received<=?
                       AND NOT EXISTS (
                         SELECT 1 FROM observations later WHERE later.source=o.source
                         AND later.generation=o.generation AND later.identity=o.identity
                         AND later.seq>o.seq AND later.received<=?
                       ) ORDER BY o.received DESC, o.seq DESC LIMIT 300""",
                    (left, right, _epoch(cutoff), _epoch(cutoff)),
                )
                if allows(SOURCES[row["source"]][0], Use.RESEARCH)
            ]

    def releases_at(self, cutoff):
        """Return admitted heads at an actual receipt boundary under current permission."""
        if not allows("solana-releases", Use.RETAIN, Use.RESEARCH):
            return ()
        stamp = _epoch(cutoff)
        with self._transaction() as db:
            return tuple(
                dict(row)
                for row in db.execute(
                    """SELECT o.* FROM observations o JOIN feeds f
                       ON f.source=o.source AND f.enabled=1 AND f.generation=o.generation
                       WHERE o.source='solana-publications' AND o.received<=?
                       AND NOT EXISTS (
                         SELECT 1 FROM observations later WHERE later.source=o.source
                         AND later.generation=o.generation AND later.identity=o.identity
                         AND later.seq>o.seq AND later.received<=?
                       ) ORDER BY o.measured DESC LIMIT 100""",
                    (stamp, stamp),
                )
            )

    def daily_closes(self, source, cutoff):
        """Current-authority revision of each completed close as actually known by cutoff."""
        if source not in {f"spot-{asset}" for asset in ASSETS}:
            raise ValueError("Unknown Spot lane")
        stamp = _epoch(cutoff)
        if not allows(SOURCES[source][0], Use.RESEARCH, Use.DERIVE):
            return []
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT o.* FROM observations o JOIN feeds f
                       ON f.source=o.source AND f.enabled=1 AND f.generation=o.generation
                       WHERE o.source=? AND o.received<=? AND o.measured>=?
                       AND NOT EXISTS (
                         SELECT 1 FROM observations later WHERE later.source=o.source
                         AND later.generation=o.generation AND later.identity=o.identity
                         AND later.seq>o.seq AND later.received<=?
                       ) ORDER BY o.measured LIMIT 92""",
                    (source, stamp, stamp - stamp % 86400 - 92 * 86400, stamp),
                )
            ]

    def prospective_consent(self, enabled):
        with self._transaction() as db:
            db.execute("INSERT OR REPLACE INTO prospective_consent VALUES (1,?)", (int(enabled),))

    def prospective_enabled(self):
        with self._transaction() as db:
            return prospective.active(db)

    def prospective_history(self):
        if not allows("binance-vision", Use.RESEARCH, Use.DERIVE):
            return []
        with self._transaction() as db:
            return prospective.visible(db)

    def heartbeat(self, now):
        with self._transaction() as db:
            db.execute("INSERT OR REPLACE INTO worker VALUES (1,?)", (_epoch(now),))

    def last_heartbeat(self):
        with self._transaction() as db:
            row = db.execute("SELECT seen FROM worker WHERE id=1").fetchone()
            return row["seen"] if row else None

    def status(self):
        with self._transaction() as db:
            return [dict(row) for row in db.execute("SELECT * FROM feeds ORDER BY source")]

    def inbox(self):
        if not allows("binance-vision", Use.RESEARCH, Use.DERIVE):
            return []
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT a.id,a.created,a.status,a.acknowledged,
                       CASE WHEN a.status='issued' THEN a.change END AS change,
                       CASE WHEN a.status='issued' THEN o.instrument END AS instrument,
                       CASE WHEN a.status='issued' THEN o.measured END AS measured,
                       CASE WHEN a.status='issued' THEN o.url END AS url
                       FROM alerts a JOIN observations o ON a.seq=o.seq
                       ORDER BY a.id DESC LIMIT 100"""
                )
            ]
