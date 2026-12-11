"""Explicit adapters for descriptive overlap with earlier research phases."""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, localcontext

from cryptorisk.live import HISTORY_IDS, KNOWN_ASSETS, reference_dataset
from cryptorisk.models import Origin
from cryptorisk.onchain.contracts import DAY, ZERO, Asset, Metric, midnight, utc
from cryptorisk.onchain.evidence import latest_rows
from cryptorisk.technical.inputs import Series


@dataclass(frozen=True)
class MarketContext:
    association: Decimal | None
    pairs: int
    end: datetime
    earliest_receipt_scope: str
    available: datetime
    revisions: tuple[str, ...]


def _approved_prices(prices: Series, asset: Asset, cutoff: datetime) -> Series | None:
    asset_id = next((a for a in HISTORY_IDS if KNOWN_ASSETS[a][0] == asset.symbol), None)
    if asset_id is None or asset.kind != "native":
        return None
    approved = reference_dataset(asset_id)
    scope = prices.scope
    if (
        scope.origin != Origin.OBSERVED
        or not scope.permitted
        or scope.dataset != approved.dataset_id
        or scope.instrument != approved.instrument.instrument_id
        or scope.provider != approved.provider
        or scope.venue != approved.instrument.venue
        or scope.currency != "USD"
        or scope.asset != asset.symbol
        or scope.interval != 86400
        or scope.price_basis != "aggregate reference"
    ):
        raise ValueError("Only the existing approved CoinLore fiat-USD daily scope can join")
    stop = min(prices.end, midnight(cutoff.date()))
    if stop <= prices.start:
        return None
    visible = replace(
        prices,
        end=stop,
        cutoff=cutoff,
        bars=tuple(
            b for b in prices.bars if b.end <= stop and max(b.available, b.retrieved) <= cutoff
        ),
    )
    return visible if visible.eligibility() is None else None


def market_context(
    rows, prices: Series, asset: Asset, end: datetime, cutoff: datetime, *, pairs=30
) -> MarketContext | None:
    """Pair transaction-count changes with independently sourced USD price returns."""
    end, cutoff = utc(end), utc(cutoff)
    if type(pairs) is not int or not 20 <= pairs <= 90 or end > cutoff:
        raise ValueError("Context interval or cutoff is invalid")
    prices = _approved_prices(prices, asset, cutoff)
    if prices is None:
        return None
    eligible = latest_rows(
        (r for r in rows if r.metric == Metric.TRANSACTIONS and r.end <= end), cutoff
    )
    if (
        any(
            r.asset != asset or r.end - r.start != DAY or r.receipt.origin == "synthetic"
            for r in eligible
        )
        or len({r.scope for r in eligible}) > 1
    ):
        raise ValueError("A consistent observed network transaction series is required")
    tx = {row.end: row for row in eligible}
    candles = {bar.end: bar for bar in prices.bars if max(bar.available, bar.retrieved) <= cutoff}
    stamps = tuple(end - n * DAY for n in reversed(range(pairs + 1)))
    if any(stamp not in tx or stamp not in candles for stamp in stamps):
        return None
    transactions = tuple(tx[s] for s in stamps)
    marks = tuple(candles[s] for s in stamps)
    if any(r.value <= ZERO for r in transactions[:-1]):
        return None
    with localcontext() as ctx:
        ctx.prec = 64
        xs = tuple(
            b.value / a.value - 1 for a, b in zip(transactions, transactions[1:], strict=False)
        )
        ys = tuple(
            b.candle.close / a.candle.close - 1 for a, b in zip(marks, marks[1:], strict=False)
        )
        mx, my = sum(xs, ZERO) / pairs, sum(ys, ZERO) / pairs
        sx = sum(((x - mx) ** 2 for x in xs), ZERO)
        sy = sum(((y - my) ** 2 for y in ys), ZERO)
        relation = (
            (
                sum(((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)), ZERO)
                / (sx * sy).sqrt()
            )
            if sx and sy
            else None
        )
    return MarketContext(
        relation,
        pairs,
        end,
        "Revised Coin Metrics and CoinLore histories",
        max(*(r.available for r in transactions), *(max(b.retrieved, b.available) for b in marks)),
        tuple(r.revision for r in transactions) + tuple(ref for b in marks for ref in b.refs),
    )


@dataclass(frozen=True)
class AlignedContext:
    name: str
    value: Decimal
    unit: str
    measured: datetime
    available: datetime
    revisions: tuple[str, ...]


def coinlore_technical(prices: Series, end: datetime, cutoff: datetime) -> AlignedContext | None:
    """Reuse Phase 03 RSI on the eligible contiguous prefix ending at the requested date."""
    from cryptorisk.onchain.contracts import NATIVE
    from cryptorisk.technical.indicators import Parameters, segment_indicators

    end, cutoff = utc(end), utc(cutoff)
    asset = next((a for a in NATIVE.values() if a.symbol == prices.scope.asset), None)
    if asset is None or end > cutoff:
        return None
    prices = _approved_prices(prices, asset, cutoff)
    if prices is None:
        return None
    prefix = tuple(b for b in prices.bars if b.end <= end)
    if not prefix or prefix[-1].end != end:
        return None
    contiguous = [prefix[-1]]
    for bar in reversed(prefix[:-1]):
        if contiguous[-1].start != bar.end:
            break
        contiguous.append(bar)
    bars = tuple(reversed(contiguous))
    (indicator,) = (
        item
        for name, item in segment_indicators(
            bars, Parameters(), prices.scope.currency, prices.scope.volume_unit
        ).items()
        if name == "RSI"
    )
    value = indicator.values[-1]
    if value is None:
        return None
    return AlignedContext(
        "CoinLore daily RSI",
        Decimal(str(value)),
        "points",
        end,
        max(max(v.available, v.retrieved) for v in bars),
        tuple(ref for v in bars for ref in v.refs),
    )


def sentiment_context(
    history, asset: Asset, end: datetime, cutoff: datetime
) -> AlignedContext | None:
    """Use only the existing approved Bitcoin-oriented dated Phase 04 dataset."""
    from cryptorisk.behaviour.sentiment import DATASET, PROVIDER, History

    if (
        asset.kind != "native"
        or asset.symbol != "BTC"
        or not isinstance(history, History)
        or not history.permitted
        or (history.dataset, history.provider) != (DATASET, PROVIDER)
    ):
        return None
    end, cutoff = utc(end), utc(cutoff)
    if end > cutoff:
        return None
    day = (end - DAY).date()
    eligible = [
        r
        for r in history.readings
        if r.day == day
        and r.origin == "observed"
        and r.available_at <= utc(cutoff)
        and r.historical_boundary <= end
    ]
    if len(eligible) != 1:
        return None
    item = eligible[0]
    return AlignedContext(
        "Bitcoin-oriented Fear & Greed",
        Decimal(item.value),
        "index points",
        end,
        item.available_at,
        (item.revision,),
    )


def derivatives_context(
    collection, asset: Asset, end: datetime, cutoff: datetime, *, permitted: bool
) -> AlignedContext | None:
    """The Phase 05 feature engine supplies eligible same-window funding, without FX conversion."""
    from cryptorisk.participation.collection import ResearchCollection
    from cryptorisk.participation.features import construct

    if not permitted or not isinstance(collection, ResearchCollection) or asset.kind != "native":
        return None
    end, cutoff = utc(end), utc(cutoff)
    if end > cutoff:
        return None
    rows, conflicts = collection.view(asset.symbol, cutoff, permitted=True)
    if conflicts or not rows:
        return None
    facts = construct(rows, asset=asset.symbol, end=end, interval=DAY, cutoff=cutoff).facts
    funding = next((r for r in facts if r.metric == "daily funding"), None)
    if funding is None:
        return None
    return AlignedContext(
        f"{funding.instrument.symbol} archived settled funding",
        funding.value,
        "fraction",
        end,
        funding.clock.available,
        tuple(r.revision for r in funding.revisions),
    )
