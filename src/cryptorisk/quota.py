"""Provider-scoped reservations shared by local processes using one data directory."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path


class ProviderQuota:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "provider-quota.sqlite3"
        data_dir.mkdir(parents=True, exist_ok=True)

    def _connect(self):
        return sqlite3.connect(self.path, timeout=2)

    def deadline(self, key: str, now: datetime) -> datetime | None:
        with closing(self._connect()) as db, db:
            self._schema(db)
            row = db.execute("SELECT next_at FROM quota WHERE provider = ?", (key,)).fetchone()
        return datetime.fromtimestamp(row[0], UTC) if row and row[0] > now.timestamp() else None

    def reserve(self, provider: str, now: datetime, cooldown: timedelta) -> datetime | None:
        """Reserve the next acquisition; return a deadline if another refresh owns the slot."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._schema(db)
            row = db.execute("SELECT next_at FROM quota WHERE provider = ?", (provider,)).fetchone()
            if row and row[0] > now.timestamp():
                return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=row[0])
            self._extend(db, provider, now + cooldown)
        return None

    def release(self, key: str, deadline: datetime):
        """Release only the exact lease held by a cancelled acquisition."""
        with closing(self._connect()) as db, db:
            self._schema(db)
            db.execute(
                "DELETE FROM quota WHERE provider = ? AND next_at = ?", (key, deadline.timestamp())
            )

    def reserve_endpoint(
        self,
        provider: str,
        endpoint: str,
        now: datetime,
        cooldown: timedelta,
        *,
        shared_spacing: timedelta = timedelta(seconds=2),
        previous_cooldown: timedelta | None = None,
    ) -> datetime | None:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._schema(db)
            lane = f"{provider}:{endpoint}"
            if previous_cooldown is not None:
                # Read (but leave intact) legacy reservations, using their original start.
                legacy = lane
                lane += ":restart-safe"
                old = db.execute(
                    "SELECT next_at FROM quota WHERE provider = ?", (legacy,)
                ).fetchone()
                if old:
                    start = datetime.fromtimestamp(old[0], UTC) - previous_cooldown
                    self._extend(db, lane, start + cooldown)
            pace = f"{provider}:request-pace"
            row = db.execute(
                "SELECT max(next_at) FROM quota WHERE provider IN (?, ?, ?)",
                (provider, lane, pace),
            ).fetchone()
            if row[0] is not None and row[0] > now.timestamp():
                return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=row[0])
            self._extend(db, lane, now + cooldown)
            self._extend(db, pace, now + shared_spacing)
        return None

    def extend(self, provider: str, deadline: datetime):
        with closing(self._connect()) as db, db:
            self._schema(db)
            self._extend(db, provider, deadline)

    @staticmethod
    def _schema(db):
        db.execute("CREATE TABLE IF NOT EXISTS quota (provider TEXT PRIMARY KEY, next_at REAL)")

    @staticmethod
    def _extend(db, provider, deadline):
        db.execute(
            """
            INSERT INTO quota VALUES (?, ?) ON CONFLICT(provider)
            DO UPDATE SET next_at = max(quota.next_at, excluded.next_at)
            """,
            (provider, deadline.timestamp()),
        )
