"""Fixed public BTC/USD candle routes and bounded HTTP normalization."""

import json
import logging
import math
import ssl
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
from typing import Literal

import httpx
from pydantic import ValidationError

from cryptorisk.models import (
    DAY,
    Asset,
    Candle,
    Dataset,
    ErrorCode,
    Instrument,
    MarketWindow,
    ProviderWindow,
)

ProviderName = Literal["coinbase", "kraken"]
LOGGER = logging.getLogger(__name__)
MAX_BYTES = 2_000_000
MAX_ATTEMPTS = 3
MAX_RETRY_WAIT = 20
REQUEST_PACE = 0.35
REFRESH_BUDGET = 55
MAX_RESPONSE_ROWS = 750
MAX_SAFE_RETRY_AT = datetime(9999, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Provider:
    dataset: Dataset
    endpoint: str
    label: str


def provider(name: ProviderName, symbol: str, endpoint: str, label: str) -> Provider:
    instrument = Instrument(
        instrument_id=f"{name}:BTC-USD:spot",
        venue=name,
        provider_symbol=symbol,
        base=Asset(asset_id="bitcoin", symbol="BTC", kind="crypto"),
        quote=Asset(asset_id="usd", symbol="USD", kind="fiat"),
    )
    return Provider(
        Dataset(
            dataset_id=f"{name}:BTC-USD:daily",
            provider=name,
            instrument=instrument,
            interval_seconds=DAY,
        ),
        endpoint,
        label,
    )


REGISTRY: dict[str, Provider] = {
    "coinbase": provider(
        "coinbase",
        "BTC-USD",
        "https://api.exchange.coinbase.com/products/BTC-USD/candles",
        "Coinbase Exchange",
    ),
    "kraken": provider("kraken", "XBTUSD", "https://api.kraken.com/0/public/OHLC", "Kraken"),
}


class ProviderError(Exception):
    def __init__(self, code: ErrorCode):
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True)
class Batch:
    candles: tuple[Candle, ...]
    quarantined: tuple[datetime, ...]
    raw_hashes: tuple[str, ...]
    retrieved_at: datetime
    conflicting: tuple[datetime, ...] = ()


def normalize_batch_rows(
    pages: Iterable[object],
    window: MarketWindow,
    retrieved_at: datetime,
    kind: ProviderName,
) -> tuple[tuple[Candle, ...], tuple[datetime, ...], tuple[datetime, ...]]:
    allowed = set(window.starts(DAY))
    candles: dict[datetime, Candle] = {}
    rejected: set[datetime] = set()
    conflicts: set[datetime] = set()
    for packet in pages:
        if kind == "kraken":
            if not isinstance(packet, dict) or not isinstance(packet.get("error"), list):
                raise ProviderError(ErrorCode.SCHEMA)
            if packet["error"]:
                raise ProviderError(ErrorCode.RESPONSE)
            result = packet.get("result")
            if not isinstance(result, dict):
                raise ProviderError(ErrorCode.SCHEMA)
            keys = set(result) - {"last"}
            if len(keys) != 1:
                raise ProviderError(ErrorCode.SCHEMA)
            key = next(iter(keys))
            if key not in {"XXBTZUSD", "XBTUSD"}:
                raise ProviderError(ErrorCode.SCHEMA)
            packet = result[key]
            if not isinstance(packet, list) or len(packet) > MAX_RESPONSE_ROWS:
                raise ProviderError(ErrorCode.SCHEMA)
            # The endpoint includes a provisional final bar regardless of the since parameter.
            packet = packet[:-1]
        if not isinstance(packet, list) or len(packet) > MAX_RESPONSE_ROWS:
            raise ProviderError(ErrorCode.SCHEMA)
        for row in packet:
            expected = 6 if kind == "coinbase" else 8
            if not isinstance(row, list) or len(row) != expected or type(row[0]) is not int:
                raise ProviderError(ErrorCode.SCHEMA)
            if not 0 <= row[0] <= 4_102_444_800 or row[0] % DAY:
                raise ProviderError(ErrorCode.SCHEMA)
            start = datetime.fromtimestamp(row[0], UTC)
            if start not in allowed or start + timedelta(days=1) > retrieved_at:
                continue
            if kind == "coinbase":
                _, low, high, opening, close, volume = row
            else:
                _, opening, high, low, close, _, volume, _ = row
            try:
                candle = Candle(
                    start=start, low=low, high=high, open=opening, close=close, volume=volume
                )
            except ValidationError:
                rejected.add(start)
                continue
            if start in candles and candle != candles[start]:
                rejected.add(start)
                conflicts.add(start)
            candles[start] = candle
    return (
        tuple(candles[start] for start in sorted(candles.keys() - rejected)),
        tuple(sorted(rejected)),
        tuple(sorted(conflicts)),
    )


def normalize_rows(pages, window, retrieved_at, kind):
    candles, quarantined, _ = normalize_batch_rows(pages, window, retrieved_at, kind)
    return candles, quarantined


def retry_wait(value: str | None, now: datetime, attempt: int) -> float:
    if value and len(value) < 80:
        if value.isascii() and value.isdigit():
            return float(int(value))
        try:
            return max(0, (parsedate_to_datetime(value) - now).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return float(2**attempt)


class CandleProvider:
    def __init__(
        self,
        name: ProviderName | Provider,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        min_interval: float = REQUEST_PACE,
    ):
        self.source = REGISTRY[name] if isinstance(name, str) else name
        self.name = self.source.dataset.provider
        self.transport = transport
        self.clock = clock
        self.sleep = sleep
        self.monotonic = monotonic
        self.min_interval = max(min_interval, REQUEST_PACE)

    def fetch(
        self, window: MarketWindow, *, on_retry_after: Callable[[datetime], None] | None = None
    ) -> Batch:
        window = ProviderWindow(start=window.start, end=window.end)
        window.starts(DAY)
        pages = []
        raw_hashes = []
        deadline = self.monotonic() + REFRESH_BUDGET
        with self._client() as client:
            for params in self._pages(window):
                raw = self._request(client, params, deadline, on_retry_after)
                raw_hashes.append(sha256(raw).hexdigest())
                try:
                    pages.append(json.loads(raw, parse_float=Decimal))
                except (ValueError, RecursionError) as exc:
                    raise ProviderError(ErrorCode.SCHEMA) from exc
        retrieved = self.clock()
        candles, quarantined, conflicts = normalize_batch_rows(pages, window, retrieved, self.name)
        if self.monotonic() >= deadline:
            raise ProviderError(ErrorCode.TIMEOUT)
        return Batch(candles, quarantined, tuple(raw_hashes), retrieved, conflicts)

    def _client(self):
        return httpx.Client(
            transport=self.transport,
            verify=ssl.create_default_context(),
            timeout=httpx.Timeout(7, connect=5, pool=3),
            follow_redirects=False,
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "User-Agent": "CryptoRiskAI/0.1",
            },
        )

    def fetch_payload(self, params: dict, on_retry_after) -> tuple[object, str, datetime]:
        with self._client() as client:
            raw = self._request(
                client, params, self.monotonic() + REFRESH_BUDGET, on_retry_after, attempts=1
            )
        try:
            payload = json.loads(raw, parse_float=Decimal)
        except (ValueError, RecursionError) as exc:
            raise ProviderError(ErrorCode.SCHEMA) from exc
        return payload, sha256(raw).hexdigest(), self.clock()

    def _pages(self, window: MarketWindow) -> Iterable[dict[str, str | int]]:
        if self.name == "kraken":
            # Kraken serves a recent rolling window. Its last row is always provisional.
            yield {"pair": "XBTUSD", "interval": 1440, "since": int(window.start.timestamp()) - 1}
            return
        pages = math.ceil((window.end - window.start).days / 250)
        for page in range(pages):
            start = window.start + timedelta(days=250 * page)
            end = min(start + timedelta(days=250), window.end)
            yield {"start": start.isoformat(), "end": end.isoformat(), "granularity": DAY}

    def _request(
        self,
        client: httpx.Client,
        params: dict,
        deadline: float,
        on_retry_after,
        *,
        attempts=MAX_ATTEMPTS,
    ) -> bytes:
        for attempt in range(attempts):
            remaining = deadline - self.monotonic()
            if self.min_interval >= remaining:
                raise ProviderError(ErrorCode.TIMEOUT)
            self.sleep(self.min_interval)
            if self.monotonic() >= deadline:
                raise ProviderError(ErrorCode.TIMEOUT)
            delay = float(2**attempt)
            try:
                remaining = deadline - self.monotonic()
                timeout = httpx.Timeout(min(7, remaining), connect=min(5, remaining))
                with client.stream(
                    "GET", self.source.endpoint, params=params, timeout=timeout
                ) as response:
                    status = response.status_code
                    if status == 200:
                        if (
                            response.headers.get("content-encoding", "identity").lower()
                            != "identity"
                        ):
                            raise ProviderError(ErrorCode.RESPONSE)
                        if (
                            response.headers.get("content-type", "")
                            .partition(";")[0]
                            .strip()
                            .lower()
                            != "application/json"
                        ):
                            raise ProviderError(ErrorCode.SCHEMA)
                        body = bytearray()
                        for chunk in response.iter_bytes(chunk_size=65_536):
                            if self.monotonic() >= deadline:
                                raise ProviderError(ErrorCode.TIMEOUT)
                            if len(body) + len(chunk) > MAX_BYTES:
                                raise ProviderError(ErrorCode.RESPONSE)
                            body.extend(chunk)
                        return bytes(body)
                    limited = status == 429 or (status == 418 and self.name == "binance-vision")
                    if limited or status in {500, 502, 503, 504}:
                        code = ErrorCode.RATE_LIMIT if limited else ErrorCode.OUTAGE
                        now = self.clock()
                        retry_header = response.headers.get("retry-after")
                        delay = retry_wait(retry_header, now, attempt)
                        if on_retry_after and (limited or retry_header is not None):
                            bounded = min(delay, (MAX_SAFE_RETRY_AT - now).total_seconds())
                            on_retry_after(now + timedelta(seconds=bounded))
                    else:
                        # Redirects, access errors and invalid requests are terminal.
                        raise ProviderError(ErrorCode.RESPONSE)
            except httpx.ProxyError as exc:
                raise ProviderError(ErrorCode.NETWORK) from exc
            except httpx.TimeoutException:
                code = ErrorCode.TIMEOUT
            except httpx.NetworkError:
                code = ErrorCode.NETWORK
            except httpx.RequestError as exc:
                raise ProviderError(ErrorCode.RESPONSE) from exc
            LOGGER.warning("Market request failed (%s, %s)", self.name, code.value)
            if attempt + 1 == attempts or delay > MAX_RETRY_WAIT:
                raise ProviderError(code)
            if self.monotonic() + delay + self.min_interval >= deadline:
                raise ProviderError(code)
            self.sleep(delay)
        raise AssertionError("Request attempt budget exhausted")
