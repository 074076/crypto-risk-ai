"""Retrospective constant-weight exposure research for a consented frozen valuation."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256

import numpy as np

from cryptorisk.intelligence.research import chain_witness
from cryptorisk.intelligence.universe import Basis, Witness
from cryptorisk.quant.analytics import (
    Evidence,
    Returns,
    historical_tail,
    price_returns,
    risk_statistics,
)
from cryptorisk.quant.portfolio import FinanceError
from cryptorisk.quant.research import current_exposure, universe

DAY = timedelta(days=1)
ASSET_CODES = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "litecoin": "LTC",
    "dogecoin": "DOGE",
    "bitcoin-cash": "BCH",
    "ripple": "XRP",
    "cardano": "ADA",
    "dash": "DASH",
    "ethereum-classic": "ETC",
    "zcash": "ZEC",
    "stellar": "XLM",
    "usd-coin": "USDC_ETH",
    "tether": "USDT_ETH",
    "dai": "DAI",
}


@dataclass(frozen=True)
class HistoryRisk:
    lines: tuple[str, ...]
    inputs: tuple[Witness, ...] = ()


def exposure_history(research, valuation, end, *, window=730):
    if valuation is None or valuation.nav is None or valuation.weights is None:
        return HistoryRisk(
            ("Historical exposure research needs a consented complete frozen valuation.",)
        )
    if research.cutoff.basis != Basis.LATEST or valuation.currency != "USD":
        return HistoryRisk(
            ("Constant-weight exposure research requires eligible retrospective USD references.",)
        )
    if type(window) is not int or not 30 <= window <= 730:
        return HistoryRisk(("Use a historical exposure window from 30 to 730 daily observations.",))
    funds = {p.holding.asset for p in valuation.positions if p.holding.asset != "USD"}
    if not funds or not funds <= ASSET_CODES.keys() or len(funds) > 12:
        return HistoryRisk(
            ("Every position needs a supported USD history; foreign cash needs eligible FX.",)
        )
    closes = {asset: research.closes(ASSET_CODES[asset]) for asset in sorted(funds)}
    if any(not series for series in closes.values()):
        return HistoryRisk(("An eligible USD history is missing for at least one frozen holding.",))
    boundary = min(
        research.cutoff.decision, valuation.anchor, *(max(series) for series in closes.values())
    )
    if end is not None:
        boundary = min(boundary, end)
    last = boundary.date()
    first = last - (window - 1) * DAY
    filtered = {
        asset: {
            t.date(): row
            for t, row in series.items()
            if first - DAY <= t.date() <= last and t <= boundary
        }
        for asset, series in closes.items()
    }
    all_rows = tuple(row for series in filtered.values() for row in series.values())
    digest = sha256(repr(tuple(row.revision for row in all_rows)).encode()).hexdigest()
    method = Evidence(
        "Coin Metrics Community USD reference",
        "USD",
        first,
        last,
        research.cutoff.recorded,
        digest,
        "hypothetical",
        True,
        retrospective=True,
    )
    series = {
        asset: price_returns({t: row.value for t, row in marks.items()}, method)
        for asset, marks in filtered.items()
    }
    try:
        data = universe(series)
        risky, cash, missing = current_exposure(data, valuation)
    except FinanceError as failure:
        return HistoryRisk((str(failure),))
    if risky is None or cash is None:
        return HistoryRisk((missing or "No eligible risky weight remains.",))
    weights = {}
    for position, weight in zip(valuation.positions, valuation.weights, strict=True):
        asset = position.holding.asset
        weights[asset] = weights.get(asset, Decimal(0)) + weight
    combined = Returns(
        next(iter(series.values())).grid,
        {
            day: sum(weights[key] * series[key].values[day] for key in data.labels)
            for day in data.dates
        },
        method,
    )
    lines = [
        f"Retrospective constant-weight replay from {first} through {last} UTC using "
        f"{len(data.dates)}/{window} aligned daily returns. Current frozen weights are rebalanced daily, "
        "USD cash earns zero, and transaction costs are excluded. This is a hypothetical exposure comparison."
    ]
    for item in (
        *risk_statistics(combined, 0.0, 0.0),
        *historical_tail(combined, Decimal(".95"), valuation.nav),
    ):
        if item.value is None:
            lines.append(f"{item.name}: unavailable. {item.reason or 'Eligibility gate not met.'}")
        elif item.name in {"Sharpe", "Sortino", "Calmar"}:
            lines.append(
                f"{item.name}: {item.value:.3f} (zero risk-free and downside target assumptions)."
            )
        elif item.unit == "USD":
            lines.append(f"{item.name} (95% empirical one-day tail): USD {item.value:,.2f}.")
        else:
            spec = (
                " (95% empirical one-day tail)" if item.assumptions == ("Confidence 0.95",) else ""
            )
            lines.append(f"{item.name}{spec}: {item.value:.2%}.")
    for j, left in enumerate(data.labels):
        for k, right in enumerate(data.labels[:j]):
            rho = data.correlation[j, k]
            if np.isfinite(rho):
                lines.append(
                    f"Daily return correlation {ASSET_CODES[left]}–{ASSET_CODES[right]}: {rho:.3f}."
                )
    observed = {mark for day in data.dates for mark in (day - DAY, day)}
    return HistoryRisk(
        tuple(lines),
        tuple(
            dict.fromkeys(
                chain_witness(row)
                for marks in filtered.values()
                for day, row in marks.items()
                if day in observed
            )
        ),
    )
