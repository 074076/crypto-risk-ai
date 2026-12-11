"""Bounded Binance Vision local research on separately identified Spot USDT pairs."""

import sqlite3
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import RLock

from pydantic import ValidationError

from cryptorisk.models import Asset, Candle, Dataset, ErrorCode, Instrument, Origin
from cryptorisk.providers import REQUEST_PACE, CandleProvider, Provider, ProviderError
from cryptorisk.quota import ProviderQuota
from cryptorisk.technical.inputs import INTERVALS, Bar, Scope, Series

PROVIDER = "binance-vision"
ENDPOINT = "https://data-api.binance.vision/api/v3/klines"
TERMS = "https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md"
ASSETS = {"BTC": "bitcoin", "ETH": "ethereum"}
INTRADAY = {key: INTERVALS[key] for key in ("15m", "1h", "4h")}
PAGE = 1000
PACE = timedelta(seconds=REQUEST_PACE)


def source_for(asset: str, interval: str) -> Provider:
    if asset not in ASSETS or interval not in INTRADAY:
        raise ValueError("Unsupported Binance Vision instrument or timeframe")
    pair = f"{asset}USDT"
    instrument = Instrument(
        instrument_id=f"{PROVIDER}:{asset}-USDT:spot",
        provider_symbol=pair,
        venue=PROVIDER,
        base=Asset(asset_id=ASSETS[asset], symbol=asset, kind="crypto"),
        quote=Asset(asset_id="tether", symbol="USDT", kind="stablecoin"),
        market="spot",
    )
    return Provider(
        Dataset(
            dataset_id=f"{instrument.instrument_id}:{interval}",
            provider=PROVIDER,
            instrument=instrument,
            interval_seconds=INTRADAY[interval],
        ),
        ENDPOINT,
        "Binance Vision",
    )


def normalize_page(payload, start_ms, end_ms, interval_ms, digest, retrieved):
    if not isinstance(payload, list) or len(payload) > PAGE:
        raise ProviderError(ErrorCode.SCHEMA)
    eligible = {}
    rejected = set()
    for row in payload:
        if (
            not isinstance(row, list)
            or len(row) != 12
            or type(row[0]) is not int
            or not start_ms <= row[0] < end_ms
            or row[0] % interval_ms
        ):
            raise ProviderError(ErrorCode.SCHEMA)
        opened = row[0]
        start = datetime.fromtimestamp(opened // 1000, UTC)
        end = datetime.fromtimestamp((opened + interval_ms) // 1000, UTC)
        if (
            opened in eligible
            or type(row[6]) is not int
            or row[6] != opened + interval_ms - 1
            or end > retrieved
        ):
            rejected.add(opened)
            continue
        try:
            candle = Candle(
                start=start, open=row[1], high=row[2], low=row[3], close=row[4], volume=row[5]
            )
        except ValidationError:
            rejected.add(opened)
            continue
        # A receipt has its own vintage. Closed-bar time is not publication evidence.
        reference = f"binance-vision:{digest}:{opened}:{retrieved.isoformat()}"
        eligible[opened] = Bar(candle, end, retrieved, retrieved, (reference,))
    return tuple(eligible[key] for key in sorted(eligible.keys() - rejected)), len(rejected)


class BinanceVision:
    """A fixed endpoint and six cached lanes for opt-in local research."""

    def __init__(self, directory: Path, *, clock=lambda: datetime.now(UTC), transport=None):
        self.clock = clock
        self.transport = transport
        self.quota = ProviderQuota(directory)
        self.lock = RLock()
        self.history: dict[tuple[str, str], Series] = {}

    def history_snapshot(self, asset: str, interval: str) -> tuple[Series | None, ErrorCode | None]:
        provider = source_for(asset, interval)
        key = (asset, interval)
        with self.lock:
            end = self.clock().astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            cached = self.history.get(key)
            if cached and cached.end == end:
                return cached, None
            self.history.pop(key, None)
            try:
                if self.quota.reserve_endpoint(
                    PROVIDER,
                    provider.dataset.dataset_id,
                    self.clock(),
                    timedelta(minutes=5),
                    shared_spacing=timedelta(0),
                ):
                    return None, ErrorCode.COOLDOWN
                result = self._fetch(provider, interval, end)
            except ProviderError as exc:
                return None, exc.code
            except (OSError, sqlite3.Error):
                return None, ErrorCode.STORAGE
            self.history[key] = result
            return result, None

    def _fetch(self, provider: Provider, interval: str, end: datetime) -> Series:
        dataset = provider.dataset
        start = end - timedelta(days=90)
        step_ms = dataset.interval_seconds * 1000
        first_ms, last_ms = int(start.timestamp()) * 1000, int(end.timestamp()) * 1000
        client = CandleProvider(provider, clock=self.clock, transport=self.transport)
        bars = []
        receipts = []
        rejected = 0
        for cursor in range(first_ms, last_ms, PAGE * step_ms):
            stop = min(last_ms, cursor + PAGE * step_ms)
            if self.quota.reserve_endpoint(
                PROVIDER, "page", self.clock(), PACE, shared_spacing=PACE
            ):
                raise ProviderError(ErrorCode.COOLDOWN)
            payload, digest, received = client.fetch_payload(
                {
                    "symbol": dataset.instrument.provider_symbol,
                    "interval": interval,
                    "startTime": cursor,
                    "endTime": stop - 1,
                    "limit": PAGE,
                },
                lambda when: self.quota.extend(PROVIDER, when),
            )
            page, invalid = normalize_page(payload, cursor, stop, step_ms, digest, received)
            bars.extend(page)
            receipts.append(f"{digest}:{received.isoformat()}")
            rejected += invalid
        scope = Scope(
            dataset.dataset_id,
            dataset.instrument.base.symbol,
            dataset.instrument.instrument_id,
            PROVIDER,
            dataset.instrument.venue,
            "USDT",
            "base quantity",
            dataset.interval_seconds,
            Origin.OBSERVED,
            True,
            sha256("|".join(receipts).encode()).hexdigest(),
            "spot",
            True,
        )
        warnings = (
            (f"{rejected} invalid or duplicate candle positions excluded.",) if rejected else ()
        )
        return Series(scope, start, end, self.clock(), tuple(bars), warnings)
