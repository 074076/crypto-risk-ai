"""Registered variable requirements and approved research routes."""

from dataclasses import dataclass

from cryptorisk.intelligence.indices import METHODS, UNAVAILABLE


@dataclass(frozen=True)
class Requirement:
    measurement: str
    candidates: tuple[str, ...]
    gate: str


PRICE = Requirement(
    "Continuous native asset USD reference closes on the daily UTC grid",
    ("Coin Metrics Community",),
    "Attribution and local research permission. Venue USDT research stays separate.",
)
DERIVATIVES = (
    "Binance USD-M futures archives",
    "Binance USD-M public REST (candidate; separate scope review)",
)
REGISTRY = {
    **dict.fromkeys(("volatility", "drawdown", "downside", "momentum", "trend", "rsi"), PRICE),
    "sentiment": Requirement(
        "Published Alternative.me BTC index levels",
        ("Alternative.me",),
        "Original index timestamps and attributed access. No equivalent independent mood gauge.",
    ),
    "funding": Requirement(
        "Settled, correctly spaced perpetual funding rates for the registered USD-M contract",
        DERIVATIVES,
        "Full exact settlement calendar with receipt provenance and approved terms.",
    ),
    "oi": Requirement(
        "Native contract quantity change over exact daily boundaries, not notional change",
        DERIVATIVES,
        "Same contract at both boundaries. Five-minute samples require suitable dates.",
    ),
    "premium": Requirement(
        "Perpetual and Spot prices with compatible USDT denomination and matching close",
        (*DERIVATIVES, "Binance Spot archives / REST"),
        "Both venue marks must be aligned and independently observed.",
    ),
    "sell_imbalance": Requirement(
        "Observed derivatives sell aggressor share less buy share on the registered instrument",
        DERIVATIVES,
        "Complete matched taker-side windows. Ordinary volume is insufficient.",
    ),
    "liquidations": Requirement(
        UNAVAILABLE["liquidations"],
        ("Native exchange trade and liquidation data (candidate)",),
        "Require complete execution coverage and comparable USD. Partial feeds remain diagnostics.",
    ),
    "search": Requirement(
        UNAVAILABLE["search"],
        ("Google Trends (candidate)", "Wikimedia (proxy only)"),
        "Representative normalized search series and its original availability.",
    ),
    "social": Requirement(
        UNAVAILABLE["social"],
        ("Public community platforms (candidate)",),
        "Representative measures under appropriate sampling and storage terms.",
    ),
    "small_turnover": Requirement(
        UNAVAILABLE["small_turnover"],
        ("Binance eligible trade samples",),
        "Representative dated coverage. Trade size does not establish investor identity.",
    ),
    "etf_flow": Requirement(
        UNAVAILABLE["etf_flow"],
        ("Fund issuer disclosures (candidate)", "SEC EDGAR (candidate)"),
        "Actual net subscriptions and redemptions with release identity, distinct from holdings.",
    ),
    "cftc": Requirement(
        UNAVAILABLE["cftc"],
        ("CFTC public reporting (candidate)",),
        "Use eligible contract definitions, report dates, and actual publication vintages.",
    ),
    **dict.fromkeys(
        ("inflation_acceleration", "real_yield", "unemployment", "liquidity_change"),
        Requirement(
            "Registered US macro release, revision and component alignment",
            (
                "FRED latest-level research",
                "ALFRED optional",
                "Official release archives (candidate)",
            ),
            "Latest CSV values cannot serve as historical vintages. Respect publisher release times.",
        ),
    ),
    "spread": Requirement(
        UNAVAILABLE["spread"],
        ("Eligible native order-book snapshots (candidate)",),
        "Timestamp-synchronized executable bids and asks in native price units.",
    ),
    "depth": Requirement(
        UNAVAILABLE["depth"],
        ("Eligible native order-book snapshots (candidate)",),
        "Comparable executable USD depth and documented distance bands. Prospective scope only.",
    ),
    "peg": Requirement(
        "Eligible stablecoin contract price deviation against USD parity",
        ("Coin Metrics Community",),
        "Approved contract identity and clock. Supply is a different metric.",
    ),
    **{
        key: Requirement(
            UNAVAILABLE[key],
            ("Official exchange membership releases (candidate)",),
            "Dated listings, delistings, coverage and eligible point-in-time membership.",
        )
        for key in ("breadth", "above_average", "sector_participation", "concentration")
    },
}


def missing_requirements(packet):
    missing = {
        node.key.removeprefix("feature:")
        for node in packet.nodes
        if node.key.startswith("feature:") and not node.parents
    }
    return tuple(
        (name, REGISTRY[name], method) for name, method in METHODS.items() if name in missing
    )
