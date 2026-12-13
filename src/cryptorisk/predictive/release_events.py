"""Bounded publisher-release metadata for descriptive SOL event studies."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from cryptorisk.onchain.contracts import utc
from cryptorisk.predictive.events import Event

REPOSITORIES = {"legacy": "solana-labs/solana", "agave": "anza-xyz/agave"}
MAX_BYTES = 3_500_000
RELEASE_SCOPE = "Official Solana client releases · attributed local metadata research"
TAG = re.compile(r"v(\d{1,2})\.(\d{1,3})\.\d{1,4}")


@dataclass(frozen=True)
class ReleaseBatch:
    series: str
    receipt: datetime
    events: tuple[Event, ...]


def endpoint(series):
    if series not in REPOSITORIES:
        raise ValueError("Unknown official software-release source")
    return f"https://api.github.com/repos/{REPOSITORIES[series]}/releases?per_page=100&page=1"


def admit_releases(raw, series, receipt, *, permitted):
    """Admit publisher listing metadata only. Notes are untrusted and never processed."""
    endpoint(series)
    if not permitted or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Publication metadata outside the authorized file scope")
    receipt = utc(receipt)
    repo = REPOSITORIES[series]
    digest = sha256(raw).hexdigest()
    records = json.loads(raw)
    if not isinstance(records, list) or not 1 <= len(records) <= 100:
        raise ValueError("Malformed official release listing")
    events = {}
    ids = set()
    for row in records:
        if (
            not isinstance(row, dict)
            or set(("id", "tag_name", "draft", "prerelease", "html_url", "published_at"))
            - row.keys()
        ):
            raise ValueError("Unexpected release schema")
        tag = row["tag_name"]
        match = TAG.fullmatch(tag) if isinstance(tag, str) else None
        if row["draft"] is not False or row["prerelease"] is not False or not match:
            continue
        source = f"https://github.com/{repo}/releases/tag/{tag}"
        identifier = row["id"]
        if row["html_url"] != source or type(identifier) is not int or identifier <= 0:
            raise ValueError("Publisher release identity mismatch")
        stamp = utc(datetime.fromisoformat(row["published_at"]))
        if stamp > receipt or identifier in ids or tag in events:
            raise ValueError("Future, duplicate or conflicting publisher releases")
        identity = f"{repo}:{identifier}"
        revision = sha256(f"{identity}:{tag}:{stamp.isoformat()}:{digest}".encode()).hexdigest()
        events[tag] = Event(
            identity,
            f"{repo}:v{match[1]}.{match[2]}",
            "client software release",
            stamp,
            receipt,
            "publisher-reported UTC instant",
            source,
            revision,
            digest,
            f"Stable client software release {tag}",
        )
        ids.add(identifier)
    return tuple(sorted(events.values(), key=lambda event: (event.public, event.identity)))
