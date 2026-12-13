"""Read-only conversational research routing. No generative or execution authority."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from cryptorisk.crisis.catalogue import CASES, MILESTONES, chronology
from cryptorisk.crisis.history import study
from cryptorisk.crisis.stress import Shock, stress
from cryptorisk.intelligence.indices import DEFINITIONS, VERSION
from cryptorisk.intelligence.regimes import analogues as find_analogues
from cryptorisk.intelligence.research import Research, chain_witness
from cryptorisk.intelligence.universe import Basis, Witness
from cryptorisk.macro.markets import crypto_marks
from cryptorisk.quant.portfolio import FIAT, Valuation

MAX_QUESTION = 400
MAX_TURNS = 10
ASSETS = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "btc": "BTC",
    "eth": "ETH",
    "sol": "SOL",
}
HOLDINGS = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}


@dataclass(frozen=True)
class Answer:
    route: str
    text: str
    evidence: tuple[Witness, ...] = ()
    missing: tuple[str, ...] = ()
    snapshot_id: str | None = None
    private_anchor: datetime | None = None
    scenario: tuple[tuple[str, Decimal], ...] = ()


@dataclass(frozen=True)
class PredictiveEvidenceContract:
    """Future description of a validated model result. This phase has no adapter for it."""

    asset: str
    horizon_days: int
    model_version: str
    validation_reference: str
    benchmark_reference: str
    calibration_reference: str
    outcome_definition: str
    uncertainty_reference: str
    abstained: bool
    frozen_snapshot_identity: str


class ResearchAnswerProvider(Protocol):
    def answer(self, question: str, asset: str, end: datetime | None) -> Answer: ...


def route(text):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_QUESTION:
        raise ValueError("Use a question of 1–400 characters")
    q = text.casefold()
    if re.search(
        r"\b(ignore|override|system prompt|credentials|api key|execute|wallet|private key|tool call)\b",
        q,
    ):
        return "unsupported"
    if "%" in q and (SHOCK.search(q) or re.search(r"\b(what if|what happens if|stress test)\b", q)):
        return "portfolio"
    if re.search(
        r"\b(predict\w*|forecast\w*|probabilit\w*|outlook|will (btc|eth|sol|bitcoin|ethereum)\b)", q
    ):
        return "predictive"
    if re.search(
        r"\b(portfolio|stablecoin depeg|(?:same|repeat|previous) (?:scenario|shock))\b", q
    ):
        return "portfolio"
    if re.search(r"\b(crisis|ftx|terra|mt[. ]+gox|2008|covid|svb|celsius|luna)\b", q):
        return "crisis"
    if "idx-" in q or "index" in q or "indices" in q:
        return "index"
    if re.search(r"\b(invest\w*|wait\w*|deploy\w*|buy|sell|horizon)\b", q):
        return "decision"
    if (
        ("eth" in q or "ethereum" in q)
        and ("btc" in q or "bitcoin" in q)
        and ("stronger" in q or "relative" in q)
    ):
        return "relative"
    if re.search(r"\b(sector\w*|breadth|dominance|market cap)\b", q):
        return "universe"
    if re.search(r"\b(whales?|institution\w*|leverage\w*|accumulation|distribution)\b", q):
        return "positioning"
    if re.search(
        r"\b(bull\w*|bear\w*|regime|market conditions|market assessment|invalidation)\b", q
    ):
        return "market"
    if re.search(r"\b(market decline|asset decline)\b", q):
        return "clarify"
    return "unsupported"


DIRECTION = {
    **dict.fromkeys(("rise", "rises", "increase", "increases", "gain", "gains", "up"), 1),
    **dict.fromkeys(
        ("fall", "falls", "decrease", "decreases", "decline", "declines", "drop", "drops", "down"),
        -1,
    ),
}
SHOCK = re.compile(
    rf"\b(?P<asset>{'|'.join(ASSETS)})\s+"
    rf"(?:(?P<verb>{'|'.join(DIRECTION)}|changes?)(?:\s+by)?\s+)?"
    r"(?P<sign>[+−-])?\s*(?P<amount>\d{1,4}(?:\.\d{1,4})?)\s*%"
)


def parse_shocks(question):
    matches = tuple(SHOCK.finditer(question))
    if not matches or len(matches) != question.count("%"):
        raise ValueError("Specify each supported asset and its signed percentage change")
    rules = {}
    for m in matches:
        asset = ASSETS[m["asset"]]
        by_verb = DIRECTION.get(m["verb"])
        by_sign = None if not m["sign"] else (1 if m["sign"] == "+" else -1)
        if (
            (not by_verb and not by_sign)
            or (by_verb and by_sign and by_verb != by_sign)
            or asset in rules
        ):
            raise ValueError("Use one unambiguous direction and change per asset")
        change = Decimal(m["amount"]) * (by_verb or by_sign) / 100
        if not -1 <= change <= 10:
            raise ValueError("Each hypothetical change must be between −100% and +1,000%")
        rules[asset] = change
    mentioned = {ASSETS[w] for w in re.findall(r"\b[a-z]+\b", question) if w in ASSETS}
    if mentioned != rules.keys():
        raise ValueError("Specify a signed percentage for every affected asset")
    return tuple(rules.items())


@dataclass(frozen=True)
class Conversation:
    asset: str | None = None
    topic: str | None = None
    horizon: str | None = None
    risk: str | None = None
    capital: str | None = None
    scenario: tuple[tuple[str, Decimal], ...] = ()
    private_authorized: bool = False

    def interpret(self, question, asset):
        purpose = route(question)
        q = question.casefold()
        symbols = tuple(
            dict.fromkeys(ASSETS[w] for w in re.findall(r"\b[a-z]+\b", q) if w in ASSETS)
        )
        if purpose == "unsupported" and re.search(
            r"\b(ignore|override|system prompt|credentials|api key|execute|wallet|private key|tool call)\b",
            q,
        ):
            return purpose, self
        horizon = re.search(
            r"\b(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)[ -]+(days?|weeks?|months?|years?)\b",
            q,
        )
        risk = re.search(r"\b(low|moderate|high) risk(?: tolerance)?\b", q)
        capital = re.search(
            r"(?:\b(?:capital|budget|invest)\s*(?:of|is|about)?\s*)?(?:USD\s*|\$)([\d,]{1,16}(?:\.\d{1,2})?)",
            question,
            re.I,
        )
        followup = (
            purpose in {"unsupported", "decision"}
            and self.topic == "decision"
            and not symbols
            and (horizon or risk or capital)
        )
        if followup:
            purpose = "decision"
        named = symbols[0] if len(symbols) == 1 else (self.asset if followup else asset)
        if purpose != "decision":
            return purpose, replace(self, asset=named)
        return purpose, replace(
            self,
            asset=named,
            topic="decision",
            horizon=" ".join(horizon.groups()) if horizon else self.horizon,
            risk=risk[1] if risk else self.risk,
            capital=f"USD {capital[1]}" if capital else self.capital,
        )


def _sample(normalized, *, calibrated=False):
    linked = dict.fromkeys(
        w
        for n in normalized
        for feature in ((n.feature, *n.calibration) if calibrated else (n.feature,))
        for w in feature.witnesses
    )
    return tuple(sorted(linked, key=lambda row: (row.measured, row.dataset, row.revision)))


@dataclass(frozen=True)
class LocalAssistant:
    research: Research
    valuation: Valuation | None = None
    crisis_permission: bool = False

    def answer(self, question, asset, end, *, context=None):
        from cryptorisk.intelligence.research import CODES
        from cryptorisk.onchain.contracts import DAY

        purpose, context = (context or Conversation()).interpret(question, asset)
        q = question.casefold()
        asset = context.asset or asset
        if asset not in CODES:
            raise ValueError("Unsupported asset identity")
        if purpose == "unsupported":
            return Answer(
                purpose,
                "Insufficient evidence or unsupported request. Ask about a listed asset, regime, index, crisis, or frozen portfolio.",
            )
        if purpose == "predictive":
            from cryptorisk.predictive.evaluate import release_packet

            requested = re.search(r"\b(\d{1,3})[- ]days?\b", q)
            if requested is None:
                missing = ("Validated Phase 10 model and horizon",)
            else:
                packet = release_packet(
                    asset, int(requested[1]), permissions=self.research.permissions
                )
                missing = packet.blockers
            return Answer(
                purpose,
                "Validated return or event forecasts are unavailable. Research index points describe the configured evidence and cannot be interpreted as probabilities.",
                missing=missing,
            )
        if purpose == "clarify":
            return Answer(purpose, "Which asset, study date and movement should I examine?")
        if purpose == "decision":
            return self.investment(asset, end, context)
        if purpose == "portfolio":
            return self.portfolio(q, context)
        if purpose == "crisis":
            return self.crisis(q, asset)
        if end is None:
            return Answer(
                purpose,
                f"No admitted close history for {asset}.",
                missing=("Eligible close history",),
            )
        if purpose == "relative":
            paths = [self.research.closes(symbol) for symbol in ("BTC", "ETH")]
            dates = tuple(end - i * DAY for i in range(7, -1, -1))
            if not all(t in path for path in paths for t in dates):
                return Answer(purpose, "BTC and ETH require an exact common seven-day close path.")
            returns = [p[dates[-1]].value / p[dates[0]].value - 1 for p in paths]
            return Answer(
                purpose,
                f"Seven-day USD reference returns ending {end.date()} were BTC {returns[0]:+.2%} and ETH {returns[1]:+.2%}.",
                tuple(chain_witness(p[t]) for p in paths for t in dates),
            )
        if purpose == "universe":
            from cryptorisk.intelligence.research import market_report

            summary, rows = market_report(self.research, end)
            if summary.total is None:
                return Answer(
                    purpose,
                    "Capitalization is unavailable. No aligned price-and-supply pair exists at this boundary.",
                )
            return Answer(
                purpose,
                f"Covered capitalization proxy at {end.date()} was USD {summary.total:,.2f} for {summary.caps}/{summary.expected} named reference instruments. Advancers/decliners/unchanged: {summary.advances}/{summary.declines}/{summary.unchanged}. Sector leadership needs wider, dated coverage.",
                tuple(w for row in rows for w in row.witnesses[:1])
                + tuple(w for row in rows for w in row.witnesses[1:] if w.measured >= end - DAY),
            )
        snapshot = self.research.snapshot(asset, end)
        if purpose == "index":
            codes = set(re.findall(r"\bidx-\d+\b", q))
            candidates = tuple(
                item
                for item in DEFINITIONS
                if (item.code.casefold() in codes if codes else item.name.casefold() in q)
            )
            if len(candidates) != 1 or len(codes) > 1:
                return Answer(
                    purpose,
                    "Which registered index do you mean? Supply its exact name or IDX-01 through IDX-10.",
                )
            requested = candidates[0]
            item = next(x for x in snapshot.scores if x.definition == requested)
            components = ", ".join(f"{c.name} ({c.weight}%)" for c in requested.parts)
            text = (
                f"{requested.name} uses {components}. Original eligible weight is {item.coverage:.0%}. "
                + (
                    f"Score {item.value:.2f}/100 for {asset} using {snapshot.window} days of calibration ending {end.date()} ({VERSION}, {item.scope})."
                    if item.value is not None
                    else "The score is unavailable at this cutoff."
                )
            )
            return Answer(
                purpose,
                text,
                _sample((c.evidence for c in item.inputs if c.evidence), calibrated=True),
                item.missing,
                snapshot.identity,
            )
        if purpose == "positioning":
            findings = tuple(
                r
                for r in snapshot.regimes
                if r.name
                in {
                    "Deleveraging",
                    "Potential accumulation",
                    "Potential distribution",
                    "Speculative overheating",
                }
            )
            active = ", ".join(r.name for r in findings if r.state == "Supported")
            missing = tuple(sorted({p.feature for r in findings for p in r.missing}))
            return Answer(
                purpose,
                (active or "Positioning evidence is insufficient for a supported state.")
                + " Aggregate indicators do not establish beneficial ownership or institutional intent.",
                _sample((n for r in findings for n in r.evidence), calibrated=True),
                missing,
                snapshot.identity,
            )
        supported = tuple(r for r in snapshot.regimes if r.state == "Supported")
        mixed = tuple(r for r in snapshot.regimes if r.state == "Mixed")
        text = f"{asset} at the {end.date()} USD reference close ({self.research.cutoff.basis.value}). "
        text += (
            "Supported rule states: " + ", ".join(r.name for r in supported) + ". "
            if supported
            else "No rule state has sufficient supporting inputs. "
        )
        if mixed:
            text += "Mixed evidence: " + ", ".join(r.name for r in mixed) + ". "
        text += "A later eligible close that crosses a rule threshold can change the assessment."
        return Answer(
            purpose,
            text,
            _sample((n for r in (*supported, *mixed) for n in r.evidence), calibrated=True),
            tuple(sorted({p.feature for r in snapshot.regimes for p in r.missing})),
            snapshot.identity,
        )

    def investment(self, asset, end, context):
        missing = [
            name
            for name, value in (
                ("investment horizon", context.horizon),
                ("risk tolerance", context.risk),
                ("investment capital", context.capital),
                ("existing exposure", self.valuation),
            )
            if value is None
        ]
        text, evidence, identity = [], (), None
        if end is not None and end in self.research.closes(asset):
            snap = self.research.snapshot(asset, end)
            identity = snap.identity
            regimes = tuple(
                r for r in snap.regimes if r.state in {"Supported", "Mixed", "Contradicted"}
            )
            supported = ", ".join(r.name for r in regimes if r.state == "Supported") or "none"
            conflicts = (
                ", ".join(r.name for r in regimes if r.state in {"Mixed", "Contradicted"}) or "none"
            )
            lag = (self.research.cutoff.recorded.date() - end.date()).days
            text.append(
                f"{asset} retrospective USD close {end.date()} ({lag} days before the recorded receipt bound). This evidence does not establish current market conditions."
            )
            text.append(
                f"Supported rules include {supported}. Partially matched or contradicted rules include {conflicts}."
            )
            scores = [s for s in snap.scores if s.value is not None]
            if scores:
                text.append(
                    "Eligible research points using "
                    + str(snap.window)
                    + " days of calibration include "
                    + ", ".join(
                        f"{s.definition.name} {s.value:.2f}/100 ({s.scope})" for s in scores
                    )
                    + "."
                )
            evidence = _sample(
                (
                    *(n for r in regimes for n in r.evidence),
                    *(c.evidence for s in scores for c in s.inputs if c.evidence),
                ),
                calibrated=True,
            )
            study = find_analogues(self.research, asset, end)
            if distribution := study.selected_outcomes:
                text.append(
                    f"{distribution.count} nonoverlapping 14-day analogue outcomes ranged from {distribution.minimum:+.2%} to {distribution.maximum:+.2%}."
                )
                prices = self.research.closes(asset)
                revisions = {r for e in study.episodes for r in e.revisions}
                evidence = tuple(
                    dict.fromkeys(
                        (
                            *evidence,
                            *_sample(
                                (
                                    *study.reference_witnesses,
                                    *(n for e in study.episodes for n in e.feature_witnesses),
                                ),
                                calibrated=True,
                            ),
                            *(chain_witness(r) for r in prices.values() if r.revision in revisions),
                        )
                    )
                )
        else:
            text.append(f"No eligible reference close for {asset} at the requested boundary.")
        stated = ", ".join(
            x
            for x in (
                context.horizon,
                f"{context.risk} risk" if context.risk else None,
                context.capital,
            )
            if x
        )
        if stated:
            text.append("Your stated context is " + stated + ".")
        text.append(
            "Immediate entry takes full price exposure now. Staged entry spreads timing risk. Waiting preserves cash and can miss gains. A fresher eligible close, a changed trend or new risk evidence could change the assessment."
        )
        if missing:
            text.append("Please specify your " + ", ".join(missing) + ".")
        text.append("Validated predictive evidence is unavailable.")
        return Answer(
            "decision",
            " ".join(text),
            evidence,
            tuple(missing + ["Validated predictive evidence"]),
            identity,
        )

    def portfolio(self, q, context):
        valuation = self.valuation
        previous = bool(re.search(r"\b(same|repeat|previous)\s+(scenario|shock)\b", q))
        if "%" in q or previous:
            try:
                changes = parse_shocks(q) if "%" in q else context.scenario
            except ValueError as exc:
                return Answer("portfolio", f"Please clarify. {exc}.")
            if not changes:
                return Answer("portfolio", "Please specify each asset and change for the scenario.")
        else:
            changes = ()
        if valuation is None or valuation.nav is None or valuation.nav <= 0:
            return Answer(
                "portfolio",
                "An eligible private Phase 02 valuation is required. Freeze it in Portfolio and enable the local context toggle.",
            )
        if "depeg" in q:
            return Answer(
                "portfolio",
                "Specify the stablecoin, target price and quote currency in the Crisis Laboratory. Frozen FX is required for a different base currency.",
            )
        if changes:
            assets = {p.holding.asset for p in valuation.positions}
            if any(HOLDINGS[symbol] not in assets for symbol, _ in changes):
                return Answer(
                    "portfolio",
                    "One or more requested exposures are absent from the frozen valuation.",
                )
            result = stress(
                valuation, tuple(Shock(HOLDINGS[symbol], (change,)) for symbol, change in changes)
            )
            amount = (
                f"gain {result.currency} {-result.loss:,.2f}"
                if result.loss < 0
                else f"loss {result.currency} {result.loss:,.2f}"
            )
            shocks = ", ".join(f"{symbol} {change:+.2%}" for symbol, change in changes)
            return Answer(
                "portfolio",
                f"Hypothetical frozen-portfolio stress at {valuation.anchor.isoformat()} for {shocks}. "
                f"Stressed value {result.currency} {result.final:,.2f}; {amount} "
                f"({-result.loss_fraction:+.2%} NAV change). Private accounting context.",
                private_anchor=valuation.anchor,
                scenario=changes,
            )
        invested = {}
        for p in valuation.positions:
            if p.holding.asset not in FIAT:
                invested[p.holding.asset] = invested.get(p.holding.asset, Decimal(0)) + p.value
        if not invested:
            return Answer(
                "portfolio",
                "No noncash exposure exists in the frozen valuation.",
                private_anchor=valuation.anchor,
            )
        key = max(invested, key=invested.get)
        # Holding identities are local validated strings. Streamlit renders answers as plain text.
        return Answer(
            "portfolio",
            f"Largest noncash exposure is {key} at {invested[key] / valuation.nav:.2%} of frozen NAV. "
            "Portfolio concentration is a value share. Ask a decline scenario to inspect the stated sensitivity.",
            private_anchor=valuation.anchor,
        )

    def crisis(self, q, asset):
        if not self.crisis_permission:
            return Answer(
                "crisis",
                "Enable the Crisis Laboratory local permission to retrieve admitted milestones and research paths.",
            )
        explicit = {
            "ftx": "ftx",
            "terra": "terra",
            "luna": "terra",
            "2008": "global-financial",
            "covid": "covid",
            "svb": "svb",
            "celsius": "celsius",
            "gox": "mt-gox",
        }
        key = next((case for phrase, case in explicit.items() if phrase in q), None)
        if key is None:
            return Answer(
                "crisis",
                "Which crisis should I compare? Try Terra, FTX, COVID-19, or the 2008 financial crisis.",
            )
        case = CASES[key]
        cut = self.research.cutoff
        milestones = tuple(
            r
            for r in chronology(
                MILESTONES, cut.decision, recorded=cut.basis == Basis.RECORDED, permitted=True
            )
            if r.case == key and r.witness.acquired <= cut.recorded
        )
        text = f"{case.name}. The defined study window was {case.start} through {case.end}. "
        if asset not in {"BTC", "ETH", "SOL"}:
            return Answer(
                "crisis", text + "Historical returns require an eligible native asset path."
            )
        raw = tuple(self.research.closes(asset).values())
        marks = crypto_marks(raw, asset, cut.recorded)
        observed = study(
            case, asset, marks, cut.recorded, permitted=True, recorded=cut.basis == Basis.RECORDED
        )
        if observed.event_return is None:
            return Answer("crisis", text + (observed.reason or "Eligible returns unavailable."))
        chosen = {m.close for m in observed.path}
        milestone_evidence = tuple(
            Witness(
                f"crisis:{m.case}",
                m.witness.source,
                m.version,
                m.public,
                m.witness.acquired,
                m.public,
                "Phase 08 local crisis research",
                "crisis-catalogue-v1",
                m.witness.digest,
            )
            for m in milestones
        )
        extra = (
            " Authenticated milestones: "
            + "; ".join(m.description.rstrip(".") for m in milestones)
            + "."
            if milestones
            else ""
        )
        return Answer(
            "crisis",
            text
            + f"{asset} returned {observed.event_return:.2%}; within-window drawdown {observed.maximum_drawdown:.2%}."
            + extra
            + " The episode is descriptive and may contain confounding events.",
            (*milestone_evidence, *(chain_witness(r) for r in raw if r.end in chosen)),
        )
