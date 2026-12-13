"""Replay immutable, verified Alternative.me receipts after a session restart."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from cryptorisk.behaviour.sentiment import MAX_BYTES, decode_response, reconcile_history

NAME = re.compile(r"(\d{8}T\d{12}Z)-([a-f0-9]{64})\.manifest\.json")


@dataclass(frozen=True)
class SentimentArchive:
    folder: Path
    acquired: datetime
    digest: str

    def view(self, cutoff=None):
        bound = min(cutoff, self.acquired) if cutoff else self.acquired
        if self.folder.is_symlink() or not self.folder.is_dir():
            raise ValueError("Sentiment receipt index is unavailable")
        entries = []
        for entry in self.folder.iterdir():
            m = NAME.fullmatch(entry.name)
            if not m:
                continue
            stamp = datetime.strptime(m[1], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
            if stamp <= bound:
                entries.append((stamp, m[2], entry))
            if len(entries) > 512:
                raise ValueError("Sentiment receipt query exceeds its budget")
        current = None
        for stamp, digest, manifest in sorted(entries):
            path = manifest.with_name(manifest.name.replace(".manifest.json", ".json"))
            if (
                path.is_symlink()
                or manifest.is_symlink()
                or not path.is_file()
                or path.stat().st_size > MAX_BYTES
                or manifest.stat().st_size > 500_000
            ):
                raise ValueError("Sentiment receipt path is unavailable or exceeds its budget")
            record = json.loads(manifest.read_text(encoding="utf-8"))
            body = path.read_bytes()
            if (
                record["sha256"] != digest
                or sha256(body).hexdigest() != digest
                or datetime.fromisoformat(record["downloaded"]) != stamp
                or record["url"] != "https://api.alternative.me/fng/?limit=0&format=json"
            ):
                raise ValueError("Sentiment receipt identity or fingerprint changed")
            incoming = decode_response(body, stamp)
            current = reconcile_history(current, incoming) if current else incoming
        if bound == self.acquired and (current is None or current.digest != self.digest):
            raise ValueError("Latest admitted sentiment receipt is unavailable")
        return current
