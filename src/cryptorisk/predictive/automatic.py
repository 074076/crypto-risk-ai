"""Bounded, keyless historical refresh using the approved production importers."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from cryptorisk.crisis.catalogue import RELEASES as TERRA_RELEASES
from cryptorisk.intelligence.indices import DEFINITIONS
from cryptorisk.macro.events import BILLS
from cryptorisk.onchain.contracts import STABLES
from cryptorisk.onchain.sources import ADDITIONAL_NETWORKS, REFERENCE_NETWORKS
from cryptorisk.predictive.acquisition import (
    FILE_LIMIT,
    SPOT_BACKFILL_START,
    Request,
    acquire,
    load_saved,
    request,
    safe_directory,
)
from cryptorisk.predictive.alfred import SERIES
from cryptorisk.predictive.release_events import REPOSITORIES
from cryptorisk.predictive.variables import identify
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
    ("Official SOL client release metadata", "solana-releases"),
    ("Coin Metrics additional native networks", "coin-metrics"),
    ("Terra Classic emergency interventions", "terra-releases"),
    ("Binance published depth samples", "binance-vision"),
    ("Binance historical derivatives backfill", "binance-vision"),
)


# Additional consumers supplement the registered formula dependency count.
LANE_IMPACT = (
    ({"volatility", "drawdown", "downside", "momentum", "rsi", "peg"}, 4),
    ({"premium"}, 4),
    ({"funding", "oi", "premium", "sell_imbalance"}, 3),
    ({"sentiment"}, 2),
    ({"inflation_acceleration", "real_yield", "unemployment", "liquidity_change"}, 2),
    (set(), 1),
    (set(), 1),
    ({"breadth", "momentum", "volatility"}, 2),
    (set(), 2),
    (set(), 1),
    ({"funding", "sell_imbalance"}, -4),
)


def priorities():
    return tuple(
        sum(
            bool(variables.intersection(part.name for part in definition.parts))
            for definition in DEFINITIONS
        )
        + consumers
        for variables, consumers in LANE_IMPACT
    )


def positioning_days(today):
    recent = (today - timedelta(days=offset) for offset in range(1, 92))
    # Preserve the approved May 2026 reconstruction across later rolling refreshes.
    start = date(2026, 3, 5)
    history = (start + timedelta(days=offset) for offset in range(82))
    month_end = today.replace(day=1) - timedelta(days=1)
    return tuple(
        dict.fromkeys(day for day in (*recent, *history) if day < today and day != month_end)
    )


def discovery(today):
    """Discover fixed, source-native partitions without searching arbitrary URLs."""
    edge = today.replace(day=1)
    months = []
    for _ in range(6):
        edge = (edge - timedelta(days=1)).replace(day=1)
        months.append(edge.strftime("%Y-%m"))
    edge = date.fromisoformat(months[2] + "-01")
    backfill = []
    for asset, first in SPOT_BACKFILL_START.items():
        start = first
        while start < edge and (start - first).days < 6500:
            stop = min(edge, date(start.year + 1, 1, 1))
            backfill.append(request("binance-vision", asset, "spot daily REST", f"{start}/{stop}"))
            start = stop
    current_month = today.replace(day=1)
    if today > current_month:
        backfill.extend(
            request("binance-vision", asset, "spot daily REST", f"{current_month}/{today}")
            for asset in ASSETS
        )
    older = []
    while edge > date(2020, 1, 1):
        edge = (edge - timedelta(days=1)).replace(day=1)
        if edge.isoformat()[:7] not in months:
            older.append(edge.isoformat()[:7])
    return (
        tuple(
            request("coin-metrics", asset, "community", "snapshot")
            for asset in (*ASSETS, *(code.upper() for code in STABLES))
        ),
        tuple(
            request("binance-vision", asset, "spot daily REST", month)
            for month in reversed(months[:3])
            for asset in ASSETS
        )
        + tuple(backfill),
        tuple(
            request("binance-vision", asset, feed, period)
            for feed in ("funding", "futures daily")
            for period in months
            for asset in ASSETS[:2]
        )
        + tuple(
            request(
                "binance-vision",
                asset,
                "positioning",
                str(today.replace(day=1) - timedelta(days=1)),
            )
            for asset in ASSETS[:2]
        ),
        (request("alternative-me", "BTC", "sentiment", "snapshot"),),
        tuple(request("fred", name, "latest levels", "snapshot") for name in SERIES),
        tuple(request("gpo", bill, "legislative", "snapshot") for bill in BILLS),
        tuple(
            request("solana-releases", series, "releases", "snapshot") for series in REPOSITORIES
        ),
        tuple(
            request("coin-metrics", code.upper(), "community", "snapshot")
            for code in (*ADDITIONAL_NETWORKS, *REFERENCE_NETWORKS)
        ),
        tuple(
            request("terra-releases", tag, "protocol interventions", "snapshot")
            for tag in TERRA_RELEASES
        ),
        tuple(
            request("binance-vision", asset, "book depth", str(day))
            for asset in ASSETS[:2]
            for day in dict.fromkeys((today - timedelta(days=1), date(2026, 5, 23)))
            if day < today
        ),
        tuple(
            request("binance-vision", asset, "positioning", str(day))
            for day in positioning_days(today)
            for asset in ASSETS[:2]
        )
        + tuple(
            request("binance-vision", asset, feed, period)
            for period in older
            for asset in ASSETS[:2]
            for feed in ("funding", "futures daily")
        ),
    )


def routes(item):
    """Registered equivalents for the same venue, market, pair and closed UTC period."""
    try:
        return identify(item).routes
    except ValueError:
        return (item,)


def _fallback_allowed(status):
    return not any(marker in status for marker in ("HTTP 401", "HTTP 403", "cooldown", "paused"))


@dataclass(frozen=True)
class Receipt:
    item: Request
    status: str
    coverage: dict | None = None
    data: object | None = None
    requested: Request | None = None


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

    lanes = zip(priorities(), PUBLIC_GROUPS, discovery(now.date()), strict=True)
    for _, (lane, provider), items in sorted(lanes, key=lambda lane: -lane[0]):
        if provider not in allowed or cancel():
            continue
        if not items:
            continue
        safe_directory(root, items[0])
        quota = ProviderQuota(root)
        lease = "automatic:" + lane
        deferred = quota.reserve(lease, now, REFRESH)
        try:
            for receipt in _refresh_lane(
                items,
                root,
                provider,
                deferred,
                clock,
                cancel,
                downloader,
                backfill=lane == "Binance historical derivatives backfill",
            ):
                report(receipt)
        finally:
            if not deferred and cancel():
                quota.release(lease, now + REFRESH)
    return tuple(results)


def _refresh_lane(items, root, provider, deferred, clock, cancel, downloader, *, backfill=False):
    choices = {item: routes(item) for item in items}
    primary = tuple(group[0] for group in choices.values())
    attempts = {}

    def download(batch):
        if batch and not deferred and not cancel():
            attempts.update(
                downloader(
                    batch,
                    root,
                    authorization=provider,
                    clock=clock,
                    retries=1,
                    paused=cancel,
                    refresh_after=REFRESH,
                )
            )

    loaded = {}

    def read(item):
        if item not in loaded:
            try:
                loaded[item] = load_saved(root, item, authorization=provider, partition=True)
            except (ValueError, OSError, KeyError, sqlite3.Error):
                loaded[item] = (None, None)
        return loaded[item]

    if backfill:
        quota = ProviderQuota(root)
        pending = []
        if not deferred:
            for item in primary:
                if len(pending) >= min(12, FILE_LIMIT) or cancel():
                    break
                if read(item)[0] is None and not quota.deadline(
                    "backfill:" + item.filename, clock()
                ):
                    pending.append(item)
            download(tuple(pending))
            for item in pending:
                loaded.pop(item, None)
                if read(item)[0] is None:
                    quota.extend("backfill:" + item.filename, clock() + timedelta(days=7))
    else:
        download(primary)
    alternates = []
    for group in choices.values():
        first = group[0]
        if len(group) > 1 and _fallback_allowed(attempts.get(first.filename, "")):
            record, _ = read(first)
            if record is None or record["missing_periods"]:
                alternates.append(group[1])
    download(tuple(alternates))

    for item, group in choices.items():
        if cancel():
            break
        first = group[0]
        best = None
        for route in group:
            if route != first and not _fallback_allowed(attempts.get(first.filename, "")):
                break
            record, data = read(route)
            if record and (
                best is None or record["eligible_records"] > best[1]["eligible_records"]
            ):
                best = route, record, data
            if record and not record["missing_periods"]:
                break
        if best is None:
            status = attempts.get(
                first.filename, "No verified cache; next approved refresh pending"
            )
            if len(group) > 1 and group[1].filename in attempts:
                status += " · alternate: " + attempts[group[1].filename]
            yield Receipt(first, status, requested=item)
            continue
        route, record, data = best
        status = attempts.get(route.filename, "Verified cache")
        if route != first:
            original = attempts.get(first.filename, "primary has no complete verified cache")
            status = f"Approved alternate · {status} · primary: {original}"
        coverage = {
            k: record[k]
            for k in (
                "actual_first",
                "actual_last",
                "eligible_records",
                "missing_periods",
                "downloaded",
                "sha256",
                "instrument",
            )
        }
        yield Receipt(route, status, coverage, data, item)
