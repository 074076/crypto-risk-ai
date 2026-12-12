"""Reconstructed crisis indicators and compatible historical comparisons."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from cryptorisk.macro.analytics import derive_book
from cryptorisk.macro.contracts import Basis, Book
from cryptorisk.onchain.context import derivatives_context, sentiment_context
from cryptorisk.onchain.contracts import DAY, NATIVE, Chain, midnight, revision, utc
from cryptorisk.onchain.evidence import ResearchCollection


@dataclass(frozen=True)
class Rule:
    name: str
    needed: str
    unit: str
    threshold: Decimal
    direction: int
    days: int
    alternative: str
    operational: bool = True


RULES = (
    Rule(
        "Liquidity stress",
        "US liquidity proxy change",
        "USD billions",
        Decimal(0),
        -1,
        21,
        "Lower proxy values can reflect cash-management decisions or repo substitution.",
    ),
    Rule(
        "Leverage fragility",
        "Settled funding",
        "fraction",
        Decimal(".001"),
        1,
        3,
        "Funding can reflect basis hedges and venue mechanics. It cannot measure gross leverage.",
    ),
    Rule(
        "Counterparty risk",
        "Verified loss-bearing counterparty claim",
        "USD",
        Decimal(0),
        1,
        30,
        "Funding and custody restrictions differ from realized economic loss.",
        operational=False,
    ),
    Rule(
        "Stablecoin instability",
        "Eligible absolute deviation from USD reference",
        "fraction",
        Decimal(".01"),
        1,
        3,
        "Venue liquidity, market conventions and timing can differ from redemption value.",
    ),
    Rule(
        "Market concentration",
        "Eligible beneficial ownership concentration",
        "fraction",
        Decimal(".5"),
        1,
        30,
        "Addresses and accounts can aggregate many beneficial owners.",
        operational=False,
    ),
    Rule(
        "Investor capitulation",
        "Bitcoin-oriented Fear & Greed",
        "index points",
        Decimal(20),
        -1,
        3,
        "The threshold is a sentiment proxy, which may share price-driven inputs.",
    ),
    Rule(
        "Speculative excess",
        "Bitcoin-oriented Fear & Greed",
        "index points",
        Decimal(80),
        1,
        3,
        "High sentiment may follow price momentum rather than speculative leverage.",
    ),
    Rule(
        "Macroeconomic deterioration",
        "US unemployment rate change",
        "percentage points",
        Decimal(".2"),
        1,
        55,
        "Sampling, changes in participation and subsequent revisions may affect the rate.",
    ),
    Rule(
        "Cross-market contagion",
        "Verified disjoint cross-market loss attribution",
        "USD",
        Decimal(0),
        1,
        30,
        "Co-movement alone cannot distinguish common shocks from transmission.",
        operational=False,
    ),
    Rule(
        "Recovery conditions",
        "US real GDP quarterly growth",
        "fraction",
        Decimal(0),
        1,
        135,
        "GDP growth can coexist with unrecovered prices or creditor losses.",
    ),
)


@dataclass(frozen=True)
class Indicator:
    name: str
    unit: str
    value: Decimal
    measured: datetime
    known: datetime
    inputs: tuple[str, ...]

    @property
    def identity(self):
        return revision("crisis-indicator-v1", self)


@dataclass(frozen=True)
class Finding:
    rule: Rule
    state: str
    observation: Indicator | None
    comparison_limit: str


def reconstruct(
    book: Book,
    cutoff,
    *,
    basis: Basis,
    permitted: bool,
    sentiment=None,
    derivatives=None,
    derivative_permission: bool = False,
    peg_collection: ResearchCollection | None = None,
    peg_permission: bool = False,
) -> tuple[Indicator, ...]:
    if not permitted:
        return ()
    cutoff = utc(cutoff)
    if not isinstance(book, Book) or not isinstance(basis, Basis):
        raise ValueError("Admitted crisis source book and information mode required")
    if peg_collection is not None and not isinstance(peg_collection, ResearchCollection):
        raise ValueError("USDC evidence requires an admitted Phase 06 collection")
    used = {
        "US liquidity proxy change",
        "US unemployment rate change",
        "US real GDP quarterly growth",
    }
    facts = []
    for f in derive_book(book, cutoff, basis, permitted=True):
        if f.name not in used:
            continue
        boundary = max(midnight(r.period[1]) for r in f.witnesses)
        availability = (
            max(r.public_at for r in f.witnesses) if basis == Basis.PUBLIC else f.available
        )
        facts.append(
            Indicator(
                f.name,
                f.unit,
                f.value,
                boundary,
                availability,
                tuple(r.identity for r in f.witnesses),
            )
        )
    if basis == Basis.PUBLIC:
        # These other inputs expose actual clocks, not independently verified public vintages.
        return tuple(facts)
    btc = NATIVE[Chain.BTC]
    end = midnight(cutoff.date())
    for name, ctx in (
        ("Bitcoin-oriented Fear & Greed", sentiment_context(sentiment, btc, end, cutoff)),
        (
            "Settled funding",
            derivatives_context(derivatives, btc, end, cutoff, permitted=derivative_permission),
        ),
    ):
        if ctx:
            facts.append(
                Indicator(name, ctx.unit, ctx.value, ctx.measured, ctx.available, ctx.revisions)
            )
    from cryptorisk.onchain.contracts import PERMISSION, Metric
    from cryptorisk.onchain.sources import SPECS

    eligible = []
    spec = SPECS["usdc_eth"]
    peg_snapshot = (
        peg_collection.snapshot("usdc_eth", cutoff, permitted=peg_permission)
        if peg_collection is not None
        else None
    )
    for row in peg_snapshot.rows if peg_snapshot else ():
        if (
            row.asset == spec.asset
            and row.metric == Metric.PRICE
            and row.unit == "USD/USDC"
            and row.visible(cutoff)
            and row.end <= end
            and row.receipt.origin != "synthetic"
            and (row.receipt.dataset, row.receipt.source, row.receipt.permission)
            == (spec.dataset, spec.url, PERMISSION)
        ):
            eligible.append(row)
    if eligible:
        latest = max(row.end for row in eligible)
        if any(
            issue.metric == Metric.PRICE and midnight(issue.day) + DAY >= latest
            for issue in peg_snapshot.issues
        ):
            return tuple(facts)
        candidates = {row for row in eligible if row.end == latest}
        if len(candidates) != 1:
            raise ValueError("Conflicting USDC mark revisions")
        row = candidates.pop()
        from cryptorisk.onchain.economics import peg_deviation

        facts.append(
            Indicator(
                RULES[3].needed,
                "fraction",
                abs(peg_deviation(row.value)),
                row.end,
                row.available,
                (row.revision,),
            )
        )
    if len({f.name for f in facts}) != len(facts):
        raise ValueError("Conflicting crisis observations")
    return tuple(facts)


def assess(book, cutoff, *, basis, permitted, claims=None, **sources) -> tuple[Finding, ...]:
    expected = reconstruct(book, cutoff, basis=basis, permitted=permitted, **sources)
    if claims is not None and tuple(claims) != expected:
        raise ValueError("Claim does not match reconstructed crisis witnesses")
    observations = {f.name: f for f in expected}
    output = []
    for rule in RULES:
        fact = observations.get(rule.needed)
        if not rule.operational:
            state = "Unavailable"
        elif fact is None or fact.unit != rule.unit or fact.known > utc(cutoff):
            state = "Insufficient evidence"
        elif utc(cutoff) - fact.measured > rule.days * DAY:
            state = "Stale"
        elif fact.value == rule.threshold:
            state = "Mixed"
        elif (fact.value - rule.threshold) * rule.direction > 0:
            state = "Supported"
        else:
            state = "Contradicted"
        output.append(Finding(rule, state, fact, rule.alternative))
    return tuple(output)


@dataclass(frozen=True)
class Comparison:
    historical: tuple[Finding, ...]
    current: tuple[Finding, ...]
    states: tuple[tuple[str, str], ...]


def comparisons(
    book: Book,
    *,
    historical_cutoff: datetime,
    current_cutoff: datetime,
    current_basis: Basis,
    permitted: bool,
    **sources,
) -> Comparison:
    """Reconstruct both sides from admitted witnesses and their own information clocks."""
    if utc(historical_cutoff) > utc(current_cutoff):
        raise ValueError("Historical cutoff cannot follow the current comparison cutoff")
    if "claims" in sources:
        raise ValueError("Comparisons must reconstruct source evidence")
    previous = assess(book, historical_cutoff, basis=Basis.RECORDED, permitted=permitted, **sources)
    current = assess(book, current_cutoff, basis=current_basis, permitted=permitted, **sources)
    eligible = {"Mixed", "Supported", "Contradicted"}
    states = tuple(
        (
            old.rule.name,
            "Unavailable"
            if old.state not in eligible or new.state not in eligible
            else "Similar rule state"
            if old.state == new.state
            else "Different rule state",
        )
        for old, new in zip(previous, current, strict=True)
    )
    return Comparison(previous, current, states)
