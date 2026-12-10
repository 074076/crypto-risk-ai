"""Single-process DuckDB persistence and point-in-time candle reads."""

import shutil
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import file_digest, sha256
from itertools import islice
from pathlib import Path
from threading import RLock
from uuid import uuid4

import duckdb

from cryptorisk.models import (
    Candle,
    Dataset,
    MarketWindow,
    Origin,
    QuarantineReason,
    Receipt,
    Revision,
)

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
    """
    CREATE TABLE snapshot_identity (id VARCHAR NOT NULL);
    CREATE TABLE receipt_commits (
        receipt_id VARCHAR PRIMARY KEY REFERENCES receipts(id),
        sequence BIGINT UNIQUE NOT NULL,
        recorded_at TIMESTAMPTZ NOT NULL,
        legacy BOOLEAN NOT NULL,
        commit_id UUID NOT NULL
    );
    CREATE TABLE observation_quarantine (
        receipt_id VARCHAR NOT NULL REFERENCES receipts(id),
        starts_at TIMESTAMPTZ NOT NULL,
        reason VARCHAR NOT NULL,
        PRIMARY KEY (receipt_id, starts_at)
    );
    """,
)


class StoreConflict(ValueError):
    """An ingestion event conflicts with an existing identity or time ordering."""


class ObservationConflict(StoreConflict):
    def __init__(self, reason: QuarantineReason):
        super().__init__(reason.value)
        self.reason = reason


class Completeness(StrEnum):
    COMPLETE = "Complete"
    PARTIAL = "Partial"
    UNAVAILABLE = "Unavailable"


class Quality(StrEnum):
    VALID = "Valid"
    DEGRADED = "Degraded"
    UNAVAILABLE = "Unavailable"


@dataclass(frozen=True)
class SnapshotToken:
    store_id: str
    sequence: int
    commit_id: str | None


@dataclass(frozen=True)
class QuarantinedObservation:
    start: datetime
    reason: QuarantineReason
    receipt: Receipt


@dataclass(frozen=True)
class HistoricalEvent:
    event_id: str
    revision: Revision
    receipt: Receipt
    schema_version: int
    content_hash: str


@dataclass(frozen=True)
class MarketSnapshot:
    dataset: Dataset
    window: MarketWindow
    token: SnapshotToken
    expected_count: int
    candles: tuple[Candle, ...]
    missing: tuple[datetime, ...]
    events: tuple[HistoricalEvent, ...]
    latest_attempt: Receipt | None
    last_success: Receipt | None
    quarantined: tuple[QuarantinedObservation, ...]
    last_confirmation: datetime | None

    @property
    def eligible_count(self) -> int:
        return len(self.candles)

    @property
    def coverage_percent(self) -> float:
        return 100 * self.eligible_count / self.expected_count

    @property
    def conflicting(self) -> tuple[QuarantinedObservation, ...]:
        return tuple(item for item in self.quarantined if item.reason != QuarantineReason.INVALID)

    @property
    def latest_market_timestamp(self) -> datetime | None:
        return self.candles[-1].start if self.candles else None

    @property
    def latest_displayed_event(self) -> HistoricalEvent | None:
        return next(
            (
                event
                for event in reversed(self.events)
                if event.revision.start == self.latest_market_timestamp and event.revision.candle
            ),
            None,
        )

    def eligible_for_observed_research(self, *, permitted: bool, minimum: int) -> bool:
        return (
            permitted
            and self.dataset.origin == Origin.OBSERVED
            and self.analytically_eligible
            and self.eligible_count >= minimum > 0
        )

    @property
    def last_successful_acquisition(self) -> datetime | None:
        return self.last_success.retrieved_at if self.last_success else None

    @property
    def completeness(self) -> Completeness:
        if not self.eligible_count:
            return Completeness.UNAVAILABLE
        return (
            Completeness.PARTIAL
            if self.eligible_count < self.expected_count
            else Completeness.COMPLETE
        )

    @property
    def quality(self) -> Quality:
        if self.quarantined or (self.latest_attempt and self.latest_attempt.error):
            return Quality.DEGRADED
        return Quality.VALID if self.eligible_count else Quality.UNAVAILABLE

    @property
    def analytically_eligible(self) -> bool:
        return self.completeness == Completeness.COMPLETE and self.quality == Quality.VALID

    def freshness(self, anchor: datetime) -> str:
        if self.latest_market_timestamp is None or self.last_confirmation is None:
            return "Unavailable"
        latest_close = self.latest_market_timestamp + timedelta(
            seconds=self.dataset.interval_seconds
        )
        if anchor - latest_close > timedelta(
            hours=30
        ) or anchor - self.last_confirmation > timedelta(hours=30):
            return "Stale"
        return "Current"


def utc_now() -> datetime:
    return datetime.now(UTC)


class MarketStore:
    def __init__(self, path: Path, origin: Origin, *, clock: Callable[[], datetime] = utc_now):
        self._clock = clock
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
                elif version == 2:
                    self._migrate_replay_metadata()
            identity = self._db.execute("SELECT origin FROM environment").fetchall()
            if identity != [(self.origin.value,)]:
                raise StoreConflict("Database origin does not match the configured mode")

    def _migrate_replay_metadata(self):
        self._db.execute("INSERT INTO snapshot_identity VALUES (?)", [uuid4().hex])
        # Legacy caller timestamps do not prove when the database accepted the receipt.
        self._db.execute(
            """
            INSERT INTO receipt_commits
            SELECT id, row_number() OVER (ORDER BY recorded_at, id),
                   greatest(?, max(retrieved_at) OVER ()), true, uuid() FROM receipts
            """,
            [self._clock()],
        )
        self._db.execute(
            """
            INSERT INTO observation_quarantine
            SELECT id, CAST(issue AS TIMESTAMPTZ), 'invalid' FROM receipts,
                 unnest(COALESCE(json_extract_string(payload, '$.quarantined[*]'), [])) AS q(issue)
            GROUP BY id, CAST(issue AS TIMESTAMPTZ)
            """
        )

    def ingest(
        self, dataset: Dataset, receipt: Receipt, revisions: Iterable[Revision] = ()
    ) -> None:
        self._check_origin(dataset)
        starts = set(receipt.window.starts(dataset.interval_seconds))
        batch = sorted(islice(revisions, len(starts) + 1), key=lambda item: item.start)
        if len(batch) > len(starts):
            raise StoreConflict("Receipt carries more observations than its grid")
        if len(batch) != len({item.start for item in batch}):
            raise StoreConflict("A receipt cannot contain conflicting events for an observation")
        quarantined = set(receipt.quarantined)
        if not quarantined <= starts:
            raise StoreConflict("Quarantined observation is outside the receipt window")
        if (receipt.error and batch) or any(item.start in quarantined for item in batch):
            raise StoreConflict("Failed or quarantined input cannot write observations")
        request_hash = sha256(receipt.model_dump_json(exclude={"recorded_at"}).encode())
        # The original schema included the caller's time in the retry digest.
        legacy_hash = sha256(receipt.model_dump_json(exclude={"conflicting"}).encode())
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
            raw = revision.model_dump_json().encode()
            request_hash.update(raw)
            legacy_hash.update(raw)
        raw = dataset.model_dump_json().encode()
        request_hash.update(raw)
        legacy_hash.update(raw)

        with self._transaction():
            self._register(dataset)
            previous = self._db.execute(
                "SELECT request_hash, legacy FROM receipts JOIN receipt_commits "
                "ON id = receipt_id WHERE id = ?",
                [receipt.receipt_id],
            ).fetchone()
            if previous:
                expected = legacy_hash if previous[1] else request_hash
                if previous[0] != expected.hexdigest():
                    raise StoreConflict("Receipt identity was reused with different content")
                return
            sequence, previous_time = self._db.execute(
                "SELECT coalesce(max(sequence), 0), max(recorded_at)::TIMESTAMP FROM receipt_commits"
            ).fetchone()
            now = self._clock()
            if now.utcoffset() is None:
                raise StoreConflict("The recording clock must be timezone aware")
            if receipt.retrieved_at > now:
                raise StoreConflict("Receipt retrieval cannot be after the recording clock")
            recorded_at = max(now, previous_time.replace(tzinfo=UTC)) if previous_time else now
            stored_receipt = receipt.model_copy(update={"recorded_at": recorded_at})
            self._db.execute(
                "INSERT INTO receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    receipt.receipt_id,
                    dataset.dataset_id,
                    request_hash.hexdigest(),
                    receipt.window.start,
                    receipt.window.end,
                    receipt.retrieved_at,
                    recorded_at,
                    receipt.error,
                    stored_receipt.model_dump_json(),
                ],
            )
            self._db.execute(
                "INSERT INTO receipt_commits VALUES (?, ?, ?, false, uuid())",
                [receipt.receipt_id, sequence + 1, recorded_at],
            )
            conflicts = set(receipt.conflicting)
            issues = {
                start: QuarantineReason.CONFLICT if start in conflicts else QuarantineReason.INVALID
                for start in quarantined
            }
            for revision in batch:
                try:
                    event_id = self._append_event(dataset, receipt, revision)
                except ObservationConflict as exc:
                    issues[revision.start] = exc.reason
                    continue
                if event_id:
                    self._db.execute(
                        "INSERT INTO receipt_events VALUES (?, ?)", [receipt.receipt_id, event_id]
                    )
            if issues:
                self._db.executemany(
                    "INSERT INTO observation_quarantine VALUES (?, ?, ?)",
                    [(receipt.receipt_id, start, reason) for start, reason in issues.items()],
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

    def _verify_dataset(self, dataset: Dataset) -> None:
        stored = self._db.execute(
            "SELECT identity FROM datasets WHERE id = ?", [dataset.dataset_id]
        ).fetchone()
        if stored is None:
            return
        if stored != (dataset.model_dump_json(exclude={"schema_version"}),):
            raise StoreConflict("Requested dataset identity does not match the registered dataset")
        contract = self._db.execute(
            "SELECT contract FROM schema_contracts WHERE dataset_id = ? AND version = ?",
            [dataset.dataset_id, dataset.schema_version],
        ).fetchone()
        if contract != (dataset.model_dump_json(),):
            raise StoreConflict("Requested schema is not registered for this dataset")

    def acquisition(self, receipt_id: str):
        with self._lock:
            recorded = self._db.execute(
                "SELECT payload, c.recorded_at::TIMESTAMP FROM receipts r "
                "JOIN receipt_commits c ON r.id = c.receipt_id WHERE r.id = ?",
                [receipt_id],
            ).fetchone()
            if recorded is None:
                raise StoreConflict("No committed receipt for this acquisition")
            rows = self._db.execute(
                """
                SELECT e.starts_at::TIMESTAMP, e.receipt_id = ?
                FROM receipt_events l JOIN events e ON l.event_id = e.id
                WHERE l.receipt_id = ? AND json_type(e.payload, '$.candle') = 'OBJECT'
                ORDER BY e.starts_at
                """,
                [receipt_id, receipt_id],
            ).fetchall()
            quarantined = self._db.execute(
                "SELECT count(*) FROM observation_quarantine WHERE receipt_id = ?", [receipt_id]
            ).fetchone()[0]
        return (
            self._read_receipt(*recorded),
            tuple(at.replace(tzinfo=UTC) for at, _ in rows),
            sum(new for _, new in rows),
            quarantined,
        )

    def _append_event(self, dataset: Dataset, receipt: Receipt, event: Revision) -> str | None:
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
                raise ObservationConflict(QuarantineReason.CONFLICT)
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
                    raise ObservationConflict(QuarantineReason.CONFLICT)
                return (
                    matching[0]
                    if receipt.retrieved_at > self._last_confirmed(matching[0])
                    else None
                )
            at_same_time = self._db.execute(
                "SELECT source_sequence FROM events WHERE dataset_id = ? "
                "AND starts_at = ? AND available_at = ?",
                [*key, event.available_at],
            ).fetchall()
            if any(
                sequence is None or event.source_sequence in (None, sequence)
                for (sequence,) in at_same_time
            ):
                raise ObservationConflict(QuarantineReason.CONFLICT)
        elif previous:
            latest_confirmation = self._last_confirmed(previous[0])
            if event.available_at < latest_confirmation:
                if content_hash != previous[2]:
                    raise ObservationConflict(QuarantineReason.DELAYED_CONFLICT)
                return None
            if content_hash == previous[2]:
                return previous[0] if event.available_at > latest_confirmation else None
            if event.available_at == latest_confirmation:
                raise ObservationConflict(QuarantineReason.CONFLICT)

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

    def _last_confirmed(self, event_id: str) -> datetime:
        value = self._db.execute(
            """
            SELECT max(r.retrieved_at)::TIMESTAMP FROM receipt_events links
            JOIN receipts r ON r.id = links.receipt_id WHERE links.event_id = ?
            """,
            [event_id],
        ).fetchone()[0]
        return value.replace(tzinfo=UTC)

    def freeze(self, recorded_cutoff: datetime | None = None) -> SnapshotToken:
        """Identify the exact committed prefix to use for subsequent research reads."""
        with self._lock:
            return self._freeze(recorded_cutoff)

    def _freeze(self, recorded_cutoff: datetime | None) -> SnapshotToken:
        if recorded_cutoff is not None and recorded_cutoff.utcoffset() is None:
            raise ValueError("The recorded-time cutoff must be timezone aware")
        store_id = self._db.execute("SELECT id FROM snapshot_identity").fetchone()[0]
        last = self._db.execute(
            """
            SELECT sequence, CAST(commit_id AS VARCHAR) FROM receipt_commits
            WHERE CAST(? AS TIMESTAMPTZ) IS NULL OR recorded_at <= ?
            ORDER BY sequence DESC LIMIT 1
            """,
            [recorded_cutoff, recorded_cutoff],
        ).fetchone()
        return (
            SnapshotToken(store_id, last[0], last[1]) if last else SnapshotToken(store_id, 0, None)
        )

    def _verify_token(self, token: SnapshotToken):
        store_id = self._db.execute("SELECT id FROM snapshot_identity").fetchone()[0]
        position = self._db.execute(
            "SELECT CAST(commit_id AS VARCHAR) FROM receipt_commits WHERE sequence = ?",
            [token.sequence],
        ).fetchone()
        expected = (token.commit_id,) if token.sequence > 0 else None
        if (
            store_id != token.store_id
            or token.sequence < 0
            or position != expected
            or (token.sequence == 0) != (token.commit_id is None)
        ):
            raise StoreConflict("Frozen snapshot does not belong to this committed history")

    def snapshot(
        self,
        dataset: Dataset,
        window: MarketWindow,
        information_cutoff: datetime,
        recorded_cutoff: datetime | None = None,
        *,
        token: SnapshotToken | None = None,
    ) -> MarketSnapshot:
        self._check_origin(dataset)
        if information_cutoff.utcoffset() is None:
            raise ValueError("The information cutoff must be timezone aware")
        if token is not None and recorded_cutoff is not None:
            raise ValueError("Choose a frozen token or a recorded-time cutoff")
        expected = set(window.starts(dataset.interval_seconds))
        with self._lock:
            self._verify_dataset(dataset)
            if token is None:
                token = self._freeze(recorded_cutoff)
            else:
                self._verify_token(token)
            parameters = [
                dataset.dataset_id,
                window.start,
                window.end,
                information_cutoff,
                token.sequence,
            ]
            rows = self._db.execute(
                """
                SELECT e.id, e.payload, r.payload, c.recorded_at::TIMESTAMP, e.schema_version, e.content_hash
                FROM events e JOIN receipts r ON e.receipt_id = r.id
                JOIN receipt_commits c ON c.receipt_id = r.id
                WHERE e.dataset_id = ? AND e.starts_at >= ? AND e.starts_at < ?
                AND e.available_at <= ? AND c.sequence <= ? AND e.schema_version = ?
                QUALIFY row_number() OVER (
                    PARTITION BY e.starts_at
                    ORDER BY e.available_at DESC, e.source_sequence DESC NULLS LAST
                ) = 1 ORDER BY e.starts_at
                """,
                [*parameters, dataset.schema_version],
            ).fetchall()
            confirmations = self._db.execute(
                """
                SELECT e.id, max(c.sequence), max(r.retrieved_at)::TIMESTAMP
                FROM events e JOIN receipt_events links ON e.id = links.event_id
                JOIN receipts r ON r.id = links.receipt_id
                JOIN receipt_commits c ON c.receipt_id = r.id
                WHERE e.dataset_id = ? AND e.starts_at >= ? AND e.starts_at < ?
                AND r.retrieved_at <= ? AND c.sequence <= ? GROUP BY e.id
                """,
                parameters,
            ).fetchall()
            issues = self._db.execute(
                """
                SELECT q.starts_at::TIMESTAMP, q.reason, r.payload, c.recorded_at::TIMESTAMP,
                       c.sequence, (max(r.retrieved_at) OVER issue_type)::TIMESTAMP AS newest_acquisition
                FROM observation_quarantine q JOIN receipts r ON r.id = q.receipt_id
                JOIN receipt_commits c ON c.receipt_id = r.id
                WHERE r.dataset_id = ? AND q.starts_at >= ? AND q.starts_at < ?
                AND r.retrieved_at <= ? AND c.sequence <= ?
                WINDOW issue_type AS (PARTITION BY q.starts_at, q.reason = 'invalid')
                QUALIFY row_number() OVER (issue_type ORDER BY c.sequence DESC) = 1
                ORDER BY q.starts_at, q.reason = 'invalid' DESC
                """,
                parameters,
            ).fetchall()
            attempts = self._db.execute(
                """
                WITH relevant AS (
                    SELECT r.payload, c.recorded_at::TIMESTAMP AS recorded_at, c.sequence, r.retrieved_at,
                        r.error IS NULL AND EXISTS (
                            SELECT 1 FROM receipt_events links JOIN events e ON e.id = links.event_id
                            WHERE links.receipt_id = r.id AND e.starts_at >= ? AND e.starts_at < ?
                              AND json_type(e.payload, '$.candle') = 'OBJECT'
                        ) AS successful
                    FROM receipts r JOIN receipt_commits c ON c.receipt_id = r.id
                    WHERE r.dataset_id = ? AND r.window_start < ? AND r.window_end > ?
                      AND r.retrieved_at <= ? AND c.sequence <= ?
                )
                SELECT payload, recorded_at, successful FROM relevant
                QUALIFY row_number() OVER (ORDER BY sequence DESC) = 1
                    OR (successful AND row_number() OVER (
                        PARTITION BY successful ORDER BY retrieved_at DESC, sequence DESC
                    ) = 1)
                ORDER BY sequence DESC
                """,
                [
                    window.start,
                    window.end,
                    dataset.dataset_id,
                    window.end,
                    window.start,
                    information_cutoff,
                    token.sequence,
                ],
            ).fetchall()
        events = tuple(
            HistoricalEvent(
                event_id,
                Revision.model_validate_json(event),
                self._read_receipt(receipt, recorded),
                version,
                hash_value,
            )
            for event_id, event, receipt, recorded, version, hash_value in rows
        )
        evidence = {
            event_id: (sequence, retrieved.replace(tzinfo=UTC))
            for event_id, sequence, retrieved in confirmations
        }
        selected = {item.revision.start: item.event_id for item in events}
        issue_by_start = {}
        for start, reason, payload, recorded, sequence, newest_acquisition in issues:
            start = start.replace(tzinfo=UTC)
            confirmation = evidence.get(selected.get(start))
            if confirmation and (
                confirmation[0] > sequence
                and confirmation[1] > newest_acquisition.replace(tzinfo=UTC)
            ):
                continue
            # Keep a conflict visible even if a later invalid row adds another issue.
            issue_by_start[start] = QuarantinedObservation(
                start, QuarantineReason(reason), self._read_receipt(payload, recorded)
            )
        eligible = []
        latest_confirmation = None
        for item in events:
            if item.revision.candle is not None and item.revision.start not in issue_by_start:
                eligible.append(item.revision.candle)
                _, latest_confirmation = evidence.get(item.event_id, (0, None))
        receipts = [
            (self._read_receipt(payload, recorded), successful)
            for payload, recorded, successful in attempts
        ]
        observed = {item.revision.start for item in events if item.revision.candle is not None}
        return MarketSnapshot(
            dataset,
            window,
            token,
            len(expected),
            tuple(eligible),
            tuple(sorted(expected - observed)),
            events,
            receipts[0][0] if receipts else None,
            max(
                (receipt for receipt, successful in receipts if successful),
                key=lambda receipt: receipt.retrieved_at,
                default=None,
            ),
            tuple(issue_by_start.values()),
            latest_confirmation,
        )

    @staticmethod
    def _read_receipt(payload: str, recorded_at: datetime) -> Receipt:
        return Receipt.model_validate_json(payload).model_copy(
            update={"recorded_at": recorded_at.replace(tzinfo=UTC)}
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
        if (
            not versions
            or len(versions) > len(MIGRATIONS)
            or versions != [(number,) for number in range(1, len(versions) + 1)]
        ):
            raise StoreConflict("Backup schema is unsupported")
        db.execute("SELECT count(*) FROM events").fetchone()
    if destination.with_suffix(destination.suffix + ".wal").exists():
        raise StoreConflict("Destination has an existing DuckDB write-ahead log")
    _copy_new(backup, destination)


def _copy_new(source: Path, destination: Path) -> None:
    with source.open("rb") as existing, destination.open("x+b") as target:
        try:
            shutil.copyfileobj(existing, target)
            target.flush()
            existing.seek(0)
            target.seek(0)
            if file_digest(existing, "sha256").digest() != file_digest(target, "sha256").digest():
                raise StoreConflict("Database copy checksum mismatch")
        except BaseException:
            target.close()
            destination.unlink()
            raise
