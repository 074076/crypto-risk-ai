"""Validate completed Binance Vision daily Spot archives against the closed grid."""

import csv
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
from zipfile import ZipFile

from cryptorisk.technical.binance_vision import normalize_page

ZIP_LIMIT = 4_000_000
DAY_MS = 86_400_000
SPOT_HOST = "https://data.binance.vision/data/spot/monthly/klines"


def spot_address(asset, period):
    if asset not in {"BTC", "ETH", "SOL"} or len(period) != 7:
        raise ValueError("Unregistered Spot pair or archive month")
    left = datetime.fromisoformat(period + "-01").replace(tzinfo=UTC)
    if left.strftime("%Y-%m") != period:
        raise ValueError("Invalid archive month")
    symbol = f"{asset}USDT"
    filename = f"{symbol}-1d-{period}.zip"
    return f"{SPOT_HOST}/{symbol}/1d/{filename}", filename


def validate_spot(body, asset, period, received, companion):
    _, filename = spot_address(asset, period)
    left = datetime.fromisoformat(period + "-01").replace(tzinfo=UTC)
    right = (left + timedelta(days=32)).replace(day=1)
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
        if len(row) != 12 or len(parsed) >= 31:
            raise ValueError("Unexpected daily Spot archive schema")
        opened, closed = int(row[0]), int(row[6])
        if opened % (DAY_MS * scale) or closed != opened + DAY_MS * scale - 1:
            raise ValueError("Invalid Spot archive timestamp precision or UTC grid")
        row[0], row[6] = opened // scale, closed // scale
        parsed.append(row)
    if not parsed:
        raise ValueError("Empty Spot archive")
    bars, invalid = normalize_page(parsed, start_ms, stop_ms, DAY_MS, digest, received)
    if invalid:
        raise ValueError("Invalid or duplicate Spot archive observations")
    expected = {left + timedelta(days=i) for i in range((right - left).days)}
    missing = sorted(expected - {b.start for b in bars})
    return (
        left.date().isoformat(),
        (right - timedelta(days=1)).date().isoformat(),
        len(bars),
        [t.date().isoformat() for t in missing],
    )
