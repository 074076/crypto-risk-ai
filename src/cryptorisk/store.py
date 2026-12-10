"""Single-process DuckDB persistence and point-in-time candle reads."""

import shutil
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import RLock
from uuid import uuid4

import duckdb

from cryptorisk.models import Candle, Dataset, MarketWindow, Origin, Receipt, Revision

MIGRATIONS = (
    """
    CREATE TABLE environment (origin VARCHAR NOT NULL);
    CREATE TABLE datasets (id VARCHAR PRIMARY KEY, identity JSON NOT NULL);
    CREATE TABLE schema_contracts (
        dataset_id VARCHAR NOT NULL REFERENCES datasets(id),
        version INTEGER NOT NULL,
        contract JSON NOT NULL,
        PRIMARY KEY (dataset_id, version)
    );
    CREATE TABLE receipts (
        id VARCHAR PRIMARY KEY,
        dataset_id VARCHAR NOT NULL REFERENCES datasets(id),
        request_hash VARCHAR NOT NULL,
        window_start TIMESTAMPTZ NOT NULL,
        window_end TIMESTAMPTZ NOT NULL,
        retrieved_at TIMESTAMPTZ NOT NULL,
        recorded_at TIMESTAMPTZ NOT NULL,
        error VARCHAR,
        payload JSON NOT NULL
    );
    CREATE TABLE observations (
        dataset_id VARCHAR NOT NULL REFERENCES datasets(id),
        starts_at TIMESTAMPTZ NOT NULL,
        PRIMARY KEY (dataset_id, starts_at)
    );
    CREATE TABLE events (
        id VARCHAR PRIMARY KEY,
        dataset_id VARCHAR NOT NULL,
        starts_at TIMESTAMPTZ NOT NULL,
        receipt_id VARCHAR NOT NULL REFERENCES receipts(id),
        schema_version INTEGER NOT NULL,
        source_event VARCHAR,
        source_sequence BIGINT,
        available_at TIMESTAMPTZ NOT NULL,
        content_hash VARCHAR NOT NULL,
        payload JSON NOT NULL,
        UNIQUE (dataset_id, starts_at, source_event),
        FOREIGN KEY (dataset_id, starts_at) REFERENCES observations(dataset_id, starts_at),
        FOREIGN KEY (dataset_id, schema_version) REFERENCES schema_contracts(dataset_id, version)
    );
    CREATE TABLE receipt_events (
        receipt_id VARCHAR NOT NULL REFERENCES receipts(id),
        event_id VARCHAR NOT NULL REFERENCES events(id),
        PRIMARY KEY (receipt_id, event_id)
    );
    """,
)


class StoreConflict(ValueError):
    """An ingestion event conflicts with an existing identity or time ordering."""


@dataclass(frozen=True)
class HistoricalEvent:
    event_id: str
    revision: Revision
    receipt: Receipt
    schema_version: int
    content_hash: str


@dataclass(frozen=True)
class MarketSnapshot:
    candles: tuple[Candle, ...]
    missing: tuple[datetime, ...]
    events: tuple[HistoricalEvent, ...]
    latest_attempt: Receipt | None
    last_success: Receipt | None


class MarketStore:
    def __init__(self, path: Path, origin: Origin):
        self.path = path
        self.origin = origin
        self._lock = RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = self._connect()
        try:
            self._migrate()
        except Exception:
            self._db.close()
            raise

    def _connect(self):
        connection = duckdb.connect(str(self.path), config={"enable_external_access": "false"})
        try:
            connection.execute("SET TimeZone = 'UTC'")
        except Exception:
            connection.close()
            raise
        return connection

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        with self._lock:
            self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with self._lock:
            self._db.begin()
            try:
                yield
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise

    def _migrate(self):
        with self._transaction():
            self._db.execute("CREATE TABLE IF NOT EXISTS migrations (version INTEGER PRIMARY KEY)")
            versions = {
                row[0] for row in self._db.execute("SELECT version FROM migrations").fetchall()
            }
            if not versions.issubset(range(1, len(MIGRATIONS) + 1)):
                raise StoreConflict("Database was created with an unsupported schema")
            if versions != set(range(1, len(versions) + 1)):
                raise StoreConflict("Database migration history is incomplete")
            for version in range(len(versions) + 1, len(MIGRATIONS) + 1):
                self._db.execute(MIGRATIONS[version - 1])
                self._db.execute("INSERT INTO migrations VALUES (?)", [version])
                if version == 1:
                    self._db.execute("INSERT INTO environment VALUES (?)", [self.origin.value])
            identity = self._db.execute("SELECT origin FROM environment").fetchall()
            if identity != [(self.origin.value,)]:
                raise StoreConflict("Database origin does not match the configured mode")

    def ingest(
        self, dataset: Dataset, receipt: Receipt, revisions: Iterable[Revision] = ()
    ) -> None:
        self._check_origin(dataset)
        starts = set(receipt.window.starts(dataset.interval_seconds))
        batch = sorted(revisions, key=lambda item: item.start)
        if len(batch) != len({item.start for item in batch}):
            raise StoreConflict("A receipt cannot contain conflicting events for an observation")
        if (receipt.error or set(receipt.quarantined)) and any(
            receipt.error or item.start in receipt.quarantined for item in batch
        ):
            raise StoreConflict("Failed or quarantined input cannot write observations")
        request_hash = sha256(receipt.model_dump_json().encode())
        for revision in batch:
            if revision.start not in starts:
                raise StoreConflict("Observation is outside the receipt window")
            if not (
                revision.start + timedelta(seconds=dataset.interval_seconds)
                <= revision.available_at
                <= receipt.retrieved_at
            ):
                raise StoreConflict("Observation is unclosed or its availability exceeds retrieval")
            if (
                revision.availability_basis == "first_observed"
                and revision.available_at != receipt.retrieved_at
            ):
                raise StoreConflict("Unversioned observations become available at retrieval")
            request_hash.update(revision.model_dump_json().encode())
        request_hash.update(dataset.model_dump_json().encode())

        with self._transaction():
            self._register(dataset)
            previous = self._db.execute(
                "SELECT request_hash FROM receipts WHERE id = ?", [receipt.receipt_id]
            ).fetchone()
            if previous:
                if previous[0] != request_hash.hexdigest():
                    raise StoreConflict("Receipt identity was reused with different content")
                return
            self._db.execute(
                "INSERT INTO receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    receipt.receipt_id,
                    dataset.dataset_id,
                    request_hash.hexdigest(),
                    receipt.window.start,
                    receipt.window.end,
                    receipt.retrieved_at,
                    receipt.recorded_at,
                    receipt.error,
                    receipt.model_dump_json(),
                ],
            )
            for revision in batch:
                event_id = self._append_event(dataset, receipt, revision)
                self._db.execute(
                    "INSERT INTO receipt_events VALUES (?, ?)", [receipt.receipt_id, event_id]
                )

    def _check_origin(self, dataset: Dataset):
        if dataset.origin != self.origin:
            raise StoreConflict("Synthetic and observed datasets require distinct databases")

    def _register(self, dataset: Dataset):
        identity = dataset.model_dump_json(exclude={"schema_version"})
        self._db.execute(
            "INSERT INTO datasets VALUES (?, ?) ON CONFLICT DO NOTHING",
            [dataset.dataset_id, identity],
        )
        stored = self._db.execute(
            "SELECT identity FROM datasets WHERE id = ?", [dataset.dataset_id]
        ).fetchone()
        if stored != (identity,):
            raise StoreConflict("Dataset identity changed without a new dataset ID")
        self._db.execute(
            "INSERT INTO schema_contracts VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            [dataset.dataset_id, dataset.schema_version, dataset.model_dump_json()],
        )

    def _append_event(self, dataset: Dataset, receipt: Receipt, event: Revision) -> str:
        key = [dataset.dataset_id, event.start]
        content_hash = event.fingerprint(dataset.schema_version)
        previous = self._db.execute(
            """
            SELECT id, payload, content_hash FROM events
            WHERE dataset_id = ? AND starts_at = ?
            ORDER BY available_at DESC, source_sequence DESC NULLS LAST LIMIT 1
            """,
            key,
        ).fetchone()
        if previous:
            latest = Revision.model_validate_json(previous[1])
            if latest.availability_basis != event.availability_basis:
                raise StoreConflict("Source cannot mix event ordering policies for an observation")
        if event.source_event:
            matching = self._db.execute(
                "SELECT id, payload, content_hash FROM events WHERE dataset_id = ? "
                "AND starts_at = ? AND source_event = ?",
                [*key, event.source_event],
            ).fetchone()
            if matching:
                if (
                    matching[2] != content_hash
                    or Revision.model_validate_json(matching[1]) != event
                ):
                    raise StoreConflict("Source event identity was reused with different content")
                return matching[0]
            at_same_time = self._db.execute(
                "SELECT source_sequence FROM events WHERE dataset_id = ? "
                "AND starts_at = ? AND available_at = ?",
                [*key, event.available_at],
            ).fetchall()
            if any(
                sequence is None or event.source_sequence in (None, sequence)
                for (sequence,) in at_same_time
            ):
                raise StoreConflict("Authoritative event ordering is ambiguous")
        elif previous:
            if event.available_at < latest.available_at:
                raise StoreConflict("Unversioned receipt is older than accepted state")
            if content_hash == previous[2]:
                return previous[0]
            if event.available_at == latest.available_at:
                raise StoreConflict("Conflicting unversioned values share the same retrieval time")

        self._db.execute("INSERT INTO observations VALUES (?, ?) ON CONFLICT DO NOTHING", key)
        event_id = uuid4().hex
        self._db.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                event_id,
                *key,
                receipt.receipt_id,
                dataset.schema_version,
                event.source_event,
                event.source_sequence,
                event.available_at,
                content_hash,
                event.model_dump_json(),
            ],
        )
        return event_id

    def snapshot(
        self,
        dataset: Dataset,
        window: MarketWindow,
        information_cutoff: datetime,
        recorded_cutoff: datetime,
    ) -> MarketSnapshot:
        self._check_origin(dataset)
        if information_cutoff.utcoffset() is None or recorded_cutoff.utcoffset() is None:
            raise ValueError("Point-in-time queries require timezone-aware cutoffs")
        expected = set(window.starts(dataset.interval_seconds))
        with self._lock:
            rows = self._db.execute(
                """
                SELECT e.id, e.payload, r.payload, e.schema_version, e.content_hash
                FROM events e JOIN receipts r ON e.receipt_id = r.id
                WHERE e.dataset_id = ? AND e.starts_at >= ? AND e.starts_at < ?
                AND e.available_at <= ? AND r.recorded_at <= ?
                QUALIFY row_number() OVER (
                    PARTITION BY e.starts_at
                    ORDER BY e.available_at DESC, e.source_sequence DESC NULLS LAST
                ) = 1 ORDER BY e.starts_at
                """,
                [dataset.dataset_id, window.start, window.end, information_cutoff, recorded_cutoff],
            ).fetchall()
            attempts = self._db.execute(
                """
                SELECT payload FROM receipts
                WHERE dataset_id = ? AND window_start < ? AND window_end > ?
                AND retrieved_at <= ? AND recorded_at <= ?
                QUALIFY row_number() OVER (
                    PARTITION BY error IS NULL ORDER BY retrieved_at DESC, recorded_at DESC, id DESC
                ) = 1 ORDER BY retrieved_at DESC, recorded_at DESC, id DESC
                """,
                [dataset.dataset_id, window.end, window.start, information_cutoff, recorded_cutoff],
            ).fetchall()
        receipts = [Receipt.model_validate_json(row[0]) for row in attempts]
        events = tuple(
            HistoricalEvent(
                event_id,
                Revision.model_validate_json(event),
                Receipt.model_validate_json(receipt),
                version,
                hash_value,
            )
            for event_id, event, receipt, version, hash_value in rows
        )
        candles = tuple(item.revision.candle for item in events if item.revision.candle is not None)
        return MarketSnapshot(
            candles,
            tuple(sorted(expected - {candle.start for candle in candles})),
            events,
            receipts[0] if receipts else None,
            next((receipt for receipt in receipts if receipt.error is None), None),
        )

    def backup(self, destination: Path) -> None:
        with self._lock:
            self._db.execute("CHECKPOINT")
            # DuckDB can exclusively open the source file on Windows.
            self._db.close()
            try:
                _copy_new(self.path, destination)
            finally:
                self._db = self._connect()


def restore_backup(backup: Path, destination: Path, origin: Origin) -> None:
    """Validate and copy a checkpointed backup into a new path, with the application stopped."""
    if not backup.is_file() or backup.with_suffix(backup.suffix + ".wal").exists():
        raise StoreConflict("Require a checkpointed backup file without a write-ahead log")
    with duckdb.connect(
        str(backup), read_only=True, config={"enable_external_access": "false"}
    ) as db:
        if db.execute("SELECT origin FROM environment").fetchall() != [(origin.value,)]:
            raise StoreConflict("Backup origin does not match the requested store")
        versions = db.execute("SELECT version FROM migrations ORDER BY version").fetchall()
        if versions != [(number,) for number in range(1, len(MIGRATIONS) + 1)]:
            raise StoreConflict("Backup schema is unsupported")
        db.execute("SELECT count(*) FROM events").fetchone()
    if destination.with_suffix(destination.suffix + ".wal").exists():
        raise StoreConflict("Destination has an existing DuckDB write-ahead log")
    _copy_new(backup, destination)


def _copy_new(source: Path, destination: Path) -> None:
    with source.open("rb") as existing, destination.open("xb") as target:
        try:
            shutil.copyfileobj(existing, target)
        except BaseException:
            target.close()
            destination.unlink()
            raise


def utc_now() -> datetime:
    return datetime.now(UTC)
