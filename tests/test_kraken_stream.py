import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from cryptorisk.kraken_stream import ENDPOINT, SYMBOLS, KrakenStream, parse_ticks

NOW = datetime(2026, 12, 10, tzinfo=UTC)


def packet(price, stamp=NOW, symbol="BTC/USD"):
    return {
        "channel": "ticker",
        "type": "update",
        "data": [{"last": price, "timestamp": stamp.isoformat(), "symbol": symbol}],
    }


def test_tick_validation_and_age():
    (tick,) = parse_ticks(packet("42.123456789"), NOW)
    assert tick.price == Decimal("42.123456789")
    assert not tick.stale(NOW) and tick.stale(NOW + timedelta(seconds=21))
    assert not parse_ticks(packet("NaN"), NOW)
    assert not parse_ticks(packet("1", symbol="BTC/USDT"), NOW)
    assert not parse_ticks(packet("1", stamp=NOW + timedelta(seconds=7)), NOW)


def test_subscription_ordering_and_reconnection_state():
    acknowledgements = [
        {"method": "subscribe", "success": True, "result": {"channel": "ticker", "symbol": s}}
        for s in SYMBOLS
    ]
    subscription = [
        *acknowledgements,
        packet("10"),
        packet("20", symbol="ETH/USD"),
        packet("99", stamp=NOW - timedelta(seconds=1)),
        packet("99"),
        packet("10"),
    ]
    stream = KrakenStream(clock=lambda: NOW)

    class Socket:
        def __init__(self, messages):
            self.messages = iter(messages)

        def recv(self, *, timeout):
            message = next(self.messages, None)
            if message is None:
                stream.reconnect()
                return "{}"
            return json.dumps(message)

    stream._receive(Socket(subscription))
    status, ticks = stream.view()
    assert status == "Reconnecting"
    assert [tick.price for tick, _ in ticks] == [Decimal("10"), Decimal("20")]
    assert not any(confirmed for _, confirmed in ticks)
    stream._reconnect.clear()
    stream._receive(Socket([*acknowledgements, packet("11", stamp=NOW + timedelta(seconds=1))]))
    assert stream.view()[1][0][0].price == Decimal("11")


def test_connection_retries_and_shutdown():
    from contextlib import contextmanager
    from threading import Event

    subscribed = Event()
    attempts = []

    @contextmanager
    def connect(endpoint, **kwargs):
        assert endpoint == ENDPOINT and kwargs["max_size"] == 65536
        attempts.append(endpoint)
        if len(attempts) == 1:
            raise OSError("interrupted")

        class Socket:
            def send(self, message):
                assert json.loads(message)["params"]["symbol"] == list(SYMBOLS)
                subscribed.set()

            def recv(self, *, timeout):
                stream._stop.wait(timeout)
                raise TimeoutError

        yield Socket()

    stream = KrakenStream(connect, backoff=0.01)
    try:
        stream.start()
        stream.start()
        assert subscribed.wait(3)
        assert len(attempts) == 2
    finally:
        stream.close()
    assert stream.view()[0] == "Stopped"


def test_retry_limit_parks_worker_until_operator_requests_reconnect():
    from threading import Event

    exhausted = Event()
    resumed = Event()
    attempts = []

    def offline(*args, **kwargs):
        attempts.append(1)
        if len(attempts) == 8:
            exhausted.set()
        if len(attempts) == 9:
            resumed.set()
        raise OSError("offline")

    stream = KrakenStream(offline, backoff=0.001)
    try:
        stream.start()
        assert exhausted.wait(2)
        assert not resumed.wait(0.3)
        assert stream.view()[0] == "Retry limit reached"
        stream.reconnect()
        assert resumed.wait(2)
    finally:
        stream.close()
