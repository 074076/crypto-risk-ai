"""Matched-calendar comparison of eligible reference price and network histories."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256

import numpy as np

from cryptorisk.intelligence.research import CODES, chain_witness
from cryptorisk.intelligence.universe import Witness
from cryptorisk.intelligence.venue import spot_prices
from cryptorisk.onchain.contracts import Metric, midnight
from cryptorisk.quant.analytics import EPS, Evidence, drawdown, price_returns, risk_statistics
from cryptorisk.quant.portfolio import FinanceError
from cryptorisk.quant.research import universe

DAY = timedelta(days=1)
MAX_ASSETS = 6
MAX_DAYS = 365
VERSION = "matched-reference-v1"


@dataclass(frozen=True)
class Comparison:
    observations: tuple[tuple[str, tuple[Witness, ...]], ...] = ()
    limitations: tuple[str, ...] = ()


def compare(research, assets, horizon, boundary, *, network_metric=None, quote="USD", venue=()):
    if not 2 <= len(assets) <= MAX_ASSETS or len(set(assets)) != len(assets):
        return Comparison(limitations=(f"Select two to {MAX_ASSETS} distinct reference assets.",))
    if not 1 <= horizon <= MAX_DAYS:
        return Comparison(limitations=(f"Select a comparison from 1 to {MAX_DAYS} calendar days.",))
    as_of = min(boundary, research.cutoff.decision)
    end = midnight(as_of.date())
    grid = tuple(end - (horizon - i) * DAY for i in range(bool(network_metric), horizon + 1))
    # Each network observation is a day-end aggregate, so the left boundary is exclusive.
    expected = len(grid)
    observations = []
    limitations = []
    returns = {}
    references = {}
    counts = "active addresses" if network_metric == Metric.ACTIVE else "transactions"
    for asset in assets:
        venue_pair = quote == "USDT" and network_metric is None
        if network_metric:
            panel = research.points.get(CODES[asset], {})
            path = tuple(panel.get((network_metric, t)) for t in grid)
        elif venue_pair:
            marks = spot_prices(asset, venue, research.cutoff, grid)
            path = tuple(marks.get(t) for t in grid)
        else:
            closes = research.closes(asset)
            path = tuple(closes.get(t) for t in grid)
        eligible = sum(row is not None for row in path)
        if eligible < expected:
            kind = (
                f"daily counts of {counts}"
                if network_metric
                else "Binance Spot USDT closes"
                if venue_pair
                else "USD reference closes"
            )
            limitations.append(
                f"{asset} has {eligible}/{expected} eligible {kind} in the shared window "
                f"{grid[0].date()} to {end.date()} UTC. A complete path is required."
            )
            continue
        if venue_pair:
            values, inputs = zip(*path, strict=True)
        else:
            inputs = tuple(chain_witness(row) for row in path)
            values = tuple(row.value for row in path)
        references[asset] = inputs
        if network_metric:
            average = sum(values, Decimal(0)) / horizon
            line = (
                f"{asset} averaged {average:,.0f} reported {counts} per day "
                f"from {grid[0].date()} to {end.date()} UTC ({horizon} observations)."
            )
        else:
            evidence = Evidence(
                "Binance Spot" if venue_pair else "Coin Metrics Community USD reference",
                quote,
                grid[1].date(),
                end.date(),
                research.cutoff.recorded,
                sha256(repr(tuple(w.revision for w in inputs)).encode()).hexdigest(),
                "observed",
                True,
                retrospective=True,
            )
            series = price_returns(
                {stamp.date(): value for stamp, value in zip(grid, values, strict=True)}, evidence
            )
            returns[asset] = series
            volatility = risk_statistics(series, 0.0, 0.0)[0]
            line = (
                f"{asset}/{quote} from {grid[0].date()} to {end.date()} UTC on {expected} closes. "
                f"Return {values[-1] / values[0] - 1:+.2%}, "
                f"maximum drawdown {drawdown(values).maximum:.2%}."
            )
            if volatility.value is not None:
                line += f" Annualized daily volatility {volatility.value:.2%}."
            else:
                line += " Annualized daily volatility unavailable."
        observations.append((line, inputs))
    if network_metric:
        limitations.append(
            "Transaction definitions and batching differ by chain. Counts measure reported activity "
            "and cannot establish equal economic throughput or numbers of users."
        )
    elif len(returns) == len(assets):
        try:
            sample = universe(returns)
        except FinanceError as failure:
            limitations.append(f"Daily co-movement unavailable. {failure}")
        else:
            for i, left in enumerate(assets):
                for j, right in enumerate(assets[:i]):
                    correlation = sample.correlation[i, j]
                    if not np.isfinite(correlation):
                        limitations.append(f"{left}–{right} correlation needs nonconstant returns.")
                        continue
                    line = (
                        f"{left}–{right} daily return correlation {correlation:+.3f} "
                        f"over {sample.eligible} matched days."
                    )
                    if j == 0 and sample.covariance[j, j] > EPS**2:
                        beta = sample.covariance[i, j] / sample.covariance[j, j]
                        line += f" {left} sample beta to {right} {beta:+.3f}."
                    observations.append((line, (*references[left], *references[right])))
    else:
        limitations.append("Grouped co-movement requires complete coverage for every named asset.")
    return Comparison(tuple(observations), tuple(limitations))


def compare_positioning(research, assets, horizon, boundary):
    """Matched-window venue diagnostics with per-metric coverage and boundary values."""
    from cryptorisk.intelligence.integrations import derivative_history

    if not 2 <= len(assets) <= MAX_ASSETS or not 1 <= horizon <= MAX_DAYS:
        return Comparison(limitations=("Use two to six assets and a one to 365-day window.",))
    end = midnight(min(boundary, research.cutoff.decision).date())
    start = end - (horizon - 1) * DAY
    observations = []
    limits = []
    names = {
        "funding": "settled daily funding",
        "oi": "daily native open-interest change",
        "premium": "Spot/perpetual close premium",
        "sell_imbalance": "futures sell-side imbalance",
    }
    for asset in assets:
        if asset not in {"BTC", "ETH"}:
            limits.append(f"{asset} has no verified native USD-M derivatives research contract.")
            continue
        features = derivative_history(
            research.derivatives,
            asset,
            start,
            end,
            research.cutoff,
            research.permissions,
            venue=research.spot,
        )
        for metric, name in names.items():
            rows = tuple(row for row in features if row.name == metric)
            at_end = next((row for row in rows if row.end == end), None)
            if at_end is None:
                limits.append(
                    f"{asset} {name} missing at the shared UTC boundary ({len(rows)}/{horizon} days)."
                )
                continue
            witnesses = tuple(dict.fromkeys(w for row in rows for w in row.witnesses))
            observations.append(
                (
                    f"Binance {asset}/USDT {name} {at_end.value:+.4%} at {end.date()} UTC "
                    f"({len(rows)}/{horizon} eligible days).",
                    witnesses,
                )
            )
    limits.append(
        "Funding, positioning and turnover describe distinct observations. They cannot establish trader leverage or causation."
    )
    return Comparison(tuple(observations), tuple(limits))
