"""Bounded opt-in Binance Vision SOL/USDT spot daily historical research."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import sleep

from cryptorisk.intelligence.universe import Witness
from cryptorisk.models import Asset, Dataset, ErrorCode, Instrument
from cryptorisk.onchain.contracts import midnight
from cryptorisk.predictive.history import VENUE_DATASET, VENUE_SCOPE, Price
from cryptorisk.providers import CandleProvider, Provider, ProviderError
from cryptorisk.quota import ProviderQuota
from cryptorisk.technical.binance_vision import ENDPOINT, PACE, PAGE, PROVIDER, normalize_page

START_SOL = datetime(2020, 8, 1, tzinfo=UTC)
VENUE = Provider(
    Dataset(
        dataset_id=VENUE_DATASET,
        provider=PROVIDER,
        instrument=Instrument(
            instrument_id="binance-vision:SOL-USDT:spot",
            provider_symbol="SOLUSDT",
            venue=PROVIDER,
            base=Asset(asset_id="solana", symbol="SOL", kind="crypto"),
            quote=Asset(asset_id="tether", symbol="USDT", kind="stablecoin"),
            market="spot",
        ),
        interval_seconds=86400,
    ),
    ENDPOINT,
    "Binance Vision",
)


def sol_daily(
    directory, permissions, *, clock=lambda: datetime.now(UTC), transport=None, pace=sleep
):
    if VENUE_SCOPE not in permissions:
        raise ValueError(
            "Enable Binance Vision attributed local noncommercial research for SOL/USDT"
        )
    right = midnight(clock().date())
    start = START_SOL
    if not 0 < (right - start).days <= 6500:
        raise ValueError("Unsupported bounded SOL spot archive window")
    quota = ProviderQuota(directory)
    if quota.reserve_endpoint(
        PROVIDER, VENUE_DATASET, clock(), timedelta(minutes=5), shared_spacing=timedelta(0)
    ):
        raise ProviderError(ErrorCode.COOLDOWN)
    provider = CandleProvider(VENUE, clock=clock, transport=transport)
    ms = 86400000
    first, last = int(start.timestamp()) * 1000, int(right.timestamp()) * 1000
    items = []
    for cursor in range(first, last, PAGE * ms):
        if cursor > first:
            pace(PACE.total_seconds())
        if quota.reserve_endpoint(PROVIDER, "page", clock(), PACE, shared_spacing=PACE):
            raise ProviderError(ErrorCode.COOLDOWN)
        stop = min(last, cursor + PAGE * ms)
        data, digest, received = provider.fetch_payload(
            {
                "symbol": "SOLUSDT",
                "interval": "1d",
                "startTime": cursor,
                "endTime": stop - 1,
                "limit": PAGE,
            },
            lambda when: quota.extend(PROVIDER, when),
        )
        bars, invalid = normalize_page(data, cursor, stop, ms, digest, received)
        if invalid:
            raise ProviderError(ErrorCode.SCHEMA)
        items.extend(prices_from_bars(bars, digest, received))
    return tuple(items)


def prices_from_bars(bars, digest, received, *, source=ENDPOINT):
    return tuple(
        Price(
            bar.end,
            bar.candle.close,
            Witness(
                VENUE_DATASET,
                source,
                sha256((digest + bar.end.isoformat() + received.isoformat()).encode()).hexdigest(),
                bar.end,
                received,
                None,
                VENUE_SCOPE,
                "binance-spot-daily-v1",
                digest,
            ),
            bar,
        )
        for bar in bars
    )
