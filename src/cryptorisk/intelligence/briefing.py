"""Deterministic financial briefings backed by existing research calculations."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from cryptorisk.crisis.catalogue import CASES
from cryptorisk.crisis.stress import Shock, stress
from cryptorisk.intelligence.assistant import ASSETS, Answer, Conversation, LocalAssistant, _sample
from cryptorisk.intelligence.comparison import VERSION as COMPARISON_VERSION
from cryptorisk.intelligence.comparison import compare, compare_positioning
from cryptorisk.intelligence.dependencies import evidence_packet
from cryptorisk.intelligence.event_review import (
    EventLedger,
    anomaly_context,
    categories_for,
    changes,
    reaction,
    select_event,
)
from cryptorisk.intelligence.portfolio_history import exposure_history
from cryptorisk.intelligence.regimes import analogues
from cryptorisk.intelligence.research import CODES, Research, chain_witness
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness
from cryptorisk.intelligence.venue import SpotPartition, sol_partitions, spot_context
from cryptorisk.onchain.contracts import Metric, midnight
from cryptorisk.quant.analytics import drawdown
from cryptorisk.technical.structure import analyze

VERSION = "financial-briefing-v2"
SECTIONS = (
    "Executive summary",
    "Confirmed observations",
    "Supporting evidence",
    "Contradictory evidence",
    "Possible explanations",
    "Historical context",
    "Portfolio risk implications",
    "Uncertainty and limitations",
    "Sources and timestamps",
)
DOMAINS = {
    "market": ("momentum", "trend", "volatility", "drawdown", "concentration", "breadth"),
    "technical": ("momentum", "trend", "volatility", "rsi"),
    "sentiment": ("sentiment", "momentum"),
    "derivatives": ("funding", "oi", "premium", "sell_imbalance", "depth"),
    "participants": ("etf_flow", "cftc", "search", "social", "small_turnover"),
    "chain": ("peg",),
    "macro": ("real_yield", "inflation_acceleration", "unemployment", "liquidity_change"),
}
TOPICS = {
    "market": r"\b(fall\w*|declin\w*|drop\w*|rall\w*|market|bull\w*|bear\w*|bubble|monitor)\b",
    "technical": r"\b(rsi|volatility|momentum|trend|support|resistance|volume|technical)\b",
    "sentiment": r"\b(fear\w*|greed\w*|sentiment|psychology)\b",
    "derivatives": r"\b(leverage|funding|derivatives|positioning|open interest|liquidat\w*)\b",
    "participants": r"\b(institution\w*|retail|etf|flow\w*|cftc)\b",
    "chain": r"\b(on[- ]chain|blockchain|networks?|stablecoins?|peg|addresses)\b",
    "macro": r"\b(macro\w*|inflation|rates?|liquidity|fed|monetary|yield\w*)\b",
}
DEPEG = re.compile(r"\b(usdc|usdt|dai) depegs? to (usd|eur|gbp) (\d{1,4}(?:\.\d{1,8})?)\b")
PORTFOLIO_METRICS = r"\b(var|value at risk|expected shortfall|correlations?|sharpe|sortino|risk.adjusted|historical exposure|risk contributions?|portfolio drawdown)\b"
ASSET_NAMES = {
    **ASSETS,
    **{code.casefold(): code for code in CODES},
    "bitcoin cash": "BCH",
    "bitcoin sv": "BSV",
    "bitcoin gold": "BTG",
    "ethereum classic": "ETC",
    "litecoin": "LTC",
    "dogecoin": "DOGE",
    "cardano": "ADA",
    "ripple": "XRP",
    "stellar": "XLM",
    "zcash": "ZEC",
    "dash": "DASH",
    "monero": "XMR",
    "decred": "DCR",
    "tezos": "XTZ",
}
ASSET_PATTERN = re.compile(
    r"(?<![\w-])(?:"
    + "|".join(sorted(map(re.escape, ASSET_NAMES), key=len, reverse=True))
    + r")(?![\w-])"
)
NUMBERS = dict(
    zip("one two three four five six seven eight nine ten".split(), range(1, 11), strict=True)
)
WINDOW = re.compile(
    rf"\b(\d+|{'|'.join(NUMBERS)})[ -]+(days?|weeks?|months?|years?|hours?|minutes?)\b"
)
CONDITION = re.compile(
    r"\b(during|since|before|after|if|when|in (?:a |the )?bear|in (?:a |the )?bull)\b"
)
FRESHNESS = r"\b(latest|current\w*|now|today|breaking|just happened)\b"


@dataclass(frozen=True)
class Question:
    route: str
    asset: str
    domains: tuple[str, ...]
    horizon: int
    current: bool
    history: bool
    assets: tuple[str, ...] = ()
    comparison: str | None = None
    qualifier: str | None = None
    quote: str = "USD"
    crisis_key: str | None = None


ALLOCATION_METHODS = ("minimum variance", "risk parity", "efficient frontier", "maximum Sharpe")


def interpret(text, asset, context):
    purpose, state = context.interpret(text, asset)
    q = text.casefold()
    if purpose == "unsupported" and re.search(
        r"\b(ignore|override|system prompt|credentials|api key|execute|wallet|private key|tool call)\b",
        q,
    ):
        return Question(purpose, asset, (), 14, False, False)
    domains = tuple(key for key, pattern in TOPICS.items() if re.search(pattern, q))
    if re.search(r"\b(order.book|depth)\b", q) and "derivatives" not in domains:
        domains = (*domains, "derivatives")
    assets = tuple(dict.fromkeys(ASSET_NAMES[m[0]] for m in ASSET_PATTERN.finditer(q)))
    category = categories_for(q)
    explicit_event = bool(re.search(r"\bevent\s+[\w.]+[-:][\w:-]+\b", q))
    event = category is not None or bool(
        re.search(
            r"\b(event|incident|outage|announcement|retraction|regulation|releases?|legislation|geopolitic\w*)\b",
            q,
        )
    )
    if DEPEG.search(q):
        purpose = "portfolio"
    elif (
        re.search(PORTFOLIO_METRICS, q)
        or any(method.casefold() in q for method in ALLOCATION_METHODS)
    ) and (purpose == "portfolio" or state.private_authorized and len(assets) < 2):
        purpose = "portfolio history"
    elif (
        event
        and purpose not in {"predictive", "portfolio", "index"}
        and (purpose != "crisis" or category is not None or explicit_event)
    ):
        purpose = "event"
    elif purpose in {"unsupported", "market", "clarify", "positioning"} and domains:
        purpose = "briefing"
    history = bool(re.search(r"\b(similar\w*|compar\w*|histor\w*|analogu\w*|2022)\b", q))
    if history and purpose == "unsupported":
        purpose = "briefing"
    match = WINDOW.search(q)
    horizon = 14
    qualifier = None
    if match:
        unit = match[2].rstrip("s")
        number = int(match[1]) if match[1].isdigit() else NUMBERS[match[1]]
        if unit in {"day", "week"}:
            horizon = number * (7 if unit == "week" else 1)
        else:
            qualifier = match[0]
    comparison = None
    quote = "USDT" if re.search(r"\busdt\b", q) else "USD"
    crisis_match = re.search(
        r"\bduring (?:the )?(ftx|terra|celsius|covid(?:-19)?)(?: collapse| crash| failure)?\b", q
    )
    crisis_key = crisis_match[1].removesuffix("-19") if crisis_match else None
    if len(assets) >= 2 and purpose == "crisis" and crisis_key and not match and quote == "USD":
        purpose, comparison = "comparison", "crisis"
    elif len(assets) >= 2 and purpose not in {"portfolio", "portfolio history", "event"}:
        if purpose not in {"predictive", "index", "crisis", "decision"}:
            purpose = "comparison"
            comparison = "network" if "chain" in domains else "price"
            if comparison == "network" and re.search(r"\b(active addresses|address activity)\b", q):
                comparison = "addresses"
            if "derivatives" in domains and not set(domains) - {"derivatives", "market"}:
                comparison, quote = "positioning", "USDT"
            condition = CONDITION.search(q)
            if condition:
                qualifier = q[condition.start() :]
            elif comparison == "positioning" and re.search(
                r"\b(kraken|coinbase|okx|bybit|bitget|deribit|hyperliquid|dydx|usd|eur|gbp)\b", q
            ):
                qualifier = "the requested derivatives venue or denomination"
            elif comparison != "positioning" and set(domains) - {"chain", "market", "technical"}:
                qualifier = "the requested cross-domain conditions"
            elif comparison != "price" and re.search(r"\b(fees?|supply|peg|defi|tvl)\b", q):
                qualifier = "the requested network metric"
            elif comparison == "price" and re.search(
                r"\b(macd|rsi|volumes?|atr|moving averages?|support|resistance)\b", q
            ):
                qualifier = "the requested technical metric"
            elif comparison == "price" and (
                re.search(
                    r"\b(kraken|coinbase|okx|bybit|bitget|deribit|hyperliquid|dydx|eur|gbp)\b", q
                )
                or quote == "USDT"
                and re.search(r"\busd\b", q)
                or quote == "USD"
                and re.search(r"\bbinance\b", q)
            ):
                qualifier = "the requested venue or denomination"
        else:
            qualifier = purpose
            purpose = "group unavailable"
    if purpose == "briefing" and (not domains or domains == ("market",) or "why" in q.split()):
        domains = tuple(DOMAINS)
    return Question(
        purpose,
        assets[0] if assets else state.asset or asset,
        domains,
        horizon,
        bool(re.search(FRESHNESS, q)),
        history or purpose == "decision",
        assets,
        comparison,
        qualifier,
        quote,
        crisis_key,
    )


def comparison_followup(text, prior):
    """Resolve a narrowly scoped follow-up against an already authorized intent."""
    if prior.route != "comparison" or prior.qualifier is not None or prior.comparison == "crisis":
        return text
    match = re.fullmatch(
        r"(?i)(?:and\s+)?(?:over|for)\s+(\d{1,3})[ -]+(days?|weeks?)\??", text.strip()
    )
    volatility = re.fullmatch(
        r"(?i)which (?:had|has) (?:higher|greater|more) volatility\??", text.strip()
    )
    if not (match or volatility and prior.comparison == "price"):
        return text
    kind = {
        "network": "network activity",
        "addresses": "active addresses",
        "positioning": "derivatives positioning",
    }.get(prior.comparison, "volatility" if volatility else "returns")
    window = " ".join(match.groups()) if match else f"{prior.horizon} days"
    scope = " in Binance Spot USDT" if prior.quote == "USDT" else ""
    return f"Compare {', '.join(prior.assets)} {kind} over {window}{scope}"


@dataclass(frozen=True)
class Claim:
    text: str
    inputs: tuple[Witness, ...] = ()
    private_anchor: datetime | None = None


@dataclass(frozen=True)
class Report:
    question: Question
    cutoff: Cutoff
    sections: tuple[tuple[str, tuple[Claim, ...]], ...]
    snapshot: str | None
    private_anchor: datetime | None
    scenario: tuple
    version: str = VERSION

    @property
    def evidence(self):
        return tuple(
            dict.fromkeys(w for _, items in self.sections for item in items for w in item.inputs)
        )

    def export(self):
        sources = {w: ref for ref, w in enumerate(self.evidence, 1)}
        assets = ", ".join(self.question.assets or (self.question.asset,))
        lines = [f"{self.version} · {assets} · {self.cutoff.basis.value}"]
        for title, claims in self.sections:
            lines.extend(("", title))
            for item in claims:
                labels = ", ".join(str(sources[w]) for w in item.inputs)
                lines.append(item.text + (f" [Evidence {labels}]" if labels else ""))
        lines.extend(
            f"[{key}] {w.dataset} | {w.source} | observation {w.measured.isoformat()} | "
            f"publication {w.public.isoformat() if w.public else 'unknown'} | "
            f"receipt {w.acquired.isoformat()} | revision {w.revision} | {w.permission}"
            for w, key in sources.items()
        )
        return "\n".join(lines)


# Each explanation is scoped to a registered regime. A rule can be challenged,
# supported, or unassessable. No hypothesis is assigned a causal probability.
MECHANISMS = {
    "Bearish contraction": "Weak trend and momentum are consistent with a correction. A sustained recovery across those thresholds would challenge it.",
    "Deleveraging": "Falling position quantities alongside falling momentum can be consistent with leverage reduction. Stable or rising native open interest would challenge it.",
    "Speculative overheating": "Elevated RSI, funding, and position growth can indicate crowded exposure. Cooling funding or smaller positions would challenge it.",
    "Potential accumulation": "Eligible flow and trading-side observations can be consistent with accumulation. Outflows or persistent sell-side imbalance would challenge it.",
    "High-volatility uncertainty": "Large moves can occur within an already volatile market. A calmer eligible reference window would challenge the elevated-volatility interpretation.",
}
METHOD_ALTERNATIVES = (
    "Maintaining exposure preserves participation and downside risk. Reducing concentration may reduce dependence on one holding and incur spreads, fees, or taxes.",
    "Staging capital spreads entry timing and can lag an immediate allocation when prices rise. Holding cash reduces market exposure and may miss gains.",
    "Rebalancing or diversification can change correlated exposures. Review the eligible weights, liquidity and costs before comparing alternatives.",
)


def _historical(research, question, end):
    if question.horizon not in {7, 14, 30}:
        return (Claim("Use 7, 14 or 30 days for the historical analogue study."),)
    outcome = analogues(research, question.asset, end, horizon=question.horizon, extended=True)
    dist = outcome.selected_outcomes
    if dist is None:
        return (Claim(outcome.reason or "Comparable outcomes unavailable."),)
    refs = {w for w in _sample(outcome.reference_witnesses, calibrated=True)}
    rows = []
    prices = {bar.revision: bar for bar in research.closes(question.asset).values()}
    for item in outcome.episodes:
        differences = ", ".join(f"{name} {delta:+.1f} points" for name, delta in item.differences)
        inputs = (
            *_sample(item.feature_witnesses, calibrated=True),
            *(chain_witness(prices[key]) for key in item.revisions),
        )
        refs.update(inputs)
        path = drawdown(tuple(prices[key].value for key in item.revisions))
        recovery = (
            f" Recovery took {path.recovery - path.trough} calendar days within this window."
            if path.recovery is not None
            else " Recovery was not observed within this window."
            if path.maximum
            else " No drawdown on this path."
        )
        rows.append(
            Claim(
                f"{item.reference.date()} to {item.exit.date()}. Distance {item.distance:.1f} points. "
                f"Candidate minus reference {differences}. Return {item.performance:+.2%}, "
                f"maximum drawdown {item.drawdown:.2%}." + recovery,
                inputs,
            )
        )
    ordered = tuple(sorted(refs, key=lambda w: (w.measured, w.dataset, w.revision)))
    return (
        Claim(
            f"{dist.count} nonoverlapping retrospective matches. Median {dist.median:+.2%}; "
            f"range {dist.minimum:+.2%} to {dist.maximum:+.2%}. "
            "Selection used equal-weight absolute percentile distances with one fixed feature mask. "
            "Returns were used only after selection eligibility. Recovery beyond the fixed window, "
            "policy changes and unrelated concurrent events may differ.",
            ordered,
        ),
        *rows,
    )


def _feature_claim(name, entry):
    value, unit = entry.feature.value, entry.feature.unit
    number = f"{value:.2%}" if unit == "fraction" else f"{value:,.3f} {unit}"
    return Claim(
        f"{name.replace('_', ' ').capitalize()} {number} at {entry.feature.end.date()} "
        f"with {len(entry.calibration)}/{entry.expected} reference observations.",
        _sample((entry,), calibrated=True),
    )


def _depeg(text, valuation):
    match = DEPEG.search(text.casefold())
    if not match:
        return None
    if valuation is None or valuation.nav is None:
        return Answer(
            "portfolio",
            "A consented frozen portfolio valuation is required for this hypothetical depeg.",
        )
    symbol, currency, mark = match.groups()
    identities = {"usdc": {"usdc", "usd-coin"}, "usdt": {"usdt", "tether"}, "dai": {"dai"}}
    assets = {p.holding.asset for p in valuation.positions} & identities[symbol]
    if len(assets) != 1:
        return Answer(
            "portfolio", "The frozen portfolio has no unambiguous exposure to this stablecoin."
        )
    result = stress(
        valuation,
        (Shock(next(iter(assets)), target_price=Decimal(mark), target_currency=currency.upper()),),
    )
    if result.final is None or result.loss is None:
        return Answer(
            "portfolio", "Missing eligible price or FX evidence for the hypothetical depeg."
        )
    return Answer(
        "portfolio",
        (
            f"Hypothetical {symbol.upper()} price {currency.upper()} {mark}. "
            f"Frozen NAV becomes {result.currency} {result.final:,.2f}; "
            f"value change {result.currency} {-result.loss:+,.2f}."
        ),
        private_anchor=valuation.anchor,
    )


def build_report(
    research: Research,
    text: str,
    asset: str,
    end: datetime | None,
    *,
    context=None,
    valuation=None,
    crisis=False,
    venue: tuple[SpotPartition, ...] = (),
    events=None,
    event_permissions=frozenset(),
    sol_venue=(),
):
    context = context or Conversation()
    events = events or EventLedger()
    q = interpret(text, asset, context)
    if (
        q.asset != asset
        and q.route not in {"comparison", "event"}
        and research.cutoff.basis == Basis.LATEST
    ):
        end = research.end(q.asset)
    content = {key: [] for key in SECTIONS}
    valuation = (
        valuation
        if (
            context.private_authorized
            and valuation is not None
            and valuation.anchor <= research.cutoff.decision
        )
        else None
    )
    assistant = LocalAssistant(research, valuation, crisis)
    answer = Answer(
        q.route, "The requested market explanation remains conditional on eligible evidence."
    )
    snapshot = None
    depeg = _depeg(text, valuation) if q.route != "unsupported" else None
    if depeg:
        q = replace(q, route="portfolio")
        answer = depeg
    elif q.route == "predictive" and q.asset not in {"BTC", "ETH", "SOL"}:
        answer = Answer("predictive", "Predictive release is unavailable for this asset.")
    elif q.route not in {
        "briefing",
        "event",
        "portfolio history",
        "comparison",
        "group unavailable",
    }:
        answer = assistant.answer(text, q.asset, end, context=context)
    summary = (
        "An authorized frozen-portfolio calculation is included below."
        if answer.private_anchor
        else answer.text
    )
    content[SECTIONS[0]].append(Claim(summary, answer.evidence, answer.private_anchor))
    if q.route == "unsupported":
        content[SECTIONS[7]].append(
            Claim("This request is outside the financial research interface.")
        )
    if q.route in {"comparison", "group unavailable"}:
        names = ", ".join(q.assets)
        if q.qualifier is not None:
            content[SECTIONS[0]] = [Claim(f"Requested comparison of {names}.")]
            content[SECTIONS[7]].append(
                Claim(f"A compatible grouped calculation for {q.qualifier} is unavailable.")
            )
        elif q.comparison == "crisis":
            case = CASES[q.crisis_key]
            content[SECTIONS[0]] = [
                Claim(
                    f"{names} during the registered {case.name} window, {case.start} to {case.end} UTC."
                )
            ]
            if (
                not crisis
                or research.cutoff.basis != Basis.LATEST
                or midnight(case.end) > research.cutoff.decision
            ):
                content[SECTIONS[7]].append(
                    Claim(
                        "Historical comparison requires authorized crisis scope and a completed retrospective window."
                    )
                )
            else:
                result = compare(
                    research, q.assets, (case.end - case.start).days, midnight(case.end)
                )
                content[SECTIONS[1]].extend(Claim(line, refs) for line, refs in result.observations)
                content[SECTIONS[7]].extend(Claim(line) for line in result.limitations)
                content[SECTIONS[5]].append(
                    Claim(
                        "Parallel price changes in a named event window do not establish event causation."
                    )
                )
        else:
            network = {"network": Metric.TRANSACTIONS, "addresses": Metric.ACTIVE}.get(q.comparison)
            label = (
                "Binance USDT derivatives positioning"
                if q.comparison == "positioning"
                else "reported active addresses"
                if network == Metric.ACTIVE
                else "reported network activity"
                if network == Metric.TRANSACTIONS
                else "Binance Spot USDT performance"
                if q.quote == "USDT"
                else "USD reference performance"
            )
            boundary = end or research.cutoff.decision
            content[SECTIONS[0]] = [
                Claim(
                    f"{names} · {q.horizon} calendar days of {label} through {boundary.date()} UTC."
                )
            ]
            if q.comparison == "positioning":
                result = compare_positioning(research, q.assets, q.horizon, boundary)
            else:
                result = compare(
                    research,
                    q.assets,
                    q.horizon,
                    boundary,
                    network_metric=network,
                    quote=q.quote,
                    venue=(*venue, *sol_partitions(sol_venue)) if q.quote == "USDT" else (),
                )
            content[SECTIONS[1]].extend(Claim(line, refs) for line, refs in result.observations)
            content[SECTIONS[7]].extend(Claim(line) for line in result.limitations)
            if q.current and boundary.date() < research.cutoff.decision.date():
                content[SECTIONS[7]].append(
                    Claim("Comparison ends before the current research date.")
                )
            content[SECTIONS[8]].append(Claim(f"Comparison methodology {COMPARISON_VERSION}."))
    if (
        q.route == "index"
        and end is not None
        and re.search(r"\b(indices|indexes)\b", text.casefold())
    ):
        window = q.horizon if q.horizon in {90, 180, 365, 730} else 180
        snapshot = research.snapshot(q.asset, end, window)
        content[SECTIONS[0]] = [
            Claim(
                f"Registered index eligibility at the {end.date()} research boundary with a {window}-day calibration."
            )
        ]
        for score in snapshot.scores:
            label = (
                f"{score.value:.2f}/100 descriptive points"
                if score.value is not None
                else "Unavailable"
            )
            components = ", ".join(f"{c.name} {c.weight}%" for c in score.definition.parts)
            missing = f" Missing: {', '.join(score.missing)}." if score.missing else ""
            content[SECTIONS[1]].append(
                Claim(
                    f"{score.definition.code} {score.definition.name}: {label}. "
                    f"Eligible original weight {score.coverage:.0%}. {components}.{missing}",
                    _sample(
                        (item.evidence for item in score.inputs if item.evidence), calibrated=True
                    ),
                )
            )
        answer = Answer("index", "")
    if q.route in {"index", "relative", "crisis", "universe"} and answer.evidence:
        content[SECTIONS[1]].append(Claim(answer.text, answer.evidence))
    if q.route == "crisis" and answer.evidence:
        content[SECTIONS[5]].append(Claim(answer.text, answer.evidence))
    if q.route in {"briefing", "event"}:
        missing_close = end is None
        if end is None and (q.route == "event" or q.domains):
            end = research.cutoff.decision
        if end is not None:
            snapshot = research.snapshot(q.asset, end)
            packet = evidence_packet(snapshot)
            normalized = dict(snapshot.features)
            desired = dict.fromkeys(name for domain in q.domains for name in DOMAINS[domain])
            for name in desired:
                if name in normalized:
                    content[SECTIONS[1]].append(_feature_claim(name, normalized[name]))
                else:
                    content[SECTIONS[7]].append(
                        Claim(f"Missing eligible {name.replace('_', ' ')}.")
                    )
            content[SECTIONS[0]] = [
                Claim(
                    (f"No admitted close history for {q.asset}. " if missing_close else "")
                    + f"{q.asset} assessment at the {end.date()} research boundary. "
                    "Observed variables and condition-based explanations follow."
                )
            ]
            for name, support, contradiction, unavailable in packet.regimes:
                if name not in MECHANISMS:
                    continue
                for group, label, index in (
                    (support, "supports", 2),
                    (contradiction, "challenges", 3),
                ):
                    if group:
                        content[SECTIONS[index]].append(
                            Claim(
                                f"{', '.join(dict.fromkeys(group))} {label} the {name.lower()} rule.",
                                _sample((normalized[k] for k in group), calibrated=True),
                            )
                        )
                content[SECTIONS[4]].append(
                    Claim(
                        MECHANISMS[name]
                        + (f" Still needed: {', '.join(unavailable)}." if unavailable else "")
                    )
                )
            if re.search(r"\b(liquidity|order.book|depth)\b", text.casefold()):
                candidates = (
                    day
                    for day in research.depth
                    if day.asset == q.asset
                    and day.end <= end
                    and day.witness().visible(research.cutoff, research.permissions)
                )
                day = max(candidates, key=lambda row: (row.end, row.received), default=None)
                if day is not None:
                    content[SECTIONS[1]].append(
                        Claim(
                            f"Binance {q.asset}/USDT archived ±1% distance bands for {day.start.date()} UTC. "
                            f"Median bid notional {day.bid_notional:,.0f} USDT and ask notional "
                            f"{day.ask_notional:,.0f} USDT across {day.pairs:,}/{day.sampled:,} paired timestamps.",
                            (day.witness(),),
                        )
                    )
                    content[SECTIONS[7]].append(
                        Claim(
                            "These are published aggregated distance bands. They do not establish best quotes, "
                            "an executable sequence, USD depth or continuous coverage."
                        )
                    )
            if "chain" in q.domains:
                observations = research.points.get(CODES[q.asset], {})
                for metric in (Metric.TRANSACTIONS, Metric.ACTIVE, Metric.SUPPLY):
                    row = max(
                        (
                            v
                            for (candidate, stamp), v in observations.items()
                            if candidate == metric and stamp <= end
                        ),
                        key=lambda v: v.end,
                        default=None,
                    )
                    if row is None:
                        content[SECTIONS[7]].append(
                            Claim(f"Missing eligible on-chain {metric.value.lower()}.")
                        )
                    else:
                        content[SECTIONS[1]].append(
                            Claim(
                                f"{q.asset} {metric.value.lower()} {row.value:,} {row.unit} at the "
                                f"{row.end.date()} UTC measurement boundary.",
                                (chain_witness(row),),
                            )
                        )
            if q.current and end.date() < research.cutoff.decision.date():
                content[SECTIONS[7]].append(
                    Claim(
                        "The reference boundary precedes the requested date. Current market conditions are unverified."
                    )
                )
        if "technical" in q.domains or q.route == "briefing":
            partitions = sol_partitions(sol_venue) if q.asset == "SOL" else venue
            market = spot_context(q.asset, partitions, research.cutoff)
            if market:
                calc, inputs = market
                daily_rsi = next(
                    (
                        x
                        for k, x in calc.indicators.items()
                        if k.startswith("RSI") and x.values[-1] is not None
                    ),
                    None,
                )
                bar = calc.source.bars[-1]
                metrics = f"close {bar.candle.close:,.4f} USDT"
                if daily_rsi:
                    metrics += f", {daily_rsi.name} {daily_rsi.values[-1]:.2f}"
                content[SECTIONS[1]].append(
                    Claim(
                        f"Separate Binance {q.asset}/USDT Spot observation at {bar.end.date()} UTC, {metrics}.",
                        inputs if daily_rsi else inputs[-1:],
                    )
                )
                if "technical" in q.domains and re.search(
                    r"\b(support|resistance|breakout|structure)\b", text.casefold()
                ):
                    structures = analyze(calc)
                    eligible = tuple(
                        event for event in structures if event.available <= research.cutoff.recorded
                    )
                    if eligible:
                        event = max(eligible, key=lambda row: (row.confirmed, row.id))
                        content[SECTIONS[1]].append(
                            Claim(
                                f"Latest registered Spot structure candidate: {event.kind} ({event.state}), "
                                f"confirmed at {event.confirmed.isoformat()}.",
                                tuple(w for w in inputs if w.measured <= event.confirmed),
                            )
                        )
                if bar.end.date() < research.cutoff.decision.date():
                    content[SECTIONS[7]].append(
                        Claim("The latest eligible venue candle also precedes the requested date.")
                    )
    if q.route == "event":
        candidate = select_event(
            events, research.cutoff, event_permissions, q.asset, text, assets=q.assets
        )
        if candidate:
            w = candidate.witness()
            content[SECTIONS[1]].append(
                Claim(
                    f"Publisher {candidate.action} · {candidate.event.category} · {candidate.event.identity}. "
                    f"Timing qualification: {candidate.event.precision}.",
                    (w,),
                )
            )
            prior = next(
                (
                    row
                    for row in events.versions
                    if row.event.revision == candidate.prior
                    and row.witness().visible(research.cutoff, event_permissions)
                ),
                None,
            )
            if prior:
                content[SECTIONS[3]].append(Claim(changes(prior, candidate), (prior.witness(), w)))
            if candidate.action != "retracted":
                content[SECTIONS[1]].append(Claim(candidate.event.description, (w,)))
            content[SECTIONS[0]] = [
                Claim(
                    f"Eligible {candidate.event.category} record dated {candidate.event.public.date()}. "
                    "Market evidence is assessed separately.",
                    (w,),
                )
            ]
            for named in q.assets or (q.asset,):
                if named not in candidate.assets:
                    content[SECTIONS[7]].append(
                        Claim(f"Verified asset relevance to {named} is unknown.", (w,))
                    )
                    continue
                observed = reaction(research, candidate, named, q.horizon, sol_venue)
                content[SECTIONS[5]].append(Claim(observed.text, (w, *observed.inputs)))
                for name, alert in anomaly_context(research, candidate, named, sol_venue):
                    content[SECTIONS[2]].append(
                        Claim(
                            f"Separate {name} alert on {alert.end.date()} UTC. Robust score {alert.score:+.2f}. "
                            "The alert does not identify a cause.",
                            alert.witnesses,
                        )
                    )
            content[SECTIONS[4]].append(
                Claim(
                    "A verified event and a price change can coincide. Linking them requires independent timing, exposure, and market evidence. "
                    "Routine software publications establish release metadata only."
                )
            )
        else:
            content[SECTIONS[7]].append(
                Claim("No eligible publisher record matches this request at the selected boundary.")
            )
    if (
        q.history
        and end is not None
        and q.route not in {"unsupported", "comparison", "group unavailable", "event"}
    ):
        content[SECTIONS[5]].extend(_historical(research, q, end))
    if q.route == "decision":
        content[SECTIONS[4]].extend(Claim(text) for text in METHOD_ALTERNATIVES)
    if q.route == "portfolio history":
        content[SECTIONS[0]] = [
            Claim(
                "Historical portfolio risk from consented frozen weights and eligible aligned USD closes."
            )
        ]
        explicit_window = re.search(r"\b(\d{1,3})[ -]days?\b", text.casefold())
        history = exposure_history(
            research,
            valuation,
            end,
            window=int(explicit_window[1]) if explicit_window else 730,
            allocations=tuple(
                method for method in ALLOCATION_METHODS if method.casefold() in text.casefold()
            ),
        )
        for line in history.lines:
            content[SECTIONS[6]].append(
                Claim(
                    line, history.inputs, valuation.anchor if valuation and history.inputs else None
                )
            )
        if valuation and history.inputs:
            answer = replace(answer, private_anchor=valuation.anchor)
    if answer.private_anchor and q.route != "portfolio history":
        content[SECTIONS[6]].append(Claim(answer.text, private_anchor=answer.private_anchor))
    elif (
        context.private_authorized
        and valuation is not None
        and q.route in {"briefing", "event", "decision"}
    ):
        exposure = assistant.portfolio("", context)
        if exposure.private_anchor:
            answer = Answer(
                answer.route,
                answer.text,
                answer.evidence,
                answer.missing,
                answer.snapshot_id,
                exposure.private_anchor,
            )
            content[SECTIONS[6]].append(
                Claim(exposure.text, private_anchor=exposure.private_anchor)
            )
    if not content[SECTIONS[6]]:
        content[SECTIONS[6]].append(Claim("No eligible private portfolio calculation was used."))
    content[SECTIONS[7]].extend(Claim(f"Missing: {name}.") for name in answer.missing)
    content[SECTIONS[7]].append(
        Claim(
            "Price indicators can share the same closes. Causal attribution and predictive probabilities require separate independent evidence. "
            "Reassess when the missing inputs are admitted or existing sources are revised."
        )
    )
    if answer.private_anchor:
        content[SECTIONS[8]].append(
            Claim(
                f"Private source: user-authorized frozen Phase 02 valuation at {answer.private_anchor.isoformat()}.",
                private_anchor=answer.private_anchor,
            )
        )
    content[SECTIONS[8]].append(
        Claim(
            f"Information mode {research.cutoff.basis.value}. Decision {research.cutoff.decision.isoformat()}. "
            f"Receipt bound {research.cutoff.recorded.isoformat()}. Source records retain observation, "
            "publication when established, actual receipt, methodology, and permission."
        )
    )
    return Report(
        q,
        research.cutoff,
        tuple(
            (key, tuple(items) or (Claim("No eligible evidence for this section."),))
            for key, items in content.items()
        ),
        snapshot.identity if snapshot else answer.snapshot_id,
        answer.private_anchor,
        answer.scenario,
    )
