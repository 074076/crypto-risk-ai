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


def parse_ticks(packet: dict, received: datetime) -> tuple[Tick, ...]:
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
                    self._receive(socket)
            except (OSError, WebSocketException, TimeoutError, ValueError):
                pass
            with self._lock:
                if self._confirmed == set(SYMBOLS):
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
            except TimeoutError:
                continue
            if not isinstance(packet, dict):
                continue
            if packet.get("method") == "subscribe":
                result = packet.get("result")
                if not packet.get("success") or not isinstance(result, dict):
                    return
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
                    previous = self._ticks.get(tick.symbol)
                    if previous is None or tick.source > previous.source:
                        self._ticks[tick.symbol] = tick
                        self._confirmed.add(tick.symbol)
                    elif tick.source == previous.source and tick.price == previous.price:
                        self._confirmed.add(tick.symbol)
                if self._confirmed == set(SYMBOLS):
                    self._status = "Streaming"


def start_kraken_stream() -> KrakenStream:
    stream = KrakenStream()
    stream.start()
    atexit.register(stream.close)
    return stream
