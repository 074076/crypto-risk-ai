"""Documented relationships and bounded hypothetical unsecured credit propagation."""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Literal

from cryptorisk.crisis.catalogue import MILESTONES
from cryptorisk.crisis.stress import amount
from cryptorisk.quant.portfolio import ACCOUNTING_PRECISION, ONE, ZERO


@dataclass(frozen=True)
class Relationship:
    case: str
    source: str
    destination: str
    channel: str
    status: Literal["Verified operation", "Reported, verification pending", "Hypothesis"]
    witness: str | None = None


CHANNELS = (
    *(
        Relationship(
            "terra",
            "Terra Classic",
            chain,
            "IBC channel closure",
            "Verified operation",
            MILESTONES[1].milestone.version,
        )
        for chain in ("Osmosis", "Crescent", "Juno")
    ),
    Relationship(
        "usdc",
        "Silicon Valley Bank",
        "Circle / USDC",
        "Reserve access",
        "Reported, verification pending",
    ),
    Relationship(
        "ftx",
        "FTX custody",
        "Customers",
        "Withdrawal and custody interruption",
        "Reported, verification pending",
    ),
    Relationship(
        "three-arrows", "3AC", "Crypto lenders", "Counterparty credit exposure", "Hypothesis"
    ),
    Relationship(
        "celsius",
        "Crypto lenders",
        "Celsius",
        "Potential common collateral and funding pressures",
        "Hypothesis",
    ),
    Relationship(
        "global-financial",
        "Wholesale funding markets",
        "Leveraged intermediaries",
        "Collateral haircut and funding rollover",
        "Hypothesis",
    ),
    Relationship(
        "euro-debt",
        "Sovereign issuers",
        "Domestic banks",
        "Collateral and balance sheets",
        "Hypothesis",
    ),
)


@dataclass(frozen=True)
class CreditEdge:
    debtor: str
    creditor: str
    net_exposure: Decimal

    def __post_init__(self):
        if not self.debtor or not self.creditor or self.debtor == self.creditor:
            raise ValueError("Credit edges must connect distinct identified entities")
        amount(self.net_exposure, ZERO, Decimal("1e24"))


@dataclass(frozen=True)
class Propagation:
    defaults: tuple[tuple[str, ...], ...]
    impairment: dict[str, Decimal]
    priced_edges: int


def propagate(
    capital: dict[str, Decimal],
    recovery: dict[str, Decimal],
    initial: frozenset[str],
    edges: tuple[CreditEdge, ...],
) -> Propagation:
    """Assumed net unsecured losses, each ordered debt counted once when a debtor defaults."""
    names = capital.keys()
    if (
        not 1 <= len(names) <= 60
        or len(edges) > 500
        or recovery.keys() != names
        or not initial
        or not initial <= names
        or len({(e.debtor, e.creditor) for e in edges}) != len(edges)
        or any(e.debtor not in names or e.creditor not in names for e in edges)
    ):
        raise ValueError("Identify bounded unique net exposures and a complete recovery model")
    for key in names:
        amount(capital[key], Decimal("0.00000001"), Decimal("1e24"))
        amount(recovery[key], ZERO, ONE)
    impairments = dict.fromkeys(names, ZERO)
    defaulted = set()
    wave = set(initial)
    rounds = []
    priced = {}
    with localcontext() as context:
        context.prec = ACCOUNTING_PRECISION
        while wave:
            rounds.append(tuple(sorted(wave)))
            defaulted.update(wave)
            for edge in edges:
                if edge.debtor in wave:
                    loss = edge.net_exposure * (ONE - recovery[edge.debtor])
                    priced[edge.debtor, edge.creditor] = loss
                    impairments[edge.creditor] += loss
            wave = {key for key in names - defaulted if impairments[key] >= capital[key]}
        if sum(impairments.values(), ZERO) != sum(priced.values(), ZERO):
            raise ArithmeticError("Hypothetical credit impairments do not reconcile")
    return Propagation(tuple(rounds), impairments, len(priced))
