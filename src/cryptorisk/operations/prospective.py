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
    rows = db.execute(
        """SELECT * FROM observations o WHERE source=? AND generation=?
           AND kind='Completed spot close' AND measured>=? AND received<=?
           AND NOT EXISTS (
             SELECT 1 FROM observations later WHERE later.source=o.source
             AND later.generation=o.generation AND later.identity=o.identity AND later.seq>o.seq
             AND later.received<=?
           ) ORDER BY o.measured""",
        (lease.source, lease.generation, anchor - 95 * DAY_SECONDS, epoch, epoch),
    ).fetchall()
    instrument = "Binance Spot " + lease.source.removeprefix("spot-") + "/USDT"
    prices = {}
    seqs = {}
    for row in rows:
        if row["instrument"] != instrument:
            continue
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
    if not prices:
        return
    latest = max(prices)
    if epoch - latest.timestamp() <= 52 * 3600 and db.execute(
        "SELECT count(*) FROM prospective_decisions"
    ).fetchone()[0] < 100_000 - len(HORIZONS):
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
           AND d.anchor+(d.horizon+1)*86400<=? AND d.anchor>=?
           ORDER BY d.anchor,d.horizon""",
        (lease.source, lease.generation, epoch, anchor - 96 * DAY_SECONDS),
    ).fetchall()
    for decision in pending:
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
