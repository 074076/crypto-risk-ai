"""Worker-side diagnostics based on the canonical robust score."""

from decimal import Decimal
from statistics import stdev

from cryptorisk.intelligence.indices import robust

SCHEMA = """
CREATE TABLE IF NOT EXISTS assessments (
    source TEXT PRIMARY KEY, generation INTEGER, instrument TEXT, measured REAL, received REAL,
    completed REAL, change TEXT, score TEXT, elapsed REAL, volume TEXT, volatility TEXT
);
"""


def price_diagnostic(rows, step):
    if (
        len(rows) != 92
        or any(b["measured"] - a["measured"] != step for a, b in zip(rows, rows[1:], strict=False))
        or any(row["value"] is None or Decimal(str(row["value"])) <= 0 for row in rows)
    ):
        return None
    values = [Decimal(str(row["value"])) for row in rows]
    returns = tuple(b / a - 1 for a, b in zip(values, values[1:], strict=False))
    score = robust(returns[:-1], returns[-1])
    return (returns[-1], score) if score is not None else None


def recalculate(db, lease, now):
    from time import perf_counter

    start = perf_counter()
    minute = lease.source.startswith("live-")
    kind = "Completed intraday spot close" if minute else "Completed spot close"
    rows = list(
        reversed(
            db.execute(
                """SELECT * FROM observations o WHERE source=? AND generation=? AND kind=?
           AND NOT EXISTS (SELECT 1 FROM observations head WHERE head.source=o.source
           AND head.generation=o.generation AND head.identity=o.identity AND head.seq>o.seq)
           ORDER BY measured DESC LIMIT 92""",
                (lease.source, lease.generation, kind),
            ).fetchall()
        )
    )
    if not rows:
        return
    latest = rows[-1]
    step = 60 if minute else 86400
    result = price_diagnostic(rows, step)
    change, score = result or (None, None)
    if change is None and len(rows) >= 2 and latest["measured"] - rows[-2]["measured"] == step:
        if latest["value"] and rows[-2]["value"] and Decimal(rows[-2]["value"]) > 0:
            change = Decimal(latest["value"]) / Decimal(rows[-2]["value"]) - 1
    volatility = None
    if result is not None:
        prices = [Decimal(row["value"]) for row in rows[-91:]]
        volatility = stdev(b / a - 1 for a, b in zip(prices, prices[1:], strict=False))
    volume = (
        db.execute(
            """SELECT value FROM observations WHERE source=? AND generation=?
           AND kind='Intraday base volume' AND measured=? ORDER BY seq DESC LIMIT 1""",
            (lease.source, lease.generation, latest["measured"]),
        ).fetchone()
        if minute
        else None
    )
    db.execute(
        "INSERT OR REPLACE INTO assessments VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            lease.source,
            lease.generation,
            latest["instrument"],
            latest["measured"],
            latest["received"],
            now.timestamp(),
            str(change) if change is not None else None,
            str(score) if score is not None else None,
            perf_counter() - start,
            volume["value"] if volume else None,
            str(volatility) if volatility is not None else None,
        ),
    )
