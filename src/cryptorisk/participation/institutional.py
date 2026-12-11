"""Institutional observations and explicit estimated-flow accounting."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from cryptorisk.participation.contracts import (
    DAY,
    ONE,
    ZERO,
    Clock,
    Instrument,
    Kind,
    Observation,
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
    stable_id: str | None = None
    verified: bool = False

    @property
    def identity(self):
        return self.stable_id or f"{self.jurisdiction.upper()}:{self.ticker.upper()}"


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
    return_basis="total",
):
    if not same_currency or not reconciled:
        raise ValueError("FX and corporate actions must be reconciled before estimating flows")
    begin = positive(begin_aum)
    end = number(end_aum, minimum=ZERO)
    performance = number(investment_return)
    distributions = number(cash_distributions, minimum=ZERO)
    if performance < -ONE:
        raise ValueError("Investment return below minus 100%")
    if return_basis not in {"total", "NAV price"}:
        raise ValueError("Specify total return or NAV price return")
    cash_adjustment = distributions if return_basis == "total" else ZERO
    return end + cash_adjustment - begin * (ONE + performance)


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
    method_version: str = "fund-accounting-v1"
    flow_medium: str = "unknown"

    def __post_init__(self):
        if (
            self.kind not in {"reported", "estimated AUM", "estimated shares"}
            or self.flow_medium not in {"cash", "in-kind", "mixed", "unknown"}
            or not self.method_version
            or (
                self.clock.receipt.origin != "synthetic"
                and (
                    not self.product.verified
                    or not self.product.stable_id
                    or not self.clock.published
                    or self.clock.receipt.source != self.product.source
                )
            )
        ):
            raise ValueError("Choose one flow accounting basis")
        number(self.amount)
        if self.aum is not None:
            positive(self.aum)
        if self.day > utc(self.clock.observed).date():
            raise ValueError("Report precedes its business date")


def fund_observation(report: FundReport) -> Observation:
    product = report.product
    if not product.verified or not product.stable_id or report.kind != "reported":
        raise ValueError("Verified official fund flow required")
    instrument = Instrument(
        product.identity,
        product.issuer,
        product.asset,
        product.currency,
        product.currency,
        product.currency,
        Kind.FUND,
        None,
        "base",
    )
    return Observation(
        "product flow",
        instrument,
        report.clock,
        report.amount,
        product.currency,
        DAY,
        "reported covered product",
        report.method_version,
    )


def fund_aggregation(rows, products, calendar_days, cutoff):
    """One revision per stable product and explicitly expected business date."""
    cutoff = utc(cutoff)
    products = tuple(products)
    by_id = {product.identity: product for product in products}
    if (
        not products
        or len(by_id) != len(products)
        or len({(p.currency, p.asset) for p in products}) != 1
    ):
        raise ValueError(
            "Covered universe must have distinct identities, one asset and one currency"
        )
    if isinstance(calendar_days, dict):
        if calendar_days.keys() != by_id.keys() or any(not days for days in calendar_days.values()):
            raise ValueError("Specify expected dates for each covered product")
        keys = {(key, day) for key, days in calendar_days.items() for day in days}
    else:
        days = frozenset(calendar_days)
        if not days or len({p.calendar for p in products}) != 1:
            raise ValueError("Provide compatible or product-specific trading calendars")
        keys = {(key, day) for key in by_id for day in days}
    visible = [
        row for row in rows if (row.product.identity, row.day) in keys and row.clock.visible(cutoff)
    ]
    if any(row.product != by_id[row.product.identity] for row in visible):
        raise ValueError("Product metadata conflicts with covered scope")
    if (
        len(
            {
                (row.kind, row.method_version, row.clock.receipt.origin == "synthetic")
                for row in visible
            }
        )
        > 1
    ):
        raise ValueError("Keep reported, estimated and simulated flows separate")
    resolved = {}
    for row in visible:
        identity = row.product.identity, row.day
        previous = resolved.get(identity)
        if (
            previous is not None
            and previous.clock.available == row.clock.available
            and previous != row
        ):
            raise ValueError("Conflicting fund revisions")
        if previous is None or previous.clock.available <= row.clock.available:
            resolved[identity] = row
    missing = frozenset((by_id[key], day) for key, day in keys - resolved.keys())
    if missing:
        return None, missing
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
    report_id: str | None = None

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
    amendment: str = "correct lines"

    def __post_init__(self):
        if (
            not all((self.entity, self.instrument, self.accession, self.currency))
            or self.report not in {"13F", "10-K", "10-Q", "8-K", "fund report"}
            or self.exposure not in {"direct asset", "fund shares", "other security"}
            or self.position_date > utc(self.clock.observed).date()
            or self.clock.published is None
            or self.supersedes == self.accession
            or self.amendment not in {"correct lines", "add lines", "restatement"}
        ):
            raise ValueError("Filing requires actual publication time and a report scope")
        number(self.quantity, minimum=ZERO)
        if self.value is not None:
            number(self.value, minimum=ZERO)


def filings_asof(rows, cutoff, *, max_age=timedelta(days=140)):
    """Resolve one accession chain for each reporting entity, position date and form."""
    cutoff = utc(cutoff)
    scopes = {}
    for row in rows:
        if (
            row.clock.visible(cutoff)
            and 0 <= (cutoff.date() - row.position_date).days <= max_age.days
        ):
            scopes.setdefault((row.entity, row.position_date, row.report), []).append(row)
    result = []
    for scope in scopes.values():
        versions = {}
        for row in scope:
            lines = versions.setdefault(row.accession, {})
            key = row.instrument, row.exposure, row.currency
            if key in lines and lines[key] != row:
                raise ValueError("Conflicting filing evidence")
            lines[key] = row
        headers = {}
        for accession, lines in versions.items():
            values = {
                (
                    r.supersedes,
                    r.amendment,
                    r.clock.published,
                    r.clock.available,
                    r.clock.receipt.source,
                )
                for r in lines.values()
            }
            if len(values) != 1:
                raise ValueError("Inconsistent filing accession")
            headers[accession] = values.pop()
        roots = [accession for accession, header in headers.items() if header[0] is None]
        if len(roots) != 1:
            raise ValueError("Ambiguous or missing filing lineage")
        accession = roots[0]
        resolved = dict(versions[accession])
        visited = {accession}
        while True:
            children = [key for key, h in headers.items() if h[0] == accession]
            if not children:
                break
            if len(children) != 1:
                raise ValueError("Conflicting filing amendments")
            child = children[0]
            _, mode, published, available, source = headers[child]
            parent = headers[accession]
            if (
                child in visited
                or published <= parent[2]
                or available < parent[3]
                or source != parent[4]
            ):
                raise ValueError("Unverified amendment lineage")
            lines = versions[child]
            overlap = lines.keys() & resolved.keys()
            if mode == "restatement":
                resolved = dict(lines)
            elif mode == "add lines" and not overlap:
                resolved.update(lines)
            elif mode == "correct lines" and overlap == lines.keys():
                resolved.update(lines)
            else:
                raise ValueError("Amendment does not match its declared scope")
            accession = child
            visited.add(child)
        if len(visited) != len(versions):
            raise ValueError("Unverified amendment lineage")
        result.extend(resolved.values())
    return tuple(
        sorted(
            result, key=lambda row: (row.position_date, row.entity, row.accession, row.instrument)
        )
    )
