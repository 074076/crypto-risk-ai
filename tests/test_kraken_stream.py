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


def test_conflict_stays_unconfirmed_until_newer_trade():
    stream = KrakenStream()
    for price in ("10", "11", "10"):
        stream._accept(parse_ticks(packet(price), NOW)[0])
    assert [(tick.price, current) for tick, current in stream.view()[1]] == [(10, False)]
    stream.reconnect()
    stream._accept(parse_ticks(packet("10"), NOW)[0])
    assert not stream.view()[1][0][1]
    newer = NOW + timedelta(seconds=1)
    stream._accept(parse_ticks(packet("12", newer), newer)[0])
    assert stream.view()[1][0][1]


def test_stale_reconnection_snapshot_cannot_confirm():
    stream = KrakenStream()
    stream._accept(parse_ticks(packet("10"), NOW)[0])
    stream.reconnect()
    later = NOW + timedelta(minutes=1)
    for stamp in (NOW, NOW + timedelta(seconds=1)):
        frame = packet("10", stamp)
        frame["type"] = "snapshot"
        stream._accept(parse_ticks(frame, later)[0])
        assert not stream.view()[1][0][1]


def test_malformed_frames_are_ignored_before_valid_ticker():
    stream = KrakenStream(clock=lambda: NOW)
    ack = json.dumps(
        {
            "method": "subscribe",
            "success": True,
            "result": {"channel": "ticker", "symbol": "BTC/USD"},
        }
    )
    invalid_ack = json.loads(ack) | {"success": "true"}
    frames = iter(
        [
            "not JSON",
            b"\xff",
            "[]",
            json.dumps(invalid_ack),
            json.dumps(packet("99", NOW + timedelta(seconds=1))),
            ack,
            json.dumps(packet("10")),
        ]
    )

    class Socket:
        def recv(self, *, timeout):
            frame = next(frames, None)
            if frame is None:
                stream._stop.set()
                return "{}"
            return frame

    stream._receive(Socket())
    assert stream.view()[1][0][0].price == 10
    assert not parse_ticks(None, NOW)
    assert not parse_ticks({"channel": "ticker", "type": "snapshot", "data": [None]}, NOW)


def test_repeated_short_lived_connections_exhaust_retry_budget():
    from contextlib import contextmanager
    from threading import Event

    exhausted = Event()
    attempts = []

    @contextmanager
    def connector(*args, **kwargs):
        attempts.append(1)
        frames = iter(
            [
                *[
                    {
                        "method": "subscribe",
                        "success": True,
                        "result": {"channel": "ticker", "symbol": sym},
                    }
                    for sym in SYMBOLS
                ],
                *[packet("10", symbol=sym) for sym in SYMBOLS],
            ]
        )

        class Socket:
            def send(self, message):
                pass

            def recv(self, *, timeout):
                frame = next(frames, None)
                if frame is None:
                    if len(attempts) == 8:
                        exhausted.set()
                    raise OSError("short-lived disconnect")
                return json.dumps(frame)

        yield Socket()

    stream = KrakenStream(connector, clock=lambda: NOW, backoff=0.001)
    try:
        stream.start()
        assert exhausted.wait(2)
        assert not stream._stop.wait(0.25)
        assert stream.view()[0] == "Retry limit reached"
        assert len(attempts) == 8
    finally:
        stream.close()
