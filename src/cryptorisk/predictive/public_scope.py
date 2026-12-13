"""Dataset-level authorization for automatic research admissions."""

from dataclasses import dataclass
from itertools import groupby

from cryptorisk.behaviour.archive import SentimentArchive
from cryptorisk.behaviour.sentiment import History, reconcile_history
from cryptorisk.intelligence.universe import Basis
from cryptorisk.intelligence.venue import SpotPartition
from cryptorisk.macro.contracts import Book, Dataset
from cryptorisk.macro.events import BillSnapshot, snapshot_view
from cryptorisk.onchain.archive_store import StoredArchive
from cryptorisk.onchain.evidence import ResearchCollection as ChainCollection
from cryptorisk.onchain.sources import Archive
from cryptorisk.participation.archive_store import Partition
from cryptorisk.participation.book_depth import DepthDay
from cryptorisk.participation.collection import ResearchCollection as DerivativeCollection
from cryptorisk.participation.sources import Sample
from cryptorisk.predictive.acquisition import request
from cryptorisk.predictive.automatic import Receipt
from cryptorisk.predictive.history import Price
from cryptorisk.predictive.release_events import ReleaseBatch
from cryptorisk.predictive.terra_events import TerraPublication

AUTO_ADMISSIONS = "automatic-public-admissions"
AUTO_PERMISSIONS = "automatic-public-permissions"


def _kind(receipt):
    if (
        isinstance(receipt.data, Partition)
        and receipt.item.provider == "binance-vision"
        and receipt.item.feed in {"funding", "futures daily", "positioning"}
    ):
        return Partition
    return {
        ("coin-metrics", "community"): StoredArchive
        if isinstance(receipt.data, StoredArchive)
        else Archive,
        ("fred", "latest levels"): Dataset,
        ("gpo", "legislative"): BillSnapshot,
        ("solana-releases", "releases"): ReleaseBatch,
        ("terra-releases", "protocol interventions"): TerraPublication,
        ("alternative-me", "sentiment"): SentimentArchive
        if isinstance(receipt.data, SentimentArchive)
        else History,
        ("binance-vision", "book depth"): DepthDay,
        ("binance-vision", "funding"): Sample,
        ("binance-vision", "futures daily"): Sample,
        ("binance-vision", "positioning"): Sample,
        ("binance-vision", "spot daily REST"): tuple
        if receipt.item.asset == "SOL"
        else SpotPartition,
        ("binance-vision", "spot daily"): tuple if receipt.item.asset == "SOL" else SpotPartition,
    }.get((receipt.item.provider, receipt.item.feed))


def _revision(receipt):
    data = receipt.data
    if isinstance(data, tuple):
        return tuple(row.witness.revision for row in data)
    if isinstance(data, SpotPartition):
        return data.fingerprint, data.bars[0].retrieved
    if isinstance(data, Partition):
        return data.acquired, data.fingerprint
    if isinstance(data, SentimentArchive):
        return data.digest, data.acquired
    if isinstance(data, DepthDay):
        return data.fingerprint, data.received
    if isinstance(data, History):
        return data.digest, data.retrieved_at
    return data.receipt


@dataclass(frozen=True)
class Admissions:
    """Session-owned public receipts. Manual source collections are independent."""

    entries: tuple[Receipt, ...] = ()

    def view(self, kind, allowed):
        return tuple(
            entry.data
            for entry in self.entries
            if entry.item.provider in allowed and _kind(entry) is kind
        )

    def retain(self, allowed):
        return Admissions(tuple(entry for entry in self.entries if entry.item.provider in allowed))

    def admit(self, receipt, allowed, now):
        if receipt.item.provider not in allowed:
            raise ValueError("Automatic source scope is inactive")
        item, data = receipt.item, receipt.data
        kind = _kind(receipt)
        if item != request(item.provider, item.asset, item.feed, item.period) or (
            kind is None or not isinstance(data, kind)
        ):
            raise ValueError("Dataset does not match its admitted source and feed")
        if (
            kind in {Archive, StoredArchive}
            and data.spec.code != item.asset.lower()
            or kind is Dataset
            and (data.spec.key != item.asset or data.mode != "snapshot")
            or kind is BillSnapshot
            and data.key != item.asset
            or kind in {ReleaseBatch, TerraPublication}
            and data.series != item.asset
            or kind is SpotPartition
            and (data.asset != item.asset or data.source != item.url or not data.bars)
            or kind is History
            and data.acquisition != "direct"
            or kind is Partition
            and (data.asset, data.feed, data.period) != (item.asset, item.feed, item.period)
            or kind is DepthDay
            and (
                data.asset != item.asset
                or data.source != item.url
                or data.start.date().isoformat() != item.period
            )
            or kind is Sample
            and (data.instrument.asset != item.asset or data.feed != item.feed)
        ):
            raise ValueError("Dataset identity differs from the authorized request")
        if kind is tuple and (
            receipt.item.asset != "SOL"
            or not receipt.data
            or any(not isinstance(row, Price) or row.bar is None for row in receipt.data)
        ):
            raise ValueError("Unexpected automatic venue data")
        revision = _revision(receipt)
        if any(
            entry.item == receipt.item and _revision(entry) == revision for entry in self.entries
        ):
            return self
        retained = self.entries
        if kind in {Partition, StoredArchive, SentimentArchive}:
            previous = tuple(
                entry for entry in retained if entry.item == item and _kind(entry) is kind
            )
            acquired = data.receipt.acquired if kind is StoredArchive else data.acquired
            if any(
                (entry.data.receipt.acquired if kind is StoredArchive else entry.data.acquired)
                > acquired
                for entry in previous
            ):
                return self
            retained = tuple(entry for entry in retained if entry not in previous)
        result = Admissions((*retained, receipt))
        partitions = sum(isinstance(entry.data, Partition) for entry in result.entries)
        if partitions > 768 or len(result.entries) - partitions > 224:
            raise ValueError("Automatic dataset budget exceeded")
        if kind in {Archive, StoredArchive}:
            _merge(
                ChainCollection(),
                (*result.view(Archive, allowed), *result.view(StoredArchive, allowed)),
            )
        elif kind is Dataset:
            _merge(Book(), result.view(Dataset, allowed))
        elif kind is Sample:
            _merge(DerivativeCollection(), result.view(Sample, allowed))
        elif kind is BillSnapshot:
            records = result.view(BillSnapshot, allowed)
            snapshot_view(records, now, permitted=True)
        elif kind is tuple:
            if len(result.venue(allowed)) > 6500:
                raise ValueError("SOL local history budget exceeded")
        return result

    def venue(self, allowed):
        by_revision = {
            row.witness.revision: row for period in self.view(tuple, allowed) for row in period
        }
        ordered = sorted(by_revision.values(), key=lambda p: (p.end, p.witness.acquired))
        distinct = []
        for _, group in groupby(ordered, key=lambda p: p.end):
            previous = None
            for price in group:
                if previous is None or price.bar.candle != previous.bar.candle:
                    distinct.append(price)
                previous = price
        return tuple(distinct)


def _merge(collection, rows, *, strict=True):
    for row in rows:
        try:
            collection = collection.add(row, permitted=True)
        except ValueError:
            if strict:
                raise
    return collection


def _public(state, kind):
    return state.get(AUTO_ADMISSIONS, Admissions()).view(
        kind, state.get(AUTO_PERMISSIONS, frozenset())
    )


def chain(state, independent=None):
    if independent is None:
        independent = (
            state.get("onchain-collection", ChainCollection())
            if state.get("onchain-scope-granted")
            else ChainCollection()
        )
    return _merge(
        independent, (*_public(state, Archive), *_public(state, StoredArchive)), strict=False
    )


def macro(state):
    independent = (
        state.get("macro-data-book", Book()) if state.get("macro-scope-granted") else Book()
    )
    return _merge(independent, _public(state, Dataset), strict=False)


def derivatives(state):
    independent = (
        state.get("participant-collection", DerivativeCollection())
        if state.get("participant-authorized")
        else DerivativeCollection()
    )
    collection = _merge(independent, _public(state, Sample), strict=False)
    return DerivativeCollection(collection.samples, _public(state, Partition))


def depth(state):
    return _public(state, DepthDay)


def bills(state):
    independent = state.get("macro-data-events", ()) if state.get("macro-scope-granted") else ()
    return tuple(dict.fromkeys((*independent, *_public(state, BillSnapshot))))


def automatic_sentiment(state, cutoff=None):
    archive = max(_public(state, SentimentArchive), key=lambda item: item.acquired, default=None)
    if archive is not None:
        try:
            return archive.view(cutoff)
        except (OSError, KeyError, ValueError):
            return None
    histories = sorted(
        (item for item in _public(state, History) if cutoff is None or item.retrieved_at <= cutoff),
        key=lambda item: item.retrieved_at,
    )
    if not histories:
        return None
    current = histories[0]
    for incoming in histories[1:]:
        current = reconcile_history(current, incoming)
    return current


def sentiment(state, cutoff=None):
    direct = automatic_sentiment(state, cutoff)
    imported = state.get("behaviour-import")
    return max(
        (
            history
            for history in (direct, imported)
            if history is not None and (cutoff is None or history.retrieved_at <= cutoff)
        ),
        key=lambda history: (history.latest.day, history.retrieved_at),
        default=None,
    )


def venue(state):
    return state.get(AUTO_ADMISSIONS, Admissions()).venue(state.get(AUTO_PERMISSIONS, frozenset()))


def releases(state, cutoff, *, kind=ReleaseBatch):
    batches = {}
    for data in _public(state, kind):
        if data.receipt <= cutoff.recorded and (
            cutoff.basis != Basis.RECORDED or data.receipt <= cutoff.decision
        ):
            selected = batches.get(data.series)
            if selected is None or data.receipt > selected.receipt:
                batches[data.series] = data
    return tuple(
        event
        for batch in batches.values()
        for event in batch.events
        if event.public <= cutoff.decision
    )


def spot(state):
    return _public(state, SpotPartition)


def mark_revocation(state):
    """Invalidate retained readouts even if the same receipts are authorized again."""
    key = "research-source-authorization-generation"
    state[key] = state.get(key, 0) + 1
