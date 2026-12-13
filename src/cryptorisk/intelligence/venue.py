"""Admitted Binance Spot bars for quote-specific descriptive analysis."""

from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256

from cryptorisk.intelligence.universe import Witness
from cryptorisk.models import Origin
from cryptorisk.technical.indicators import calculate
from cryptorisk.technical.inputs import Bar, Scope, Series

SPOT_SCOPE = "Binance Spot attributed local noncommercial research"
STEP = timedelta(days=1)


@dataclass(frozen=True)
class SpotPartition:
    asset: str
    source: str
    fingerprint: str
    bars: tuple[Bar, ...]


def sol_partitions(prices):
    bins = {}
    for price in prices:
        if price.bar is not None:
            bins.setdefault((price.witness.source, price.witness.fingerprint), []).append(price.bar)
    return tuple(
        SpotPartition("SOL", source, fingerprint, tuple(bars))
        for (source, fingerprint), bars in bins.items()
    )


def _spot_revisions(asset, partitions, cutoff):
    selected = {}
    conflicts = set()
    for partition in partitions:
        if partition.asset != asset:
            continue
        for bar in partition.bars:
            if bar.available > cutoff.recorded or not cutoff.admits(bar.end, bar.retrieved, None):
                continue
            prior = selected.get(bar.end)
            if prior and prior[1].retrieved == bar.retrieved and prior[1].candle != bar.candle:
                conflicts.add((bar.end, bar.retrieved))
            if not prior or bar.retrieved > prior[1].retrieved:
                selected[bar.end] = partition, bar
    return selected, conflicts


def _spot_witness(asset, partition, bar, methodology):
    return Witness(
        f"binance-spot:{asset}USDT:1d",
        partition.source,
        sha256(f"{partition.fingerprint}:{bar.end.isoformat()}".encode()).hexdigest(),
        bar.end,
        bar.retrieved,
        None,
        SPOT_SCOPE,
        methodology,
        partition.fingerprint,
    )


def spot_prices(asset, partitions, cutoff, grid):
    """Quote-specific closed marks with the same revision selection as technical research."""
    selected, conflicts = _spot_revisions(asset, partitions, cutoff)
    return {
        stamp: (bar.candle.close, _spot_witness(asset, partition, bar, "binance-spot-close-v1"))
        for stamp in grid
        if stamp in selected
        for partition, bar in (selected[stamp],)
        if (stamp, bar.retrieved) not in conflicts and bar.end - bar.start == STEP
    }


def spot_context(asset, partitions, cutoff):
    """Require the original technical coverage gate and keep venue USDT separate."""
    selected, conflicts = _spot_revisions(asset, partitions, cutoff)
    if not selected:
        return None
    end = max(selected)
    start = end - 400 * STEP
    grid = tuple(
        (p, bar)
        for stamp, (p, bar) in sorted(selected.items())
        if stamp > start and (stamp, bar.retrieved) not in conflicts
    )
    name = f"binance-spot:{asset}USDT:1d"
    series = Series(
        Scope(
            name,
            asset,
            f"{asset}/USDT",
            "Binance Spot",
            "Binance",
            "USDT",
            asset,
            86400,
            Origin.OBSERVED,
            True,
            sha256(repr(tuple(p.fingerprint for p, _ in grid)).encode()).hexdigest(),
        ),
        start,
        end,
        cutoff.recorded,
        tuple(bar for _, bar in grid),
    )
    result = calculate(series)
    if result.unavailable or not grid or grid[-1][1].end != end:
        return None
    witnesses = tuple(_spot_witness(asset, p, bar, result.methodology) for p, bar in grid)
    return result, witnesses
