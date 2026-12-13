"""Immutable Alternative.me observations and a bounded shared provider cache."""

import json
import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from math import isfinite
from pathlib import Path
from threading import RLock
from time import monotonic

import httpx

from cryptorisk.models import ErrorCode
from cryptorisk.providers import retry_wait
from cryptorisk.quota import ProviderQuota

PROVIDER = "alternative.me"
ENDPOINT = "https://api.alternative.me/fng/"
ATTRIBUTION = "https://alternative.me/crypto/fear-and-greed-index/#api"
DATASET = "alternative.me:bitcoin-oriented-crypto-fgi:daily"
CLASSES = ("Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed")
DAY = timedelta(days=1)
FIRST_DATE = date(2018, 2, 1)
MAX_BYTES = 2_000_000


def midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


@dataclass(frozen=True)
class Reading:
    day: date
    value: int
    classification: str
    provider_at: datetime
    retrieved_at: datetime
    revision: str
    published_at: datetime | None = None
    origin: str = "observed"
    receipt_digest: str | None = None

    def __post_init__(self):
        if (
            type(self.value) is not int
            or not 0 <= self.value <= 100
            or self.classification not in CLASSES
            or self.provider_at.utcoffset() is None
            or self.retrieved_at.utcoffset() is None
            or self.provider_at.astimezone(UTC).date() != self.day
            or self.provider_at > self.retrieved_at
            or (
                self.published_at is not None
                and (
                    self.published_at.utcoffset() is None
                    or self.published_at < midnight(self.day)
                    or self.published_at > self.retrieved_at
                )
            )
            or self.origin not in {"observed", "synthetic"}
            or self.receipt_digest is not None
            and (
                len(self.receipt_digest) != 64
                or any(c not in "0123456789abcdef" for c in self.receipt_digest)
            )
        ):
            raise ValueError("Invalid sentiment observation")

    @property
    def precision(self) -> str:
        return "documented instant" if self.published_at else "provider date only"

    @property
    def historical_boundary(self) -> datetime:
        """Retrospective assumption. Exact provider epoch semantics are unestablished."""
        return self.published_at or midnight(self.day + DAY)

    @property
    def available_at(self) -> datetime:
        return self.retrieved_at


@dataclass(frozen=True)
class History:
    readings: tuple[Reading, ...]
    retrieved_at: datetime
    digest: str
    missing: tuple[date, ...]
    conflicts: tuple[date, ...]
    duplicates: int = 0
    seconds_to_update: int | None = None
    revised_days: tuple[date, ...] = ()
    dataset: str = DATASET
    provider: str = PROVIDER
    attribution: str = ATTRIBUTION
    permitted: bool = True
    acquisition: str = "direct"

    def __post_init__(self):
        if (
            not self.readings
            or self.retrieved_at.utcoffset() is None
            or self.acquisition not in {"direct", "imported", "fixture"}
        ):
            raise ValueError("Empty or unclocked sentiment history")
        if any(item.retrieved_at > self.retrieved_at for item in self.readings):
            raise ValueError("Observation acquired after history receipt")
        days = tuple(item.day for item in self.readings)
        if days != tuple(sorted(set(days))):
            raise ValueError("Sentiment dates must be unique and ascending")
        if len({item.origin for item in self.readings}) != 1:
            raise ValueError("Observed and synthetic sentiment cannot share a snapshot")

    @property
    def latest(self) -> Reading:
        return self.readings[-1]

    @property
    def stale_at(self) -> datetime:
        return midnight(self.latest.day) + 2 * DAY


@dataclass(frozen=True)
class Result:
    history: History | None
    error: ErrorCode | None
    stale: bool


def parse(payload: object, retrieved_at: datetime, digest: str) -> History:
    """Only the documented JSON index shape is eligible. Keep published labels."""
    if not isinstance(payload, dict) or payload.get("name") != "Fear and Greed Index":
        raise ValueError("Unexpected index schema")
    metadata = payload.get("metadata")
    rows = payload.get("data")
    if (
        not isinstance(metadata, dict)
        or "error" not in metadata
        or metadata["error"] is not None
        or not isinstance(rows, list)
        or not 1 <= len(rows) <= 20_000
    ):
        raise ValueError("Invalid sentiment history response")
    observations: dict[date, Reading] = {}
    conflicts = set()
    countdowns = {}
    duplicates = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Unexpected reading schema")
        value, classification, epoch = (
            row.get("value"),
            row.get("value_classification"),
            row.get("timestamp"),
        )
        if (
            not isinstance(value, str)
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > 3
            or not isinstance(epoch, str)
            or not epoch.isascii()
            or not epoch.isdecimal()
            or len(epoch) != 10
            or not isinstance(classification, str)
        ):
            raise ValueError("Invalid index values")
        provider_at = datetime.fromtimestamp(int(epoch), UTC)
        if provider_at.date() < FIRST_DATE:
            raise ValueError("Provider date is outside the documented index era")
        revision = sha256(f"{epoch}|{value}|{classification}".encode()).hexdigest()
        item = Reading(
            provider_at.date(),
            int(value),
            classification,
            provider_at,
            retrieved_at,
            revision,
            receipt_digest=digest
            if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
            else None,
        )
        if item.day in observations:
            duplicates += 1
            if observations[item.day].revision != revision:
                conflicts.add(item.day)
        observations[item.day] = item
        update = row.get("time_until_update")
        if isinstance(update, str) and update.isascii() and update.isdecimal() and len(update) <= 6:
            seconds = int(update)
            if seconds <= 86400:
                countdowns[item.day] = seconds
    eligible = tuple(observations[day] for day in sorted(observations.keys() - conflicts))
    first, last = min(observations), max(observations)
    missing = tuple(
        first + i * DAY
        for i in range((last - first).days + 1)
        if first + i * DAY not in observations or first + i * DAY in conflicts
    )
    return History(
        eligible,
        retrieved_at,
        digest,
        missing,
        tuple(sorted(conflicts)),
        duplicates,
        countdowns.get(last) if last not in conflicts else None,
    )


def reconcile_history(previous: History, current: History) -> History:
    """Keep first verified receipts for unchanged observations within one provenance."""
    if previous.acquisition != current.acquisition or previous.retrieved_at > current.retrieved_at:
        raise ValueError("Sentiment reconciliation requires ordered, matching provenance")
    old = {row.day: row for row in previous.readings}
    now = {row.day: row for row in current.readings}
    revised = (old.keys() - now.keys()) | {
        day for day in old.keys() & now.keys() if old[day].revision != now[day].revision
    }
    if revised and previous.retrieved_at == current.retrieved_at:
        raise ValueError("Conflicting sentiment revisions at the same receipt time")
    retained = tuple(
        old[row.day] if row.day in old and old[row.day].revision == row.revision else row
        for row in current.readings
    )
    return replace(current, readings=retained, revised_days=tuple(sorted(revised)))


def decode_response(raw: bytes, received: datetime, *, imported: bool = False) -> History:
    """Apply identical payload validation to an API response and a locally supplied copy."""
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Sentiment response exceeds the allowed size")
    try:
        history = parse(json.loads(raw), received, sha256(raw).hexdigest())
    except (OverflowError, RecursionError) as exc:
        raise ValueError("Invalid sentiment response structure or timestamp") from exc
    if imported:
        return replace(history, acquisition="imported", seconds_to_update=None)
    return history


class AlternativeMe:
    """Fixed keyless route. Shared in-memory results and persistent quota metadata."""

    def __init__(self, directory: Path, *, clock=lambda: datetime.now(UTC), transport=None):
        self.clock = clock
        self.transport = transport
        self.quota = ProviderQuota(directory)
        self.history: History | None = None
        self.error: ErrorCode | None = None
        self.lock = RLock()

    def read(self) -> Result:
        with self.lock:
            now = self.clock()
            try:
                # A single reservation per invocation across sessions and processes.
                deadline = self.quota.reserve(PROVIDER, now, timedelta(minutes=15))
                if not deadline:
                    candidate = self._fetch()
                    if self.history:
                        if candidate.latest.day < self.history.latest.day:
                            raise InvalidResponse(ErrorCode.RESPONSE)
                        candidate = reconcile_history(self.history, candidate)
                    self.history, self.error = candidate, None
            except InvalidResponse as exc:
                self.error = exc.code
            except httpx.TimeoutException:
                self.error = ErrorCode.TIMEOUT
            except (httpx.ProxyError, httpx.NetworkError):
                self.error = ErrorCode.NETWORK
            except (ValueError, RecursionError, OSError):
                self.error = ErrorCode.SCHEMA
            except sqlite3.Error:
                self.error = ErrorCode.STORAGE
            except httpx.RequestError:
                self.error = ErrorCode.RESPONSE
            return Result(
                self.history,
                self.error or (ErrorCode.COOLDOWN if not self.history else None),
                bool(self.history and (self.error or now >= self.history.stale_at)),
            )

    def _fetch(self) -> History:
        # Only documented index JSON. Avoid redirects and unrelated fallbacks.
        with httpx.Client(
            transport=self.transport,
            timeout=httpx.Timeout(7, connect=5),
            follow_redirects=False,
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "User-Agent": "CryptoRiskAI/0.1",
            },
        ) as client:
            with client.stream("GET", ENDPOINT, params={"limit": 0, "format": "json"}) as response:
                if response.status_code == 429 or response.status_code >= 500:
                    raw_delay = retry_wait(response.headers.get("Retry-After"), self.clock(), 1)
                    seconds = max(raw_delay, 900) if isfinite(raw_delay) else 86400
                    now = self.clock()
                    self.quota.extend(
                        PROVIDER,
                        now
                        + timedelta(
                            seconds=min(
                                seconds,
                                (datetime.max.replace(tzinfo=UTC) - now).total_seconds() - 1,
                            )
                        ),
                    )
                    raise InvalidResponse(
                        ErrorCode.RATE_LIMIT if response.status_code == 429 else ErrorCode.OUTAGE
                    )
                if response.status_code != 200:
                    raise InvalidResponse(ErrorCode.RESPONSE)
                if (
                    response.headers.get("Content-Type", "").partition(";")[0].lower().strip()
                    != "application/json"
                    or response.headers.get("Content-Encoding", "identity").lower() != "identity"
                ):
                    raise InvalidResponse(ErrorCode.SCHEMA)
                deadline = monotonic() + 15
                buffer = bytearray()
                for piece in response.iter_bytes(65536):
                    if len(buffer) + len(piece) > MAX_BYTES:
                        raise InvalidResponse(ErrorCode.RESPONSE)
                    if monotonic() >= deadline:
                        raise InvalidResponse(ErrorCode.TIMEOUT)
                    buffer.extend(piece)
        return decode_response(bytes(buffer), self.clock())


class InvalidResponse(Exception):
    def __init__(self, code: ErrorCode):
        super().__init__(code.value)
        self.code = code
