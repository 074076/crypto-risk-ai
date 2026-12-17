"""Restart-safe collection checkpoints, revision history and local alert inbox."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from cryptorisk.predictive.source_permissions import Use, allows

from . import analytics, prospective

ALERT_INTERVALS = {
    "Completed spot close": (86400, 52 * 3600),
    "Completed intraday spot close": (60, 180),
    "Fear and Greed": (86400, 36 * 3600),
}
ASSETS = ("BTC", "ETH", "SOL")
SOURCES = {
    "sentiment": ("alternative-me", 6 * 3600, 36 * 3600),
    **{f"spot-{asset}": ("binance-vision", 4 * 3600, 72 * 3600) for asset in ASSETS},
    **{f"live-spot-{asset}": ("binance-vision", 60, 180) for asset in ASSETS},
    "fed-monetary": ("federal-reserve-board", 120, 900),
    "bls-bulletin": ("bureau-labor-statistics", 900, 3600),
    "solana-publications": ("solana-releases", 1800, 24 * 3600),
}
ALERT_TABLE = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, seq INTEGER NOT NULL,
    created REAL NOT NULL, change REAL, status TEXT NOT NULL,
    acknowledged REAL, previous_seq INTEGER NOT NULL, UNIQUE(seq,previous_seq)
);
"""
SCHEMA = (
    ALERT_TABLE
    + """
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
CREATE TABLE IF NOT EXISTS timings (
    source TEXT, generation INTEGER, lease INTEGER, due REAL, started REAL,
    first_received REAL, last_received REAL, verified REAL, completed REAL,
    observations INTEGER, PRIMARY KEY(source,generation,lease)
);
CREATE INDEX IF NOT EXISTS timing_completed ON timings(completed);
CREATE TABLE IF NOT EXISTS unavailable_partitions (
    source TEXT, generation INTEGER, url TEXT, retry REAL,
    PRIMARY KEY(source,generation,url)
);
CREATE INDEX IF NOT EXISTS observation_measure ON observations(source,generation,kind,instrument,measured);
CREATE INDEX IF NOT EXISTS alerts_created ON alerts(created);
"""
)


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
    due: float = 0


class Store:
    def __init__(self, directory: Path, *, evidence_limit: int = 100_000):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "continuous-research-v1.sqlite3"
        self.evidence_limit = evidence_limit
        with self._transaction() as db:
            db.executescript(SCHEMA + prospective.SCHEMA + analytics.SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            if "volatility" not in {
                row["name"] for row in db.execute("PRAGMA table_info(assessments)")
            }:
                db.execute("ALTER TABLE assessments ADD COLUMN volatility TEXT")
            definition = db.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='alerts'"
            ).fetchone()[0]
            if "seq INTEGER NOT NULL UNIQUE" in definition or "change REAL NOT NULL" in definition:
                db.execute("ALTER TABLE alerts RENAME TO legacy_alerts")
                db.execute("DROP INDEX alerts_created")
                db.execute(ALERT_TABLE)
                db.execute("INSERT INTO alerts SELECT * FROM legacy_alerts")
                db.execute("DROP TABLE legacy_alerts")
                db.execute("CREATE INDEX alerts_created ON alerts(created)")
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
            return Lease(source, row["generation"], number, row["due"])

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

    def commit(self, lease, observations, now, elapsed, *, started=None):
        write_started = perf_counter()
        epoch = _epoch(now)
        if len(observations) > 512 or any(_epoch(item.received) > epoch for item in observations):
            raise ValueError("Collection exceeded its batch budget or receipt boundary")
        with self._transaction() as db:
            if self._active(db, lease) is None or not allows(
                SOURCES[lease.source][0], Use.STORE, Use.RETAIN, Use.RESEARCH, Use.DERIVE
            ):
                return 0
            count = 0
            affected = set()
            if lease.source.startswith("live-spot-"):
                self._expire_intraday(db, epoch)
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
                inserted = db.execute(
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
                )
                if head is not None:
                    db.execute(
                        """UPDATE alerts SET status='withdrawn: observation revised'
                           WHERE status='issued' AND (seq=? OR previous_seq=?)""",
                        (head["seq"], head["seq"]),
                    )
                if lease.source in {"fed-monetary", "bls-bulletin"}:
                    self._publication_alert(db, lease, item, inserted.lastrowid, now)
                if item.kind in ALERT_INTERVALS:
                    stamp = _epoch(item.measured)
                    affected.add((item.kind, item.instrument, stamp))
                    affected.add(
                        (item.kind, item.instrument, stamp + ALERT_INTERVALS[item.kind][0])
                    )
                count += 1
            for kind, instrument, stamp in sorted(affected, key=lambda row: -row[2]):
                self._alert(db, lease, kind, instrument, stamp, now)
            if any(kind.startswith("Completed ") for kind, _, _ in affected):
                analytics.recalculate(db, lease, now)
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
            if started is not None:
                receipts = [_epoch(item.received) for item in observations]
                db.execute("DELETE FROM timings WHERE completed<?", (epoch - 7 * 86400,))
                db.execute(
                    "INSERT INTO timings VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        lease.source,
                        lease.generation,
                        lease.revision,
                        lease.due or None,
                        _epoch(started),
                        min(receipts, default=None),
                        max(receipts, default=None),
                        epoch,
                        epoch + perf_counter() - write_started,
                        count,
                    ),
                )
            return count

    @staticmethod
    def _alert(db, lease, kind, instrument, measured, now):
        step, freshness = ALERT_INTERVALS[kind]
        epoch = _epoch(now)
        if not 0 <= epoch - measured <= freshness:
            return
        rule = db.execute("SELECT * FROM rules WHERE instrument=?", (instrument,)).fetchone()
        if rule is None:
            return
        hour = now.astimezone(UTC).hour
        start, end = rule["quiet_start"], rule["quiet_end"]
        quiet = start <= hour < end if start <= end else hour >= start or hour < end
        if quiet:
            return

        def close(stamp):
            return db.execute(
                """SELECT seq,value FROM observations WHERE source=? AND generation=?
                   AND kind=? AND instrument=? AND measured=? ORDER BY seq DESC LIMIT 1""",
                (lease.source, lease.generation, kind, instrument, stamp),
            ).fetchone()

        current, previous = close(measured), close(measured - step)
        if not current or not previous or not current["value"] or not previous["value"]:
            return
        before, after = Decimal(previous["value"]), Decimal(current["value"])
        if kind == "Fear and Greed":
            if not (0 <= before <= 100 and 0 <= after <= 100):
                return
            change = after - before
        else:
            if before <= 0 or after <= 0:
                return
            change = (after / before - 1) * 100
        if abs(change) < Decimal(str(rule["threshold"])):
            return
        delivered = db.execute(
            """SELECT o.source,o.generation,o.kind,o.instrument,o.measured
               FROM alerts a JOIN observations o ON o.seq=a.seq WHERE a.created>?
               GROUP BY o.source,o.generation,o.kind,o.instrument,o.measured""",
            (epoch - 86400,),
        ).fetchall()
        key = (lease.source, lease.generation, kind, instrument, measured)
        if len(delivered) < 12 or key in {tuple(row) for row in delivered}:
            db.execute(
                """INSERT OR IGNORE INTO alerts(seq,created,change,status,previous_seq)
                   VALUES (?,?,?,'issued',?)""",
                (current["seq"], epoch, float(change), previous["seq"]),
            )

    def unavailable_partitions(self, source, generation, now):
        with self._transaction() as db:
            return {
                row["url"]
                for row in db.execute(
                    """SELECT url FROM unavailable_partitions
                       WHERE source=? AND generation=? AND retry>?""",
                    (source, generation, _epoch(now)),
                )
            }

    def record_missing_partition(self, source, generation, url, now):
        with self._transaction() as db:
            db.execute("DELETE FROM unavailable_partitions WHERE retry<=?", (_epoch(now),))
            db.execute(
                "INSERT OR REPLACE INTO unavailable_partitions VALUES (?,?,?,?)",
                (source, generation, url, _epoch(now + timedelta(days=1))),
            )

    @staticmethod
    def _publication_alert(db, lease, item, seq, now):
        if item.published is None or not 0 <= (now - item.published).total_seconds() <= 86400:
            return
        rule = db.execute("SELECT * FROM rules WHERE instrument=?", (lease.source,)).fetchone()
        if not rule:
            return
        hour, start, end = now.astimezone(UTC).hour, rule["quiet_start"], rule["quiet_end"]
        if start <= hour < end if start <= end else hour >= start or hour < end:
            return
        if (
            db.execute(
                "SELECT count(*) FROM alerts WHERE created>?", (_epoch(now) - 86400,)
            ).fetchone()[0]
            < 12
        ):
            db.execute(
                """INSERT OR IGNORE INTO alerts(seq,created,change,status,previous_seq)
                   VALUES (?,?,NULL,'issued',?)""",
                (seq, _epoch(now), seq),
            )

    def publication_rule(self, source, enabled, quiet_start=0, quiet_end=0):
        if source not in {"fed-monetary", "bls-bulletin"} or not all(
            type(hour) is int and 0 <= hour < 24 for hour in (quiet_start, quiet_end)
        ):
            raise ValueError("Invalid publication alert source or UTC quiet hours")
        with self._transaction() as db:
            if enabled:
                db.execute(
                    "INSERT OR REPLACE INTO rules VALUES (?,0,?,?)",
                    (source, quiet_start, quiet_end),
                )
            else:
                db.execute("DELETE FROM rules WHERE instrument=?", (source,))

    def alert_rule(self, asset, threshold, quiet_start=0, quiet_end=0, *, intraday=False):
        if (
            asset not in ASSETS
            or not 0.1 <= threshold <= 100
            or any(type(hour) is not int or not 0 <= hour < 24 for hour in (quiet_start, quiet_end))
        ):
            raise ValueError("Invalid close-to-close alert rule")
        with self._transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO rules VALUES (?,?,?,?)",
                (
                    f"Binance Spot {asset}/USDT" + (" · 1m" if intraday else ""),
                    threshold,
                    quiet_start,
                    quiet_end,
                ),
            )

    def remove_rule(self, asset, *, intraday=False):
        if asset not in ASSETS:
            raise ValueError("Unknown alert asset")
        with self._transaction() as db:
            db.execute(
                "DELETE FROM rules WHERE instrument=?",
                (f"Binance Spot {asset}/USDT" + (" · 1m" if intraday else ""),),
            )

    def sentiment_rule(self, threshold):
        if threshold is not None and not 1 <= threshold <= 100:
            raise ValueError("Invalid sentiment threshold")
        with self._transaction() as db:
            if threshold is None:
                db.execute("DELETE FROM rules WHERE instrument='BTC-oriented market sentiment'")
            else:
                db.execute(
                    "INSERT OR REPLACE INTO rules VALUES ('BTC-oriented market sentiment',?,0,0)",
                    (threshold,),
                )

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

    def releases_at(self, cutoff, source="solana-publications"):
        """Return admitted heads at an actual receipt boundary under current permission."""
        if source not in {"solana-publications", "fed-monetary", "bls-bulletin"} or not allows(
            SOURCES[source][0], Use.RETAIN, Use.RESEARCH
        ):
            return ()
        stamp = _epoch(cutoff)
        with self._transaction() as db:
            return tuple(
                dict(row)
                for row in db.execute(
                    """SELECT o.* FROM observations o JOIN feeds f
                       ON f.source=o.source AND f.enabled=1 AND f.generation=o.generation
                       WHERE o.source=? AND o.received<=?
                       AND NOT EXISTS (
                         SELECT 1 FROM observations later WHERE later.source=o.source
                         AND later.generation=o.generation AND later.identity=o.identity
                         AND later.seq>o.seq AND later.received<=?
                       ) ORDER BY o.measured DESC LIMIT 100""",
                    (source, stamp, stamp),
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

    def minute_bars(self, asset, cutoff):
        """Return complete authorized OHLCV windows as known at the requested receipt cutoff."""
        if asset not in ASSETS or not allows("binance-vision", Use.RESEARCH, Use.DERIVE):
            return []
        stamp = _epoch(cutoff)
        fields = {
            "Intraday spot open": "open",
            "Intraday spot high": "high",
            "Intraday spot low": "low",
            "Completed intraday spot close": "close",
            "Intraday base volume": "volume",
        }
        groups = {}
        with self._transaction() as db:
            rows = db.execute(
                """SELECT o.measured,o.kind,o.value FROM observations o JOIN feeds f
                   ON f.source=o.source AND f.enabled=1 AND f.generation=o.generation
                   WHERE o.source=? AND o.received<=? AND o.measured BETWEEN ? AND ?
                   AND NOT EXISTS (
                     SELECT 1 FROM observations newer WHERE newer.source=o.source
                     AND newer.generation=o.generation AND newer.identity=o.identity
                     AND newer.received<=? AND newer.seq>o.seq
                   ) ORDER BY o.measured""",
                (f"live-spot-{asset}", stamp, stamp - 90 * 60, stamp, stamp),
            )
            for row in rows:
                field = fields.get(row["kind"])
                if field and row["value"] is not None:
                    groups.setdefault(row["measured"], {})[field] = row["value"]
        return [
            {"time": datetime.fromtimestamp(measured, UTC), **bar}
            for measured, bar in groups.items()
            if len(bar) == len(fields)
        ]

    def timings(self, limit=300):
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT t.* FROM timings t JOIN feeds f ON f.source=t.source
                       AND f.enabled=1 AND f.generation=t.generation
                       ORDER BY t.completed DESC LIMIT ?""",
                    (min(300, max(1, limit)),),
                )
                if allows(SOURCES[row["source"]][0], Use.RESEARCH, Use.DERIVE)
            ]

    def assessments(self, cutoff):
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT a.* FROM assessments a JOIN feeds f ON f.source=a.source
                       AND f.enabled=1 AND f.generation=a.generation
                       WHERE a.completed<=? ORDER BY a.source""",
                    (_epoch(cutoff),),
                )
                if allows(SOURCES[row["source"]][0], Use.RESEARCH, Use.DERIVE)
            ]

    def older_pending_marks(self, source, generation, now):
        with self._transaction() as db:
            return prospective.older_pending_marks(db, source, generation, now)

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

    @staticmethod
    def _expire_intraday(db, epoch):
        db.execute(
            """DELETE FROM alerts WHERE created<? AND seq IN
               (SELECT seq FROM observations WHERE source LIKE 'live-spot-%')""",
            (epoch - 30 * 86400,),
        )
        db.execute(
            """DELETE FROM observations WHERE source LIKE 'live-spot-%' AND measured<?
               AND seq NOT IN (SELECT seq FROM alerts UNION SELECT previous_seq FROM alerts)""",
            (epoch - 2 * 86400,),
        )

    def heartbeat(self, now):
        with self._transaction() as db:
            epoch = _epoch(now)
            prior = db.execute("SELECT seen FROM worker WHERE id=1").fetchone()
            if prior is None or int(prior["seen"] // 3600) != int(epoch // 3600):
                self._expire_intraday(db, epoch)
            db.execute("INSERT OR REPLACE INTO worker VALUES (1,?)", (epoch,))

    def last_heartbeat(self):
        with self._transaction() as db:
            row = db.execute("SELECT seen FROM worker WHERE id=1").fetchone()
            return row["seen"] if row else None

    def status(self):
        with self._transaction() as db:
            return [dict(row) for row in db.execute("SELECT * FROM feeds ORDER BY source")]

    def inbox(self):
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT a.id,a.created,a.status,a.acknowledged,
                       CASE WHEN a.status='issued' THEN a.change END AS change,
                       CASE WHEN a.status='issued' THEN o.instrument END AS instrument,
                       CASE WHEN a.status='issued' THEN o.measured END AS measured,
                       CASE WHEN a.status='issued' THEN o.url END AS url, o.kind, o.source,
                       CASE WHEN a.status='issued' THEN o.description END AS reason
                       FROM alerts a JOIN observations o ON a.seq=o.seq
                       ORDER BY a.id DESC LIMIT 100"""
                )
                if allows(SOURCES[row["source"]][0], Use.RESEARCH, Use.DERIVE)
            ]
