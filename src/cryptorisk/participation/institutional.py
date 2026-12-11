"""Institutional observations and explicit estimated-flow accounting."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from cryptorisk.participation.contracts import (
    ONE,
    ZERO,
    Clock,
    Instrument,
    Kind,
    number,
    positive,
    utc,
)


@dataclass(frozen=True)
class Product:
    ticker: str
    name: str
    issuer: str
    jurisdiction: str
    asset: str
    exposure: str
    currency: str
    calendar: str
    source: str
    inception: date | None = None
    listing: date | None = None


# Candidate metadata for due diligence. Product names alone do not approve any time series.
PRODUCTS = (
    Product(
        "IBIT",
        "iShares Bitcoin Trust ETF",
        "iShares",
        "US",
        "BTC",
        "spot trust",
        "USD",
        "Nasdaq business days",
        "https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf",
    ),
    Product(
        "ETHA",
        "iShares Ethereum Trust ETF",
        "iShares",
        "US",
        "ETH",
        "spot trust",
        "USD",
        "Nasdaq business days",
        "https://www.ishares.com/us/products/337614/ishares-ethereum-trust-etf",
    ),
    Product(
        "BITO",
        "ProShares Bitcoin ETF",
        "ProShares",
        "US",
        "BTC",
        "futures ETF",
        "USD",
        "NYSE Arca business days",
        "https://www.proshares.com/our-etfs/strategic/bito",
    ),
)


def estimated_flow(
    begin_aum,
    end_aum,
    investment_return,
    *,
    cash_distributions=ZERO,
    same_currency=True,
    reconciled=True,
):
    if not same_currency or not reconciled:
        raise ValueError("FX and corporate actions must be reconciled before estimating flows")
    begin = positive(begin_aum)
    end = number(end_aum, minimum=ZERO)
    performance = number(investment_return)
    distributions = number(cash_distributions, minimum=ZERO)
    if performance < -ONE:
        raise ValueError("Investment return below minus 100%")
    return end + distributions - begin * (ONE + performance)


def share_flow(begin_shares, end_shares, period_nav, *, split_factor=ONE):
    """End-share-unit delta valued at ending NAV. Cash versus in-kind is unknown."""
    a, b = number(begin_shares, minimum=ZERO), number(end_shares, minimum=ZERO)
    return (b - a * positive(split_factor)) * positive(period_nav)


@dataclass(frozen=True)
class FundReport:
    product: Product
    clock: Clock
    day: date
    kind: str
    amount: Decimal
    aum: Decimal | None = None

    def __post_init__(self):
        if self.kind not in {"reported", "estimated AUM", "estimated shares"}:
            raise ValueError("Choose one flow accounting basis")
        number(self.amount)
        if self.aum is not None:
            positive(self.aum)
        if self.day > utc(self.clock.observed).date():
            raise ValueError("Report precedes its business date")


def fund_aggregation(rows, products, calendar_days, cutoff):
    """One revision per product and explicitly expected business date."""
    cutoff = utc(cutoff)
    products = frozenset(products)
    days = frozenset(calendar_days)
    if not products or not days or len({p.currency for p in products}) != 1:
        raise ValueError("A compatible covered product universe and calendar are required")
    keys = {(product, day) for product in products for day in days}
    visible = [row for row in rows if (row.product, row.day) in keys and row.clock.visible(cutoff)]
    if len({(row.kind, row.clock.receipt.origin) for row in visible}) > 1:
        raise ValueError("Keep reported, estimated and simulated flows separate")
    resolved = {}
    for row in visible:
        identity = row.product, row.day
        previous = resolved.get(identity)
        if (
            previous is not None
            and previous.clock.available == row.clock.available
            and previous != row
        ):
            raise ValueError("Conflicting fund revisions")
        if previous is None or previous.clock.available <= row.clock.available:
            resolved[identity] = row
    missing = keys - resolved.keys()
    if missing:
        return None, frozenset(missing)
    return sum((row.amount for row in resolved.values()), ZERO), frozenset()


COT_CLASSES = ("dealer", "asset manager", "leveraged funds", "other reportable", "nonreportable")


@dataclass(frozen=True)
class Positioning:
    instrument: Instrument
    clock: Clock
    report_type: str
    classification: str
    long: Decimal
    short: Decimal
    spreading: Decimal | None
    open_interest: Decimal

    def __post_init__(self):
        if (
            self.report_type not in {"TFF futures only", "TFF futures and options"}
            or self.classification not in COT_CLASSES
        ):
            raise ValueError("COT contract report or classification mismatch")
        for value in (self.long, self.short, self.open_interest):
            number(value, minimum=ZERO)
            if value != value.to_integral_value():
                raise ValueError("COT values represent whole contracts")
        if self.spreading is not None:
            spreading = number(self.spreading, minimum=ZERO)
            if spreading != spreading.to_integral_value():
                raise ValueError("Spreading represents whole contracts")
        if max(self.long, self.short) + (self.spreading or ZERO) > self.open_interest:
            raise ValueError("Positions exceed report open interest")

    @property
    def net(self):
        return self.long - self.short

    @property
    def net_base(self):
        contract = self.instrument
        if (
            self.report_type != "TFF futures only"
            or contract.kind not in {Kind.DATED, Kind.FUTURES_BOOK}
            or contract.multiplier is None
            or contract.quantity_unit != "contracts"
            or contract.inverse
        ):
            return None
        return self.net * contract.multiplier

    @property
    def relative_oi(self):
        return self.net / self.open_interest if self.open_interest else None


@dataclass(frozen=True)
class Filing:
    entity: str
    instrument: str
    accession: str
    report: str
    position_date: date
    clock: Clock
    quantity: Decimal
    value: Decimal | None
    currency: str
    exposure: str
    supersedes: str | None = None

    def __post_init__(self):
        if (
            not all((self.entity, self.instrument, self.accession, self.currency))
            or self.report not in {"13F", "10-K", "10-Q", "8-K", "fund report"}
            or self.exposure not in {"direct asset", "fund shares", "other security"}
            or self.position_date > utc(self.clock.observed).date()
            or self.clock.published is None
            or self.supersedes == self.accession
        ):
            raise ValueError("Filing requires actual publication time and a report scope")
        number(self.quantity, minimum=ZERO)
        if self.value is not None:
            number(self.value, minimum=ZERO)


def filings_asof(rows, cutoff, *, max_age=timedelta(days=140)):
    """No retrospective release-clock substitution or stacking amended filings."""
    cutoff = utc(cutoff)
    seen = {}
    for row in rows:
        if row.clock.visible(cutoff) and timedelta() <= cutoff - row.clock.observed <= max_age:
            key = row.accession, row.instrument
            if key in seen and seen[key] != row:
                raise ValueError("Conflicting filing evidence")
            seen[key] = row
    scopes = {}
    for row in seen.values():
        if row.supersedes:
            previous = seen.get((row.supersedes, row.instrument))
            if (
                previous is None
                or previous.clock.published >= row.clock.published
                or (previous.entity, previous.position_date, previous.report)
                != (row.entity, row.position_date, row.report)
            ):
                raise ValueError("Unverified amendment lineage")
        s = row.entity, row.instrument, row.position_date, row.report, row.exposure
        scopes.setdefault(s, []).append(row)
    result = []
    for versions in scopes.values():
        old = {row.supersedes for row in versions}
        active = [row for row in versions if row.accession not in old]
        if len(active) != 1:
            raise ValueError("Ambiguous filing versions")
        result.extend(active)
    return tuple(sorted(result, key=lambda row: (row.position_date, row.entity, row.accession)))
