"""Phase 01 CoinLore bridge for descriptive USD research, without look-ahead claims."""

from datetime import UTC, date, datetime, timedelta
from hashlib import sha256

from cryptorisk.live import HISTORY_IDS, KNOWN_ASSETS, Quotes, reference_dataset
from cryptorisk.quant.analytics import DAY, Evidence, price_returns
from cryptorisk.quant.portfolio import FinanceError, Mark, MarkBook
from cryptorisk.store import MarketSnapshot


def current_marks(batch: Quotes | None, anchor: datetime) -> MarkBook:
    if batch is None or batch.stale(anchor) or batch.retrieved_at > anchor:
        return MarkBook({})
    return MarkBook(
        {
            quote.asset_id: Mark(
                asset=quote.asset_id,
                currency="USD",
                price=quote.price,
                timestamp=batch.sourced_at,
                available_at=batch.retrieved_at,
                source="CoinLore",
                basis="reference",
                origin="observed",
                provenance=batch.digest,
                retrieved_at=batch.retrieved_at,
                instrument=quote.instrument,
                dataset="coinlore-usd-reference-ticker",
            )
            for quote in batch.rows
        },
        max_age=timedelta(minutes=10),
    )


def historical_inputs(
    snapshots: dict[str, MarketSnapshot],
    start: date,
    end: date,
    cutoff: datetime,
) -> tuple[dict, dict[date, MarkBook], Evidence]:
    if not snapshots or not set(snapshots) <= {KNOWN_ASSETS[key][1] for key in HISTORY_IDS}:
        raise FinanceError("Only BTC and ETH have verified research coverage in this mode")
    if cutoff.utcoffset() is None or cutoff.astimezone(UTC).date() < end:
        raise FinanceError("Historical closing marks cannot extend beyond the acquisition cutoff")
    proof = []
    marks: dict[date, dict[str, Mark]] = {}
    for asset, snapshot in snapshots.items():
        instrument = snapshot.dataset.instrument
        expected = next(
            reference_dataset(key) for key in HISTORY_IDS if KNOWN_ASSETS[key][1] == asset
        )
        if (
            snapshot.dataset != expected
            or snapshot.dataset.origin.value != "observed"
            or snapshot.dataset.provider != "coinlore"
            or instrument.base.asset_id != asset
            or instrument.quote.symbol != "USD"
            or instrument.market != "reference"
            or snapshot.dataset.interval_seconds != 86400
        ):
            raise FinanceError("Ineligible research source, currency, timeframe or instrument")
        eligible = {candle.start: candle for candle in snapshot.candles}
        proof.append(f"{snapshot.dataset.dataset_id}:{snapshot.token.commit_id}")
        for event in snapshot.events:
            candle = event.revision.candle
            if (
                candle is None
                or eligible.get(candle.start) != candle
                or event.receipt.retrieved_at > cutoff
            ):
                continue
            close = candle.start.astimezone(UTC) + DAY
            if close > cutoff or event.revision.available_at > cutoff:
                continue
            marks.setdefault(close.date(), {})[asset] = Mark(
                asset=asset,
                currency="USD",
                price=candle.close,
                source="CoinLore",
                timestamp=close,
                available_at=event.revision.available_at,
                basis="historical close",
                origin="observed",
                provenance=event.event_id,
                retrieved_at=event.receipt.retrieved_at,
                instrument=instrument.instrument_id,
                dataset=snapshot.dataset.dataset_id,
            )
            proof.append(event.event_id)
    digest = sha256("|".join(sorted(proof)).encode()).hexdigest()
    evidence = Evidence(
        "CoinLore USD reference closes",
        "USD",
        start,
        end,
        cutoff,
        digest,
        "observed",
        True,
        retrospective=True,
    )
    returns = {
        asset: price_returns(
            {day: items[asset].price for day, items in marks.items() if asset in items}, evidence
        )
        for asset in snapshots
    }
    # Historical replay values each date with its exact close, using retrospectively acquired data.
    books = {
        day: MarkBook(
            items,
            max_age=timedelta(0),
            retrospective_cutoff=cutoff,
        )
        for day, items in marks.items()
    }
    return returns, books, evidence
