"""Fixed official sources, bounded imports, and shared no-key acquisitions."""

import csv
import json
import re
import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import StringIO
from pathlib import Path
from threading import RLock
from time import monotonic

import httpx

from cryptorisk.macro.contracts import Dataset, Observation, Receipt
from cryptorisk.macro.registry import ALFRED_URL, ECB_KEY, SERIES, WDI_INDICATOR
from cryptorisk.onchain.contracts import decimal, midnight, utc
from cryptorisk.providers import retry_wait
from cryptorisk.quota import ProviderQuota

MAX_BYTES = 4_000_000
MAX_ROWS = 30_000
TTL = timedelta(hours=1)
PACE = timedelta(seconds=2)
EARLIEST_VINTAGE = "1776-07-04"
LATEST_VINTAGE = "9999-12-31"
FISCAL_YEARS = tuple(range(1962, 2016))
OMB_META = (
    "Source Category Code",
    "Source category name",
    "Source subcategory",
    "Source subcategory name",
    "Agency code",
    "Agency name",
    "Bureau code",
    "Bureau name",
    "Account code",
    "Account name",
    "Treasury Agency code",
    "On- or off-budget",
)
ECB_DIMS = dict(
    zip(
        (
            "FREQ",
            "REF_AREA",
            "CURRENCY",
            "PROVIDER_FM",
            "INSTRUMENT_FM",
            "PROVIDER_FM_ID",
            "DATA_TYPE_FM",
        ),
        ("B", "U2", "EUR", "4F", "KR", "DFR", "LEV"),
        strict=True,
    )
)


def archive_name(key: str, vintages=False):
    if vintages:
        return f"{key}-vintages.json"
    if key == "OMB_FY17_RECEIPTS":
        return "receipts.csv"
    if key.startswith("WDI_GDP_"):
        return "wdi_data_long_subset.csv"
    return f"{key}.csv"


def _date(value) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
        raise ValueError("Invalid date format")
    return date.fromisoformat(value)


def _csv(body):
    rows = csv.reader(StringIO(body.decode("utf-8-sig")), strict=True)
    head = tuple(next(rows, ()))
    if not head or len(head) > 128 or len(head) != len(set(head)):
        raise ValueError("Invalid CSV header")
    for n, row in enumerate(rows):
        if n >= MAX_ROWS or len(row) != len(head) or any(len(c) > 512 for c in row):
            raise ValueError("CSV row shape or resource budget exceeded")
        yield dict(zip(head, row, strict=True))


def _scaled(value, spec):
    from decimal import localcontext

    with localcontext() as ctx:
        ctx.prec = 96
        return decimal(value, signed=True) * spec.multiplier


def _omb(data, spec, receipt):
    actual = dict.fromkeys(FISCAL_YEARS, 0)
    keys = set()
    for item in _csv(data):
        header = (
            *OMB_META,
            *(str(i) for i in range(1962, 1977)),
            "TQ",
            *(str(i) for i in range(1977, 2022)),
        )
        if tuple(item) != header or item["On- or off-budget"] not in {"On-budget", "Off-budget"}:
            raise ValueError("Unverified OMB receipts schema")
        key = tuple(
            item[h]
            for h in OMB_META
            if "code" in h.lower()
            or h
            in {
                "Source subcategory",
                "On- or off-budget",
            }
        )
        if key in keys:
            raise ValueError("Duplicate OMB receipt account scope")
        keys.add(key)
        for year in FISCAL_YEARS:
            raw = item[str(year)]
            if not re.fullmatch(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)", raw, re.ASCII) or len(raw) > 20:
                raise ValueError("Invalid OMB historical value")
            actual[year] += int(raw.replace(",", ""))
    if not keys:
        raise ValueError("Empty OMB receipts dataset")
    return Dataset(
        spec,
        receipt,
        tuple(
            Observation(
                spec, date(y - 1, 7 if y <= 1976 else 10, 1), spec.multiplier * amount, receipt
            )
            for y, amount in actual.items()
        ),
        "snapshot",
    )


def _wdi(data, spec, receipt):
    code = spec.key.rsplit("_", 1)[-1]
    dates = set()
    rows = []
    missing = set()
    for item in _csv(data):
        if tuple(item) != (
            "Year",
            "Country.Name",
            "Country.Code",
            "Indicator.Code",
            "Indicator.Value",
        ):
            raise ValueError("Unverified World Bank WDI archive schema")
        if item["Country.Code"] != code or item["Indicator.Code"] != WDI_INDICATOR:
            continue
        if item["Country.Name"] != spec.label.split(" nominal GDP")[0]:
            raise ValueError("World Bank country identity mismatch")
        year = item["Year"]
        if not re.fullmatch(r"20[0-9]{2}", year, re.ASCII):
            raise ValueError("Invalid WDI annual label")
        day = date(int(year), 1, 1)
        if day in dates or midnight(spec.period(day)[1]) > receipt.acquired:
            raise ValueError("Duplicate or incomplete WDI year")
        dates.add(day)
        value = item["Indicator.Value"]
        if value in {"", "NA", ".."}:
            missing.add(day)
        else:
            rows.append(Observation(spec, day, _scaled(value, spec), receipt))
    if not rows:
        raise ValueError("No eligible WDI nominal GDP observations")
    return Dataset(
        spec, receipt, tuple(sorted(rows, key=lambda r: r.day)), "snapshot", frozenset(missing)
    )


def _series_csv(data, spec, receipt):
    parsed = []
    missing = set()
    seen = set()
    for item in _csv(data):
        if spec.provider == "ECB":
            if (
                item.get("KEY") != ECB_KEY.replace("/", ".")
                or item.get("UNIT") != "PCPA"
                or item.get("UNIT_MULT") != "0"
                or any(item.get(k) != v for k, v in ECB_DIMS.items())
            ):
                raise ValueError("ECB series dimensions do not match the deposit facility")
            stamp, value = item.get("TIME_PERIOD"), item.get("OBS_VALUE")
            if item.get("OBS_STATUS") not in {None, "", "A"}:
                value = "."
        else:
            if tuple(item) != ("observation_date", spec.key) and tuple(item) != ("DATE", spec.key):
                raise ValueError("FRED series header does not match the requested identifier")
            stamp, value = tuple(item.values())
        day = _date(stamp)
        if day in seen or not 1900 <= day.year <= receipt.acquired.year:
            raise ValueError("Duplicate or implausible series date")
        seen.add(day)
        _, stop = spec.period(day)
        if midnight(stop) > receipt.acquired:
            if day > receipt.acquired.date():
                raise ValueError("Future observation")
            continue
        if value in (".", ""):
            missing.add(day)
        else:
            parsed.append(Observation(spec, day, _scaled(value, spec), receipt))
    if not parsed and not missing:
        raise ValueError("No eligible observations")
    return Dataset(
        spec, receipt, tuple(sorted(parsed, key=lambda r: r.day)), "snapshot", frozenset(missing)
    )


def _unique_json(pairs):
    output = dict(pairs)
    if len(output) != len(pairs):
        raise ValueError("Duplicate JSON keys")
    return output


def _vintages(data, spec, receipt):
    # Restrict imports to complete observation-vintage responses with the full real-time
    # request window, since a clipped window can falsely imply a first release.
    result = json.loads(data, object_pairs_hook=_unique_json)
    if isinstance(result, dict) and set(result) == {"series_id", "response"}:
        if result["series_id"] != spec.key:
            raise ValueError("Attested ALFRED request series does not match the selected identity")
        receipt = replace(receipt, series_identity=spec.key)
        result = result["response"]
    if not isinstance(result, dict) or (
        result.get("realtime_start"),
        result.get("realtime_end"),
        result.get("output_type"),
        result.get("units"),
        result.get("offset"),
    ) != (EARLIEST_VINTAGE, LATEST_VINTAGE, 1, "lin", 0):
        raise ValueError("ALFRED requires complete raw levels and an untruncated real-time window")
    if "series_id" in result and result["series_id"] != spec.key:
        raise ValueError("ALFRED response series does not match the selected identity")
    details = result.get("observations")
    if (
        not isinstance(details, list)
        or not 0 < len(details) <= MAX_ROWS
        or type(result.get("count")) is not int
        or len(details) != result["count"]
    ):
        raise ValueError("ALFRED response incomplete or exceeds the vintage budget")
    unique = set()
    observations = []
    for row in details:
        if not isinstance(row, dict) or set(row) != {
            "date",
            "value",
            "realtime_start",
            "realtime_end",
        }:
            raise ValueError("Invalid ALFRED row")
        day, start, stop = (_date(row[k]) for k in ("date", "realtime_start", "realtime_end"))
        if (day, start) in unique or start < day:
            raise ValueError("Duplicate or future-vintage observation")
        unique.add((day, start))
        value = row["value"]
        observations.append(
            Observation(
                spec,
                day,
                None if value == "." else _scaled(value, spec),
                receipt,
                vintage=start,
                vintage_end=stop,
                withdrawn=value == ".",
            )
        )
    prior = {}
    for row in sorted(observations, key=lambda r: (r.day, r.vintage)):
        previous = prior.get(row.day)
        if previous and previous.vintage_end >= row.vintage:
            raise ValueError("Overlapping ALFRED intervals")
        prior[row.day] = row
    return Dataset(spec, receipt, tuple(observations), "vintages")


def read_archive(
    data: bytes,
    key: str,
    acquired: datetime,
    *,
    permitted: bool,
    filename: str | None = None,
    attested=False,
    vintages=False,
) -> Dataset:
    if not permitted or key not in SERIES or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Source lacks permission or data exceeds the byte budget")
    spec = SERIES[key]
    expected_names = {archive_name(key, vintages)}
    if key == "ECB_DFR":
        expected_names.add("data.csv")
    if (
        filename is not None
        and (filename not in expected_names or not attested)
        or vintages
        and (spec.provider != "FRED" or filename is None)
    ):
        raise ValueError("A matching attested official filename is required")
    receipt = Receipt(
        utc(acquired),
        ALFRED_URL if vintages else spec.source,
        sha256(data).hexdigest(),
        "imported" if filename else "direct",
        spec.rights,
        attested,
    )
    if vintages:
        return _vintages(data, spec, receipt)
    if spec.provider == "OMB":
        return _omb(data, spec, receipt)
    if spec.provider == "World Bank WDI":
        return _wdi(data, spec, receipt)
    return _series_csv(data, spec, receipt)


MAX_BATCH_FILES = 20
MAX_BATCH_BYTES = 16_000_000


def read_batch(files, received, *, permitted: bool):
    """Admit separately identified CSVs and ALFRED imports with independent receipts."""
    if not permitted or not 0 < len(files) <= MAX_BATCH_FILES:
        raise ValueError("Permission and 1–20 official files are required")
    if sum(len(data) for _, data in files) > MAX_BATCH_BYTES:
        raise ValueError("The combined import is limited to 16 MB")
    if len({name for name, _ in files}) != len(files):
        raise ValueError("Duplicate filenames are ambiguous")
    datasets, errors = [], []
    for name, data in files:
        candidates = [
            (key, vintage)
            for key, spec in SERIES.items()
            for vintage in ((False, True) if spec.provider == "FRED" else (False,))
            if archive_name(key, vintage) == name
            or (key == "ECB_DFR" and not vintage and name == "data.csv")
        ]
        if not candidates:
            errors.append((name, "Unregistered series filename"))
            continue
        for key, vintage in candidates:
            try:
                datasets.append(
                    read_archive(
                        data,
                        key,
                        received(),
                        permitted=True,
                        filename=name,
                        attested=True,
                        vintages=vintage,
                    )
                )
            except (ValueError, UnicodeError, csv.Error, RecursionError) as error:
                errors.append((key, str(error)))
    return tuple(datasets), tuple(errors)


class PublicService:
    """No caller-provided destinations. Shared pacing persists only timing metadata."""

    def __init__(self, directory: Path, *, clock=lambda: datetime.now(UTC), transport=None):
        self.clock = clock
        self.transport = transport
        self.quota = ProviderQuota(directory)
        self.cache = {}
        self.lock = RLock()

    def fetch(self, provider, key, url, decode, *, permitted):
        from cryptorisk.macro.events import BILLS, GPO

        approved = (
            key in SERIES
            and (provider, url) == (SERIES[key].provider, SERIES[key].source)
            or key in BILLS
            and (provider, url) == (GPO, BILLS[key].url)
        )
        if not permitted or not approved:
            return None, "Local permission and an approved fixed route are required."
        with self.lock:
            now = utc(self.clock())
            cached = self.cache.get(key)
            if cached is not None and timedelta() <= now - cached[0] < TTL:
                return cached[1], None
            try:
                if self.quota.reserve_endpoint(provider, key, now, PACE, shared_spacing=PACE):
                    return None, "Shared source cooldown is active."
                with httpx.Client(
                    timeout=httpx.Timeout(10), follow_redirects=False, transport=self.transport
                ) as client:
                    with client.stream("GET", url) as response:
                        if response.status_code in {429, 503} or response.headers.get(
                            "Retry-After"
                        ):
                            seconds = min(
                                retry_wait(response.headers.get("Retry-After"), now, 4),
                                (datetime(9999, 1, 1, tzinfo=UTC) - now).total_seconds(),
                            )
                            self.quota.extend(provider, now + timedelta(seconds=seconds))
                        response.raise_for_status()
                        started = monotonic()
                        payload = bytearray()
                        for chunk in response.iter_bytes(chunk_size=65_536):
                            if len(payload) + len(chunk) > MAX_BYTES or monotonic() - started > 22:
                                raise ValueError("Archive transfer limit exceeded")
                            payload.extend(chunk)
                received = utc(self.clock())
                result = decode(bytes(payload), received)
            except httpx.ProxyError:
                return None, "Cloud proxy could not connect before an upstream response."
            except httpx.HTTPStatusError as error:
                return None, f"Upstream HTTP {error.response.status_code}."
            except (httpx.RequestError, OSError, sqlite3.Error):
                return None, "Network or shared quota unavailable."
            except (ValueError, UnicodeError, csv.Error, RecursionError) as invalid:
                return None, f"Official response rejected · {invalid}"
            if len(self.cache) >= 8:
                del self.cache[min(self.cache, key=lambda name: self.cache[name][0])]
            self.cache[key] = (received, result)
            return result, None

    def series(self, key, *, permitted):
        spec = SERIES.get(key)
        if spec is None:
            return None, "Unapproved source series."
        return self.fetch(
            spec.provider,
            key,
            spec.source,
            lambda payload, stamp: read_archive(payload, key, stamp, permitted=True),
            permitted=permitted,
        )
