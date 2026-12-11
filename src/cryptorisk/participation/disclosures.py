"""Strict user-supplied CFTC TFF futures-only JSON snapshots."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from cryptorisk.participation.contracts import ZERO, Clock, Instrument, Kind, Receipt, number
from cryptorisk.participation.institutional import Positioning

COT_URL = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
COT_EXPORT = (
    COT_URL
    + "?cftc_contract_market_code=133741&%24limit=500&%24order=report_date_as_yyyy_mm_dd%20DESC"
)
COT_DOCS = "https://publicreporting.cftc.gov/stories/s/Commitments-of-Traders/r4w3-av2u/"
CME_BTC = Instrument(
    "133741", "CME", "BTC", "USD", "USD", "USD", Kind.FUTURES_BOOK, None, "contracts"
)
COT_FIELDS = {
    "dealer": (
        "dealer_positions_long_all",
        "dealer_positions_short_all",
        "dealer_positions_spread_all",
    ),
    "asset manager": (
        "asset_mgr_positions_long",
        "asset_mgr_positions_short",
        "asset_mgr_positions_spread",
    ),
    "leveraged funds": (
        "lev_money_positions_long",
        "lev_money_positions_short",
        "lev_money_positions_spread",
    ),
    "other reportable": (
        "other_rept_positions_long",
        "other_rept_positions_short",
        "other_rept_positions_spread",
    ),
    "nonreportable": ("nonrept_positions_long_all", "nonrept_positions_short_all", None),
}


def cot_import(body, received, *, official_futures_only: bool):
    if not official_futures_only or not 0 < len(body) <= 2_000_000:
        raise ValueError("Official TFF Futures Only attestation and file limit required")
    try:
        rows = json.loads(body)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid CFTC JSON") from exc
    if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
        raise ValueError("Expected a bounded official response")
    digest = sha256(body).hexdigest()
    receipt = Receipt(
        COT_EXPORT,
        "imported",
        "CFTC public report · user-attested local research",
        received,
        digest,
    )
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("cftc_contract_market_code") != CME_BTC.symbol:
            raise ValueError("Only the scoped CME Bitcoin contract-market code is supported")
        if row.get("market_and_exchange_names") != "BITCOIN - CHICAGO MERCANTILE EXCHANGE":
            raise ValueError("CFTC market identity mismatch")
        if row.get("futonly_or_combined") != "FutOnly":
            raise ValueError("An explicit futures-only CFTC report type is required")
        try:
            report_id = row["id"]
            if not isinstance(report_id, str) or not report_id or len(report_id) > 120:
                raise ValueError("Missing official CFTC report identifier")
            timestamp = datetime.fromisoformat(row["report_date_as_yyyy_mm_dd"])
            if (
                timestamp.tzinfo is not None
                or timestamp.hour
                or timestamp.minute
                or timestamp.second
                or timestamp.microsecond
            ):
                raise ValueError("Expected the report's as-of calendar date")
            observed = timestamp.replace(tzinfo=UTC)
            if observed in seen:
                raise ValueError("Duplicate report dates")
            seen.add(observed)
            oi = number(row["open_interest_all"], minimum=ZERO)
            report = []
            for group, (long, short, spread) in COT_FIELDS.items():
                long_count, short_count = (
                    number(row[long], minimum=ZERO),
                    number(row[short], minimum=ZERO),
                )
                p = number(row[spread], minimum=ZERO) if spread else None
                revision = sha256(f"{digest}|{observed.isoformat()}|{group}".encode()).hexdigest()
                report.append(
                    Positioning(
                        CME_BTC,
                        Clock(observed, receipt, revision),
                        "TFF futures only",
                        group,
                        long_count,
                        short_count,
                        p,
                        oi,
                        report_id,
                    )
                )
            reconcile(report)
            if any(r.report_id == report_id for r in result):
                raise ValueError("Repeated official report identifier")
            result.extend(report)
        except (KeyError, TypeError) as exc:
            raise ValueError("Unverified TFF archive fields") from exc
    return tuple(sorted(result, key=lambda row: (row.clock.observed, row.classification)))


def reconcile(rows):
    rows = tuple(rows)
    if (
        len(rows) != len(COT_FIELDS)
        or {r.classification for r in rows} != COT_FIELDS.keys()
        or len(
            {
                (
                    r.instrument,
                    r.report_type,
                    r.clock.observed,
                    r.clock.receipt,
                    r.report_id,
                    r.open_interest,
                )
                for r in rows
            }
        )
        != 1
    ):
        raise ValueError("Incomplete or incompatible CFTC report vintage")
    oi = rows[0].open_interest
    spread = sum((r.spreading or ZERO for r in rows), ZERO)
    if any(
        sum((getattr(r, side) for r in rows), ZERO) + spread != oi for side in ("long", "short")
    ):
        raise ValueError("CFTC long and short sides must reconcile to open interest")


def cot_asof(rows, cutoff, *, max_age_days=14):
    """Compare classifications in one report vintage. No assumed release lag."""
    seen = {}
    revisions = {}
    for row in rows:
        if (
            row.clock.visible(cutoff)
            and 0 <= (cutoff - row.clock.observed).total_seconds() <= max_age_days * 86400
        ):
            key = row.instrument, row.report_type, row.clock.receipt.origin
            revisions.setdefault(key, []).append(row)
    if len(revisions) > 1:
        raise ValueError("COT report scopes cannot be mixed")
    if not revisions:
        return ()
    series = next(iter(revisions.values()))
    latest = max((row.clock.observed, row.clock.available) for row in series)
    rows = tuple(row for row in series if (row.clock.observed, row.clock.available) == latest)
    for row in rows:
        other = seen.setdefault(row.classification, row)
        if other != row:
            raise ValueError("Conflicting COT revisions")
    if rows and rows[0].clock.receipt.origin != "synthetic":
        reconcile(rows)
    return tuple(seen.values())
