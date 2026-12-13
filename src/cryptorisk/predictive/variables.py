"""Financial-variable acquisition contracts. Unapproved sources are research candidates."""

from dataclasses import dataclass

from cryptorisk.predictive.acquisition import Request, request


@dataclass(frozen=True)
class Measurement:
    variable: str
    instrument: str
    quote: str | None
    timing: str
    routes: tuple[Request, ...]


def identify(item):
    """Return economically compatible routes for a canonical registered request."""
    if item != request(item.provider, item.asset, item.feed, item.period):
        raise ValueError("Noncanonical acquisition request")
    routes = (item,)
    if item.feed == "spot daily REST" and len(item.period) == 7:
        routes = request("binance-vision", item.asset, "spot daily", item.period), item
    if item.feed in {"spot daily REST", "spot daily", "spot hourly"}:
        return Measurement(
            "Closed venue Spot OHLCV",
            f"Binance Spot {item.asset}/USDT",
            "USDT",
            "UTC bar close and actual receipt",
            routes,
        )
    if item.feed in {"funding", "futures daily", "positioning", "book depth"}:
        variable = {
            "funding": "Settled funding",
            "futures daily": "Perpetual OHLCV and taker-side activity",
            "positioning": "Native positioning and open interest",
            "book depth": "Published ±1% depth bands",
        }[item.feed]
        return Measurement(
            variable,
            f"Binance USD-M perpetual {item.asset}/USDT",
            "USDT",
            "Native observation period and actual receipt",
            routes,
        )
    descriptions = {
        "community": ("Daily historical reference and native network aggregates", "USD"),
        "sentiment": ("Original Bitcoin Fear & Greed Index", None),
        "releases": ("Official stable SOL client publication", None),
        "protocol interventions": ("Official emergency protocol publication", None),
        "latest levels": ("Original series latest-revised levels", None),
        "legislative": ("Official legislative action", None),
        "vintages": ("Original archived release vintages", None),
    }
    variable, quote = descriptions[item.feed]
    return Measurement(
        variable, item.asset, quote, "Retain native publication precision and receipt", routes
    )
