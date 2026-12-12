"""Read-only conversational research routing. No generative or execution authority."""

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from cryptorisk.crisis.catalogue import CASES, MILESTONES, chronology
from cryptorisk.crisis.history import study
from cryptorisk.crisis.stress import Shock, stress
from cryptorisk.intelligence.indices import DEFINITIONS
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
    if re.search(
        r"\b(predict\w*|forecast\w*|probabilit\w*|outlook|will (btc|eth|sol|bitcoin|ethereum)\b)", q
    ):
        return "predictive"
    if re.search(r"\b(portfolio|concentration|stablecoin depeg)\b|what happens if", q):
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
    if re.search(r"\b(bull\w*|bear\w*|market|regime|decline|assessment|invalidation)\b", q):
        return "market"
    return "unsupported"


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

    def answer(self, question, asset, end):
        from cryptorisk.intelligence.research import CODES
        from cryptorisk.onchain.contracts import DAY

        purpose = route(question)
        q = question.casefold()
        detected = tuple(
            dict.fromkeys(ASSETS[word] for word in re.findall(r"\b[a-z]+\b", q) if word in ASSETS)
        )
        if len(detected) == 1:
            asset = detected[0]
        if asset not in CODES:
            raise ValueError("Unsupported asset identity")
        if purpose == "unsupported":
            return Answer(
                purpose,
                "Insufficient evidence or unsupported request. Ask about a listed asset, regime, index, crisis, or frozen portfolio.",
            )
        if purpose == "predictive":
            return Answer(
                purpose,
                "Validated return or event forecasts are unavailable. Research index points describe the configured evidence and cannot be interpreted as probabilities.",
                missing=("Validated Phase 10 model and horizon",),
            )
        if purpose == "decision":
            return Answer(
                purpose,
                "What is your investment horizon, tolerance for loss, and current exposure? Compare immediate entry, staged entry, and waiting against those constraints. Staging spreads entry dates. Waiting preserves cash and can miss gains. The local preview leaves allocation and trade decisions to you.",
                missing=("Horizon, risk capacity and exposure",),
            )
        if purpose == "portfolio":
            return self.portfolio(q, detected)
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
            requested = next(
                (x for x in DEFINITIONS if x.code.casefold() in q or x.name.casefold() in q),
                DEFINITIONS[0],
            )
            item = next(x for x in snapshot.scores if x.definition == requested)
            components = ", ".join(f"{c.name} ({c.weight}%)" for c in requested.parts)
            text = (
                f"{requested.name} uses {components}. Original eligible weight is {item.coverage:.0%}. "
                + (
                    f"Score {item.value:.2f}/100 for the {asset} research window ending {end.date()}."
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
                _sample(n for r in findings for n in r.evidence),
                missing,
                snapshot.identity,
            )
        supported = tuple(r for r in snapshot.regimes if r.state == "Supported")
        mixed = tuple(r for r in snapshot.regimes if r.state == "Mixed")
        text = f"{asset} as of the {end.date()} USD reference close. "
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
            _sample(n for r in (*supported, *mixed) for n in r.evidence),
            tuple(sorted({p.feature for r in snapshot.regimes for p in r.missing})),
            snapshot.identity,
        )

    def portfolio(self, q, detected):
        valuation = self.valuation
        if valuation is None or valuation.nav is None or valuation.nav <= 0:
            return Answer(
                "portfolio",
                "An eligible private Phase 02 valuation is required. Freeze it in Portfolio and enable the local context toggle.",
            )
        shocks = tuple(dict.fromkeys(re.findall(r"\b(\d{1,3})\s*%", q)))
        if "depeg" in q:
            return Answer(
                "portfolio",
                "Specify the stablecoin, target price and quote currency in the Crisis Laboratory. Frozen FX is required for a different base currency.",
            )
        if shocks:
            if len(shocks) != 1 or not detected or int(shocks[0]) > 100:
                return Answer(
                    "portfolio", "Specify the affected assets and one decline from 0% to 100%."
                )
            assets = {p.holding.asset for p in valuation.positions}
            keys = {HOLDINGS[x] for x in detected}
            if not keys <= assets:
                return Answer(
                    "portfolio",
                    "One or more requested exposures are absent from the frozen valuation.",
                )
            rules = tuple(Shock(key, (-Decimal(shocks[0]) / 100,)) for key in sorted(keys))
            result = stress(valuation, rules)
            return Answer(
                "portfolio",
                f"Hypothetical frozen-portfolio stress at {valuation.anchor.isoformat()}. "
                f"Stressed value {result.currency} {result.final:,.2f}; loss {result.currency} {result.loss:,.2f} "
                f"({result.loss_fraction:.2%}). Private accounting context.",
                private_anchor=valuation.anchor,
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
