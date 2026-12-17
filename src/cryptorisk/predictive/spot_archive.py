"""Validate completed Binance Vision daily Spot archives against the closed grid."""

import csv
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
from zipfile import ZipFile

from cryptorisk.technical.binance_vision import normalize_page

ZIP_LIMIT = 4_000_000
DAY_MS = 86_400_000
SPOT_HOST = "https://data.binance.vision/data/spot/monthly/klines"


def _bounds(period, daily):
    if daily:
        day = date.fromisoformat(period)
        if day.isoformat() != period:
            raise ValueError("Invalid archive day")
        left = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
        return left, left + timedelta(days=1)
    left = datetime.fromisoformat(period + "-01").replace(tzinfo=UTC)
    if left.strftime("%Y-%m") != period:
        raise ValueError("Invalid archive month")
    return left, (left + timedelta(days=32)).replace(day=1)


def spot_address(asset, period, *, interval="1d", daily=False):
    if asset not in {"BTC", "ETH", "SOL"} or interval not in {"1h", "1d"}:
        raise ValueError("Unregistered Spot pair or archive interval")
    _bounds(period, daily)
    symbol = f"{asset}USDT"
    filename = f"{symbol}-{interval}-{period}.zip"
    host = SPOT_HOST.replace("/monthly/", "/daily/") if daily else SPOT_HOST
    return f"{host}/{symbol}/{interval}/{filename}", filename


def spot_bars(body, asset, period, received, companion, *, interval="1d", daily=False):
    _, filename = spot_address(asset, period, interval=interval, daily=daily)
    step = DAY_MS if interval == "1d" else DAY_MS // 24
    left, right = _bounds(period, daily)
    if right > received or not 0 < len(body) <= ZIP_LIMIT:
        raise ValueError("Incomplete Spot archive period or byte budget exceeded")
    digest = sha256(body).hexdigest()
    if companion is not None:
        fields = companion.decode("ascii").split()
        if len(fields) != 2 or fields[0].lower() != digest or fields[1].lstrip("*") != filename:
            raise ValueError("Spot checksum or filename mismatch")
    with ZipFile(BytesIO(body)) as package:
        members = package.infolist()
        if (
            len(members) != 1
            or members[0].filename != filename.removesuffix(".zip") + ".csv"
            or members[0].flag_bits & 1
            or not 0 < members[0].file_size <= ZIP_LIMIT
        ):
            raise ValueError("Unsafe or unexpected Spot archive member")
        with package.open(members[0]) as stream:
            expanded = stream.read(ZIP_LIMIT + 1)
    if len(expanded) > ZIP_LIMIT:
        raise ValueError("Expanded Spot archive exceeds the byte budget")
    start_ms, stop_ms = (int(t.timestamp()) * 1000 for t in (left, right))
    parsed = []
    # Binance Spot archive times from January 2025 are expressed in microseconds.
    scale = 1000 if left.year >= 2025 else 1
    for row in csv.reader(StringIO(expanded.decode("utf-8-sig")), strict=True):
        if len(row) != 12 or len(parsed) >= (stop_ms - start_ms) // step:
            raise ValueError("Unexpected Spot archive schema")
        opened, closed = int(row[0]), int(row[6])
        if opened % (step * scale) or closed != opened + step * scale - 1:
            raise ValueError("Invalid Spot archive timestamp precision or UTC grid")
        row[0], row[6] = opened // scale, closed // scale
        parsed.append(row)
    if not parsed:
        raise ValueError("Empty Spot archive")
    bars, invalid = normalize_page(parsed, start_ms, stop_ms, step, digest, received)
    if invalid:
        raise ValueError("Invalid or duplicate Spot archive observations")
    expected = {left + timedelta(milliseconds=i) for i in range(0, stop_ms - start_ms, step)}
    missing = sorted(expected - {b.start for b in bars})
    return bars, missing


def validate_spot(body, asset, period, received, companion, *, interval="1d"):
    bars, missing = spot_bars(body, asset, period, received, companion, interval=interval)
    left = datetime.fromisoformat(period + "-01").date()
    right = (left + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return (
        left.isoformat(),
        right.isoformat(),
        len(bars),
        [t.date().isoformat() if interval == "1d" else t.isoformat() for t in missing],
    )
