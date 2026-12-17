"""Immutable abstentions and separate native-instrument reference outcomes."""

from datetime import UTC, datetime
from decimal import Decimal

from cryptorisk.intelligence.universe import Witness
from cryptorisk.predictive.history import HORIZONS, Price, label

PROTOCOL = "continuous-binance-spot-abstention-v1"
FEE_BPS = Decimal(20)
DAY_SECONDS = 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS prospective_consent (
    id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prospective_decisions (
    source TEXT NOT NULL, generation INTEGER NOT NULL, anchor REAL NOT NULL,
    horizon INTEGER NOT NULL, recorded REAL NOT NULL, input_seq INTEGER NOT NULL,
    PRIMARY KEY(source,generation,anchor,horizon)
);
CREATE TABLE IF NOT EXISTS prospective_outcomes (
    source TEXT NOT NULL, generation INTEGER NOT NULL, anchor REAL NOT NULL,
    horizon INTEGER NOT NULL, recorded REAL NOT NULL,
    gross TEXT NOT NULL, net TEXT NOT NULL, drawdown TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY(source,generation,anchor,horizon)
);
CREATE TRIGGER IF NOT EXISTS prospective_decisions_update BEFORE UPDATE ON prospective_decisions
BEGIN SELECT RAISE(ABORT,'immutable decision'); END;
CREATE TRIGGER IF NOT EXISTS prospective_decisions_delete BEFORE DELETE ON prospective_decisions
BEGIN SELECT RAISE(ABORT,'immutable decision'); END;
CREATE TRIGGER IF NOT EXISTS prospective_outcomes_update BEFORE UPDATE ON prospective_outcomes
BEGIN SELECT RAISE(ABORT,'immutable outcome'); END;
CREATE TRIGGER IF NOT EXISTS prospective_outcomes_delete BEFORE DELETE ON prospective_outcomes
BEGIN SELECT RAISE(ABORT,'immutable outcome'); END;
"""


def _stamp(epoch):
    return datetime.fromtimestamp(epoch, UTC)


def active(db):
    row = db.execute("SELECT enabled FROM prospective_consent WHERE id=1").fetchone()
    return row is not None and bool(row["enabled"])


def advance(db, lease, now):
    """Act only on the authorized lane and preserve actual decision and settlement clocks."""
    if not lease.source.startswith("spot-") or not active(db):
        return
    epoch = now.timestamp()
    anchor = epoch - epoch % DAY_SECONDS
    instrument = "Binance Spot " + lease.source.removeprefix("spot-") + "/USDT"

    def prices_between(start, stop):
        rows = db.execute(
            """SELECT * FROM observations o WHERE source=? AND generation=?
               AND kind='Completed spot close' AND instrument=?
               AND measured BETWEEN ? AND ? AND received<=?
               AND NOT EXISTS (
                 SELECT 1 FROM observations later WHERE later.source=o.source
                 AND later.generation=o.generation AND later.identity=o.identity AND later.seq>o.seq
                 AND later.received<=?
               ) ORDER BY o.measured""",
            (lease.source, lease.generation, instrument, start, stop, epoch, epoch),
        )
        prices, seqs = {}, {}
        for row in rows:
            measured, received = _stamp(row["measured"]), _stamp(row["received"])
            prices[measured] = Price(
                measured,
                Decimal(row["value"]),
                Witness(
                    instrument,
                    row["url"],
                    row["revision"],
                    measured,
                    received,
                    None,
                    "Binance archived Spot local research",
                    PROTOCOL,
                    row["digest"],
                ),
            )
            seqs[measured] = row["seq"]
        return prices, seqs

    prices, seqs = prices_between(epoch - 52 * 3600, epoch)
    if prices and db.execute("SELECT count(*) FROM prospective_decisions").fetchone()[
        0
    ] < 100_000 - len(HORIZONS):
        latest = max(prices)
        db.executemany(
            "INSERT OR IGNORE INTO prospective_decisions VALUES (?,?,?,?,?,?)",
            (
                (lease.source, lease.generation, anchor, horizon, epoch, seqs[latest])
                for horizon in HORIZONS
            ),
        )
    pending = db.execute(
        """SELECT d.anchor,d.horizon FROM prospective_decisions d
           LEFT JOIN prospective_outcomes o USING(source,generation,anchor,horizon)
           WHERE d.source=? AND d.generation=? AND o.anchor IS NULL
           AND d.anchor+(d.horizon+1)*86400<=?
           AND (SELECT count(DISTINCT measured) FROM observations p
                WHERE p.source=d.source AND p.generation=d.generation
                AND p.instrument=? AND p.kind='Completed spot close' AND p.received<=?
                AND p.measured BETWEEN d.anchor+86400 AND d.anchor+(d.horizon+1)*86400
                AND p.measured % 86400=0) = d.horizon+1
           ORDER BY d.anchor,d.horizon LIMIT 24""",
        (lease.source, lease.generation, epoch, instrument, epoch),
    ).fetchall()
    for decision in pending:
        start = decision["anchor"] + DAY_SECONDS
        prices, _ = prices_between(start, start + decision["horizon"] * DAY_SECONDS)
        outcome = label(prices, _stamp(decision["anchor"]), decision["horizon"], FEE_BPS, now)
        if outcome is not None:
            db.execute(
                "INSERT INTO prospective_outcomes VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    lease.source,
                    lease.generation,
                    decision["anchor"],
                    decision["horizon"],
                    epoch,
                    str(outcome.gross),
                    str(outcome.net),
                    str(outcome.drawdown),
                    ",".join(outcome.revisions),
                ),
            )


def older_pending_marks(db, source, generation, now):
    if not active(db):
        return ()
    epoch = now.timestamp()
    older = epoch - 94 * DAY_SECONDS
    return tuple(
        _stamp(mark)
        for (mark,) in db.execute(
            """WITH RECURSIVE pending (first, last) AS (
                SELECT d.anchor+86400, min(max(d.anchor+(d.horizon+1)*86400), ?)
                FROM prospective_decisions d LEFT JOIN prospective_outcomes o
                USING(source,generation,anchor,horizon)
                WHERE d.source=? AND d.generation=? AND o.anchor IS NULL
                AND d.anchor+86400<=? GROUP BY d.anchor
                ORDER BY d.anchor DESC LIMIT 32
            ), grid(mark,last) AS (
                SELECT first,last FROM pending UNION ALL
                SELECT mark+86400,last FROM grid WHERE mark+86400<=last
            )
            SELECT DISTINCT mark FROM grid WHERE NOT EXISTS (
                SELECT 1 FROM observations p WHERE p.source=? AND p.generation=?
                  AND kind='Completed spot close' AND p.measured=grid.mark
            ) ORDER BY mark LIMIT 32""",
            (
                int(older // DAY_SECONDS) * DAY_SECONDS,
                source,
                generation,
                older,
                source,
                generation,
            ),
        )
    )


def visible(db):
    return [
        dict(row)
        for row in db.execute(
            """SELECT d.source,d.horizon,d.recorded,o.gross,o.net,o.drawdown,
               o.recorded AS outcome_recorded FROM prospective_decisions d
               JOIN feeds f ON f.source=d.source AND f.enabled=1 AND f.generation=d.generation
               LEFT JOIN prospective_outcomes o USING(source,generation,anchor,horizon)
               ORDER BY d.recorded DESC,d.source,d.horizon LIMIT 100"""
        )
    ]
