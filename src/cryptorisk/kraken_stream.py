"""Shared, memory-only Kraken spot ticker for authorized local evaluation."""

import atexit
import json
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from threading import Event, RLock, Thread
from time import monotonic

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

ENDPOINT = "wss://ws.kraken.com/v2"
SYMBOLS = ("BTC/USD", "ETH/USD")
STALE_AFTER = timedelta(seconds=20)
HEARTBEAT_TIMEOUT = 15
MAX_RECONNECT_ATTEMPTS = 8
STABLE_CONNECTION_SECONDS = 30
SUBSCRIBE = json.dumps(
    {
        "method": "subscribe",
        "params": {
            "channel": "ticker",
            "symbol": list(SYMBOLS),
            "event_trigger": "trades",
            "snapshot": True,
        },
    }
)


@dataclass(frozen=True)
class Tick:
    symbol: str
    price: Decimal
    source: datetime
    received: datetime

    def stale(self, now: datetime) -> bool:
        return max(now - self.source, now - self.received) > STALE_AFTER


def parse_ticks(packet: object, received: datetime) -> tuple[Tick, ...]:
    if not isinstance(packet, dict):
        return ()
    if packet.get("channel") != "ticker" or packet.get("type") not in ("snapshot", "update"):
        return ()
    items = packet.get("data")
    if not isinstance(items, list) or len(items) > len(SYMBOLS):
        return ()
    ticks = []
    for row in items:
        try:
            if row["symbol"] not in SYMBOLS or isinstance(row["last"], bool):
                continue
            price = Decimal(str(row["last"]))
            timestamp = datetime.fromisoformat(row["timestamp"])
            if timestamp.utcoffset() != timedelta(0) or timestamp > received + timedelta(seconds=5):
                continue
            if price.is_finite() and price > 0:
                ticks.append(Tick(row["symbol"], price, timestamp, received))
        except (KeyError, ValueError, TypeError, InvalidOperation):
            continue
    return tuple(ticks)


class KrakenStream:
    def __init__(self, connector=connect, *, clock=lambda: datetime.now(UTC), backoff=1.0):
        self._connector = connector
        self._clock = clock
        self._lock = RLock()
        self._stop = Event()
        self._reconnect = Event()
        self._thread = None
        self._ticks: dict[str, Tick] = {}
        self._confirmed: set[str] = set()
        self._conflicted: set[str] = set()
        self._status = "Connecting"
        self._backoff = backoff

    def start(self):
        with self._lock:
            if self._thread is None and not self._stop.is_set():
                self._thread = Thread(target=self._run, daemon=True, name="kraken-ticker")
                self._thread.start()

    def reconnect(self):
        with self._lock:
            self._status = "Reconnecting"
            self._confirmed.clear()
            self._reconnect.set()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=8)

    def view(self):
        with self._lock:
            return self._status, tuple(
                (self._ticks[symbol], symbol in self._confirmed)
                for symbol in SYMBOLS
                if symbol in self._ticks
            )

    def _run(self):
        delay = self._backoff
        failures = 0
        while not self._stop.is_set():
            with self._lock:
                self._confirmed.clear()
                self._reconnect.clear()
            subscribed_at = None
            try:
                with self._connector(
                    ENDPOINT,
                    ssl=ssl.create_default_context(),
                    open_timeout=5,
                    close_timeout=1,
                    max_size=65536,
                    max_queue=8,
                    ping_interval=10,
                    ping_timeout=5,
                ) as socket:
                    socket.send(SUBSCRIBE)
                    subscribed_at = monotonic()
                    self._receive(socket)
            except (OSError, WebSocketException, TimeoutError, ValueError):
                pass
            with self._lock:
                if (
                    subscribed_at is not None
                    and monotonic() - subscribed_at >= STABLE_CONNECTION_SECONDS
                    and self._confirmed == set(SYMBOLS)
                ):
                    delay = self._backoff
                    failures = 0
                self._confirmed.clear()
                failures += 1
                self._status = (
                    "Retry limit reached" if failures >= MAX_RECONNECT_ATTEMPTS else "Reconnecting"
                )
            if failures >= MAX_RECONNECT_ATTEMPTS:
                while not self._stop.is_set() and not self._reconnect.wait(0.25):
                    pass
                delay = self._backoff
                failures = 0
                continue
            self._stop.wait(delay)
            delay = min(delay * 2, 30)
        with self._lock:
            self._status = "Stopped"

    def _receive(self, socket):
        acknowledged = set()
        deadline = monotonic() + HEARTBEAT_TIMEOUT
        while not (self._stop.is_set() or self._reconnect.is_set()):
            remaining = deadline - monotonic()
            if remaining <= 0:
                return
            try:
                packet = json.loads(socket.recv(timeout=min(1, remaining)), parse_float=Decimal)
            except (TimeoutError, ValueError, RecursionError):
                continue
            if not isinstance(packet, dict):
                continue
            if packet.get("method") == "subscribe":
                result = packet.get("result")
                if packet.get("success") is False:
                    return
                if packet.get("success") is not True or not isinstance(result, dict):
                    continue
                if result.get("symbol") in SYMBOLS and result.get("channel") == "ticker":
                    acknowledged.add(result["symbol"])
                    if acknowledged == set(SYMBOLS):
                        deadline = monotonic() + HEARTBEAT_TIMEOUT
                continue
            if acknowledged == set(SYMBOLS) and packet.get("channel") in ("heartbeat", "ticker"):
                deadline = monotonic() + HEARTBEAT_TIMEOUT
            with self._lock:
                if self._reconnect.is_set():
                    return
                for tick in parse_ticks(packet, self._clock()):
                    if tick.symbol not in acknowledged:
                        continue
                    self._accept(tick)
                self._status = (
                    "Streaming" if self._confirmed == set(SYMBOLS) else "Awaiting fresh quotes"
                )

    def _accept(self, tick: Tick):
        symbol = tick.symbol
        previous = self._ticks.get(symbol)
        if previous and tick.source < previous.source:
            return
        if previous and tick.source == previous.source:
            if tick.price != previous.price:
                self._conflicted.add(symbol)
                self._confirmed.discard(symbol)
            elif symbol not in self._conflicted and not tick.stale(tick.received):
                self._confirmed.add(symbol)
            return
        self._ticks[symbol] = tick
        self._conflicted.discard(symbol)
        if tick.stale(tick.received):
            self._confirmed.discard(symbol)
        else:
            self._confirmed.add(symbol)


def start_kraken_stream() -> KrakenStream:
    stream = KrakenStream()
    stream.start()
    atexit.register(stream.close)
    return stream
