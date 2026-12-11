"""Bounded, local research collection. Callers own its session lifetime."""

from dataclasses import dataclass
from datetime import datetime

from cryptorisk.participation.contracts import Observation, series_key, utc
from cryptorisk.participation.sources import PERMISSION, Sample

MAX_DATASETS = 32
MAX_ROWS = 60_000


@dataclass(frozen=True)
class ResearchCollection:
    samples: tuple[Sample, ...] = ()

    def add(self, sample: Sample, *, permitted: bool):
        if not permitted or sample.receipt.permission != PERMISSION or not sample.releasable:
            raise ValueError("Source permission and instrument identity are required for admission")
        if sample.source != sample.receipt.source or any(
            row.instrument != sample.instrument or row.clock.receipt != sample.receipt
            for row in (*sample.rows, *sample.trades)
        ):
            raise ValueError("Unexpected observation source, receipt or instrument")
        identity = sample.source, sample.receipt.fingerprint
        if any(
            (old.source, old.receipt.fingerprint) == identity
            and (sample.feed != "spot daily" or old.receipt == sample.receipt)
            for old in self.samples
        ):
            return self
        combined = (*self.samples, sample)
        if (
            len(combined) > MAX_DATASETS
            or sum(len(s.rows) + len(s.trades) for s in combined) > MAX_ROWS
        ):
            raise ValueError("Research collection is full. Clear a dataset before loading more.")
        return ResearchCollection(combined)

    def view(self, asset: str, cutoff: datetime, *, permitted: bool):
        if not permitted:
            return (), ()
        cutoff = utc(cutoff)
        rows = {}
        conflicts = set()
        for sample in self.samples:
            if (
                sample.instrument.asset != asset
                or not sample.releasable
                or sample.receipt.permission != PERMISSION
                or sample.receipt.retrieved > cutoff
            ):
                continue
            if sample.feed == "spot daily" and not sample.current(cutoff):
                continue
            for row in sample.rows:
                key = series_key(row), row.clock.observed
                previous = rows.get(key)
                if previous is not None and (
                    previous.value != row.value or previous.clock.published != row.clock.published
                ):
                    conflicts.add(key)
                if previous is None or row.clock.available < previous.clock.available:
                    rows[key] = row
        selected: tuple[Observation, ...] = tuple(
            sorted(
                (row for key, row in rows.items() if key not in conflicts),
                key=lambda row: (row.clock.observed, row.metric, row.unit, row.clock.revision),
            )
        )
        return selected, tuple(sorted(f"{key[0][0]} · {key[1].isoformat()}" for key in conflicts))
