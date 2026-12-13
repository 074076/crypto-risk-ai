"""Bounded, keyless historical refresh using the approved production importers."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from cryptorisk.macro.events import BILLS
from cryptorisk.predictive.acquisition import (
    SOL_SPOT_FIRST,
    Request,
    acquire,
    load_saved,
    request,
    safe_directory,
)
from cryptorisk.predictive.alfred import SERIES
from cryptorisk.quota import ProviderQuota

REFRESH = timedelta(hours=24)
ASSETS = ("BTC", "ETH", "SOL")
PUBLIC_GROUPS = (
    ("Coin Metrics reference history", "coin-metrics"),
    ("Binance Spot REST history", "binance-vision"),
    ("Binance derivatives archives", "binance-vision"),
    ("Alternative.me BTC sentiment", "alternative-me"),
    ("FRED latest macro levels", "fred"),
    ("GPO legislative records", "gpo"),
)


def discovery(today):
    """Discover fixed, source-native partitions without searching arbitrary URLs."""
    edge = today.replace(day=1)
    months = []
    for _ in range(3):
        edge = (edge - timedelta(days=1)).replace(day=1)
        months.append(edge.strftime("%Y-%m"))
    start = SOL_SPOT_FIRST
    backfill = []
    while start < edge and (start - SOL_SPOT_FIRST).days < 6500:
        stop = min(edge, date(start.year + 1, 1, 1))
        backfill.append(request("binance-vision", "SOL", "spot daily REST", f"{start}/{stop}"))
        start = stop
    current_month = today.replace(day=1)
    if today > current_month:
        backfill.append(
            request("binance-vision", "SOL", "spot daily REST", f"{current_month}/{today}")
        )
    return (
        tuple(request("coin-metrics", asset, "community", "snapshot") for asset in ASSETS),
        tuple(
            request("binance-vision", asset, "spot daily REST", month)
            for month in reversed(months)
            for asset in ASSETS
        )
        + tuple(backfill),
        tuple(
            request("binance-vision", asset, feed, period)
            for asset in ASSETS[:2]
            for feed, period in (
                ("futures daily", months[0]),
                ("funding", months[0]),
                ("positioning", str(today.replace(day=1) - timedelta(days=1))),
            )
        ),
        (request("alternative-me", "BTC", "sentiment", "snapshot"),),
        tuple(request("fred", name, "latest levels", "snapshot") for name in SERIES),
        tuple(request("gpo", bill, "legislative", "snapshot") for bill in BILLS),
    )


@dataclass(frozen=True)
class Receipt:
    item: Request
    status: str
    coverage: dict | None = None
    data: object | None = None


def refresh_public(
    root,
    *,
    permissions,
    clock=lambda: datetime.now(UTC),
    cancel=lambda: False,
    downloader=acquire,
    progress=lambda receipt: None,
):
    """Refresh permitted lanes once per day and reverify cached data independently.

    Unavailable lanes neither suppress other sources nor create replacement observations.
    """
    allowed = set(permissions)
    if allowed - {provider for _, provider in PUBLIC_GROUPS}:
        raise ValueError("Automatic research only accepts registered keyless permissions")
    if not allowed or cancel():
        return ()
    now = clock().astimezone(UTC)
    root = Path(root).expanduser().resolve()
    results = []

    def report(receipt):
        results.append(receipt)
        progress(receipt)

    for (lane, provider), items in zip(PUBLIC_GROUPS, discovery(now.date()), strict=True):
        if provider not in allowed or cancel():
            continue
        safe_directory(root, items[0])
        quota = ProviderQuota(root)
        deferred = quota.reserve("automatic:" + lane, now, REFRESH)
        attempts = {}
        if not deferred:
            attempts = dict(
                downloader(
                    items,
                    root,
                    authorization=provider,
                    clock=clock,
                    retries=1,
                    paused=cancel,
                    refresh_after=REFRESH,
                )
            )
        for item in items:
            if cancel():
                break
            try:
                record, data = load_saved(root, item, authorization=provider)
            except (ValueError, OSError, KeyError):
                report(
                    Receipt(
                        item,
                        attempts.get(
                            item.filename, "No verified cache; next approved refresh pending"
                        ),
                    )
                )
                continue
            status = attempts.get(item.filename, "Verified cache")
            coverage = {
                k: record[k]
                for k in (
                    "actual_first",
                    "actual_last",
                    "eligible_records",
                    "missing_periods",
                    "downloaded",
                )
            }
            report(Receipt(item, status, coverage, data))
    return tuple(results)
