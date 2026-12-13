"""Chain identity, exact numbers and immutable research observations."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from typing import Literal

from cryptorisk.onchain import VERSION

DAY = timedelta(days=1)
ZERO = Decimal(0)
ONE = Decimal(1)
LICENSE = "https://creativecommons.org/licenses/by-nc/4.0/"
PERMISSION = "Coin Metrics CC BY-NC 4.0 · attributed local noncommercial research"


def utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("A timezone-aware observation clock is required")
    return value.astimezone(UTC)


def midnight(value: date) -> datetime:
    return datetime(value.year, value.month, value.day, tzinfo=UTC)


def decimal(value, *, signed=False) -> Decimal:
    if type(value) not in (int, str, Decimal):
        raise ValueError("Use exact decimal or integer quantities")
    text = str(value)
    if len(text) > 96 or not re.fullmatch(
        r"-?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d{1,2})?", text, re.ASCII
    ):
        raise ValueError("Invalid numeric value")
    result = Decimal(text)
    if (not signed and result < ZERO) or (result and not -60 <= result.adjusted() <= 40):
        raise ValueError("Numeric value outside research bounds")
    return result


class Chain(StrEnum):
    BTC = "bitcoin:mainnet"
    ETH = "eip155:1"
    SOL = "solana:mainnet-beta"
    LTC = "litecoin:mainnet"
    DOGE = "dogecoin:mainnet"
    BCH = "bitcoin-cash:mainnet"
    XRP = "xrp-ledger:mainnet"
    ADA = "cardano:mainnet"
    DASH = "dash:mainnet"
    ETC = "eip155:61"
    ZEC = "zcash:mainnet"
    XLM = "stellar:public"
    BSV = "bitcoin-sv:mainnet"
    BTG = "bitcoin-gold:mainnet"
    XMR = "monero:mainnet"
    DCR = "decred:mainnet"
    XEM = "nem:mainnet"
    XTZ = "tezos:mainnet"


class Finality(StrEnum):
    PENDING = "pending"
    INCLUDED = "included"
    CONFIRMED = "confirmed"
    FINALIZED = "finalized"
    REORGANIZED = "reorganized"
    ORPHANED = "orphaned"
    PROVIDER_ARCHIVE = "historical provider aggregate · block finality unverified"


@dataclass(frozen=True)
class Asset:
    chain: Chain
    symbol: str
    decimals: int
    kind: Literal["native", "erc20", "spl", "wrapped", "bridged", "liquid staking"] = "native"
    address: str | None = None

    def __post_init__(self):
        if not isinstance(self.chain, Chain) or not re.fullmatch(
            r"[A-Z][A-Z0-9]{0,11}", self.symbol
        ):
            raise ValueError("Invalid asset identity")
        if type(self.decimals) is not int or not 0 <= self.decimals <= 24:
            raise ValueError("Invalid asset decimals")
        if self.kind == "native":
            if self.address or (self.symbol, self.decimals) != NATIVE_SPEC[self.chain]:
                raise ValueError("Native asset symbol, network or decimals mismatch")
        elif self.kind not in {"erc20", "spl", "wrapped", "bridged", "liquid staking"} or (
            self.chain not in {Chain.ETH, Chain.SOL}
            or self.kind == "erc20"
            and self.chain != Chain.ETH
            or self.kind == "spl"
            and self.chain != Chain.SOL
            or not self.address
            or not re.fullmatch(
                r"0x[0-9a-f]{40}" if self.chain == Chain.ETH else r"[1-9A-HJ-NP-Za-km-z]{32,44}",
                self.address,
            )
        ):
            raise ValueError("A verified chain-level contract or mint identity is required")

    def from_atomic(self, amount: int) -> Decimal:
        if type(amount) is not int or not 0 <= amount < 2**128:
            raise ValueError("Invalid atomic quantity")
        # Construct the Decimal directly so the current context cannot round atomic amounts.
        return Decimal(f"{amount}e-{self.decimals}")


NATIVE_SPEC = {
    Chain.BTC: ("BTC", 8),
    Chain.ETH: ("ETH", 18),
    Chain.SOL: ("SOL", 9),
    Chain.LTC: ("LTC", 8),
    Chain.DOGE: ("DOGE", 8),
    Chain.BCH: ("BCH", 8),
    Chain.XRP: ("XRP", 6),
    Chain.ADA: ("ADA", 6),
    Chain.DASH: ("DASH", 8),
    Chain.ETC: ("ETC", 18),
    Chain.ZEC: ("ZEC", 8),
    Chain.XLM: ("XLM", 7),
    Chain.BSV: ("BSV", 8),
    Chain.BTG: ("BTG", 8),
    Chain.XMR: ("XMR", 12),
    Chain.DCR: ("DCR", 8),
    Chain.XEM: ("XEM", 6),
    Chain.XTZ: ("XTZ", 6),
}
NATIVE = {chain: Asset(chain, *spec) for chain, spec in NATIVE_SPEC.items()}


@dataclass(frozen=True)
class Stablecoin:
    asset: Asset
    issuer: str
    source: str
    first_metric_day: date
    supply_definition: str = "Coin Metrics current supply for the named Ethereum contract"


STABLES = {
    "usdt_eth": Stablecoin(
        Asset(Chain.ETH, "USDT", 6, "erc20", "0xdac17f958d2ee523a2206206994597c13d831ec7"),
        "Tether",
        "https://tether.to/en/supported-protocols/",
        date(2017, 11, 28),
    ),
    "usdc_eth": Stablecoin(
        Asset(Chain.ETH, "USDC", 6, "erc20", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),
        "Circle",
        "https://developers.circle.com/stablecoins/usdc-contract-addresses",
        date(2018, 8, 3),
    ),
    "dai": Stablecoin(
        Asset(Chain.ETH, "DAI", 18, "erc20", "0x6b175474e89094c44da98b954eedeac495271d0f"),
        "Maker Protocol",
        "https://github.com/makerdao/dss",
        date(2019, 11, 18),
    ),
}


class Metric(StrEnum):
    TRANSACTIONS = "Transactions"
    TRANSFERS = "Transfer count"
    ACTIVE = "Active addresses"
    BALANCES = "Addresses with balance"
    FEES = "Total network fees"
    BLOCKS = "Produced blocks"
    SUBSIDY = "Reported Bitcoin issuance"
    SUPPLY = "Current supply"
    PRICE = "Reference price USD"
    # The following are typed for separately verified transaction or economic feeds.
    UTILIZATION = "Capacity utilization"
    LARGE_COUNT = "Large transfer count"
    EXCHANGE_IN = "Covered exchange inflows"
    EXCHANGE_OUT = "Covered exchange outflows"
    TVL = "DeFi TVL USD"
    TVL_QUANTITY = "TVL quantity contribution USD"
    HASHRATE = "Estimated hash rate"
    OLD_SPENT = "Older output volume"
    MVRV = "Market value to realized value"


COUNTS = {
    Metric.TRANSACTIONS,
    Metric.TRANSFERS,
    Metric.ACTIVE,
    Metric.BALANCES,
    Metric.BLOCKS,
    Metric.LARGE_COUNT,
}
NATIVE_METRICS = {
    Metric.FEES,
    Metric.SUBSIDY,
    Metric.SUPPLY,
    Metric.EXCHANGE_IN,
    Metric.EXCHANGE_OUT,
    Metric.OLD_SPENT,
}
BTC_ONLY = {Metric.SUBSIDY, Metric.HASHRATE, Metric.OLD_SPENT, Metric.MVRV}


def unit(metric: Metric, asset: Asset) -> str:
    if metric in COUNTS:
        return "count"
    if metric in NATIVE_METRICS:
        return asset.symbol
    if metric in {Metric.TVL, Metric.TVL_QUANTITY}:
        return "USD"
    if metric == Metric.PRICE:
        return f"USD/{asset.symbol}"
    return "hash/s" if metric == Metric.HASHRATE else "ratio"


@dataclass(frozen=True)
class Receipt:
    source: str
    dataset: str
    fingerprint: str
    acquired: datetime
    origin: Literal["direct", "imported", "synthetic"]
    permission: str
    attested: bool = False
    companion_matched: bool = False

    def __post_init__(self):
        utc(self.acquired)
        if (
            self.origin not in {"direct", "imported", "synthetic"}
            or not self.source
            or not self.dataset
            or not self.permission
            or not re.fullmatch(r"[0-9a-f]{64}", self.fingerprint)
            or self.origin == "imported"
            and not self.attested
        ):
            raise ValueError("Invalid or unattested dataset receipt")


@dataclass(frozen=True)
class Observation:
    asset: Asset
    metric: Metric
    value: Decimal
    start: datetime
    end: datetime
    receipt: Receipt
    revision: str
    method: str
    finality: Finality
    published: datetime | None = None
    source_completion: datetime | None = None

    def __post_init__(self):
        value = decimal(self.value, signed=self.metric == Metric.TVL_QUANTITY)
        if (
            type(self.value) is not Decimal
            or not isinstance(self.metric, Metric)
            or not isinstance(self.finality, Finality)
            or not utc(self.start) < utc(self.end) <= utc(self.receipt.acquired)
            or not re.fullmatch(r"[0-9a-f]{64}", self.revision)
            or not self.method
            or self.published is not None
            and not self.end <= utc(self.published) <= self.receipt.acquired
            or self.source_completion is not None
            and not self.start <= utc(self.source_completion) <= self.receipt.acquired
            or self.metric in BTC_ONLY
            and self.asset != NATIVE[Chain.BTC]
            or self.metric in COUNTS
            and value != value.to_integral_value()
            or self.metric == Metric.PRICE
            and value <= ZERO
            or self.metric == Metric.UTILIZATION
            and value > ONE
        ):
            raise ValueError("Invalid metric value, identity, period or observation clock")

    @property
    def available(self) -> datetime:
        return self.receipt.acquired

    @property
    def unit(self) -> str:
        return unit(self.metric, self.asset)

    @property
    def scope(self) -> tuple:
        return (
            self.asset,
            self.metric,
            self.unit,
            self.receipt.dataset,
            self.receipt.source,
            self.receipt.permission,
            self.method,
            self.end - self.start,
            self.finality,
            self.receipt.origin == "synthetic",
        )

    def visible(self, cutoff: datetime) -> bool:
        return self.available <= utc(cutoff) and self.finality in {
            Finality.PROVIDER_ARCHIVE,
            Finality.FINALIZED,
        }


@dataclass(frozen=True)
class Withdrawal:
    """Explicit withdrawal with a reference to the revoked observation and a new receipt."""

    prior: Observation
    receipt: Receipt
    reason: str

    def __post_init__(self):
        before = self.prior.receipt
        if (
            not self.reason.strip()
            or self.receipt.acquired <= before.acquired
            or (self.receipt.dataset, self.receipt.source, self.receipt.permission)
            != (before.dataset, before.source, before.permission)
            or (self.receipt.origin == "synthetic") != (before.origin == "synthetic")
        ):
            raise ValueError("Invalid withdrawal provenance")

    @property
    def available(self) -> datetime:
        return self.receipt.acquired


def revision(*parts: object) -> str:
    return sha256(repr((VERSION, *parts)).encode()).hexdigest()
