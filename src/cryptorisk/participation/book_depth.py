"""Archived price-distance liquidity. This feed does not contain level-two books."""

import csv
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
from statistics import median
from zipfile import ZipFile

from cryptorisk.participation.contracts import number
from cryptorisk.participation.sources import HOST, MAX_FILE, PERMISSION, SYMBOLS

FEED = "book depth"


def address(asset, period):
    day = date.fromisoformat(period)
    if asset not in SYMBOLS or day.isoformat() != period:
        raise ValueError("Unapproved depth instrument or period")
    symbol = SYMBOLS[asset]
    stem = f"{symbol}-bookDepth-{period}"
    return f"{HOST}/daily/bookDepth/{symbol}/{stem}.zip", stem


@dataclass(frozen=True)
class DepthDay:
    asset: str
    source: str
    fingerprint: str
    received: datetime
    start: datetime
    end: datetime
    first: datetime
    last: datetime
    pairs: int
    sampled: int
    bid_notional: Decimal
    ask_notional: Decimal

    def __post_init__(self):
        if (
            self.source != address(self.asset, self.start.date().isoformat())[0]
            or not self.start <= self.first <= self.last < self.end <= self.received
            or self.end - self.start != timedelta(days=1)
            or not 1 <= self.pairs <= self.sampled <= 80_000
            or len(self.fingerprint) != 64
            or any(c not in "0123456789abcdef" for c in self.fingerprint)
            or min(number(self.bid_notional), number(self.ask_notional)) < 0
        ):
            raise ValueError("Invalid published depth summary")

    def witness(self):
        from cryptorisk.intelligence.universe import Witness

        return Witness(
            f"binance:um:{self.asset}USDT:book-depth",
            self.source,
            self.fingerprint,
            self.end,
            self.received,
            None,
            PERMISSION,
            "paired-1-percent-bands-v1",
            self.fingerprint,
        )


def parse(body, checksum, asset, period, received):
    source, stem = address(asset, period)
    digest = sha256(body).hexdigest()
    if (
        not checksum
        or len(checksum) > 512
        or checksum.decode("ascii").split() != [digest, stem + ".zip"]
        or not 0 < len(body) <= MAX_FILE
    ):
        raise ValueError("Official depth archive checksum mismatch")
    start = datetime.fromisoformat(period).replace(tzinfo=UTC)
    end = start + timedelta(days=1)
    if received < end:
        raise ValueError("A complete UTC depth partition is required")
    with ZipFile(BytesIO(body)) as zipped:
        members = zipped.infolist()
        if (
            len(members) != 1
            or members[0].filename != stem + ".csv"
            or members[0].flag_bits & 1
            or not 0 < members[0].file_size <= MAX_FILE
        ):
            raise ValueError("Unexpected depth ZIP member")
        with zipped.open(members[0]) as stream:
            raw = stream.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError("Expanded depth archive exceeds its budget")
    reader = csv.reader(StringIO(raw.decode("utf-8-sig")), strict=True)
    if next(reader, None) != ["timestamp", "percentage", "depth", "notional"]:
        raise ValueError("Unknown order-book distance schema")
    samples = {}
    for count, row in enumerate(reader, 1):
        if len(row) != 4 or count > 80_000 or any(len(item) > 100 for item in row):
            raise ValueError("Malformed or oversized depth file")
        stamp = datetime.fromisoformat(row[0]).replace(tzinfo=UTC)
        distance, quantity, notional = map(number, row[1:])
        if (
            row[0] != stamp.strftime("%Y-%m-%d %H:%M:%S")
            or not start <= stamp < end
            or distance not in {-5, -4, -3, -2, -1, Decimal("-.20"), Decimal(".20"), 1, 2, 3, 4, 5}
            or min(quantity, notional) < 0
        ):
            raise ValueError("Depth timestamp, distance or units are outside the source contract")
        bands = samples.setdefault(stamp, {})
        if distance in bands:
            raise ValueError("Duplicate same-time depth band")
        bands[distance] = notional
    paired = sorted(
        (t, bands[-1], bands[1]) for t, bands in samples.items() if {-1, 1} <= bands.keys()
    )
    if not paired:
        raise ValueError("No synchronized ±1% distance observations")
    return DepthDay(
        asset,
        source,
        digest,
        received,
        start,
        end,
        paired[0][0],
        paired[-1][0],
        len(paired),
        len(samples),
        median(row[1] for row in paired),
        median(row[2] for row in paired),
    )
