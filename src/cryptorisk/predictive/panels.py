"""Source-reconstructed, exact-date feature joins for retrospective research."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from statistics import pstdev

from cryptorisk.intelligence.indices import DEFINITIONS, METHODS
from cryptorisk.intelligence.integrations import MACRO_PERMISSION, derivative_history, macro_history
from cryptorisk.intelligence.research import CODES, chain_witness
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness, valid
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, Metric
from cryptorisk.predictive.authentication import rebuild
from cryptorisk.predictive.history import (
    Sample,
    decision_cutoff,
    fingerprint,
    reference_prices,
    venue_index,
)
from cryptorisk.predictive.phase09 import phase09_rows
from cryptorisk.technical.indicators import Parameters, ema, segment_indicators, wilder

D = Decimal
VERSION = "phase10-multifamily-v1"
FAMILIES = ("technical", "sentiment", "blockchain", "macro", "derivatives", "venue_ohlcv")
INDEX_FAMILIES = tuple(item.code for item in DEFINITIONS)
REGIME_FEATURES = (
    "Bullish expansion",
    "Bearish contraction",
    "Sideways consolidation",
    "High-volatility uncertainty",
    "Low-volatility compression",
    "Recovery",
)
DECISION_FAMILIES = (*FAMILIES, "macro_release", "regime", *INDEX_FAMILIES)
DECISION_VERSION = "decision-intelligence-v1"
NETWORK = ((Metric.TRANSACTIONS, "transactions"), (Metric.ACTIVE, "active_addresses"))
MACRO = ("real_yield",)
DERIVATIVE = ("funding",)


@dataclass(frozen=True)
class Feature:
    family: str
    name: str
    value: Decimal
    unit: str
    end: datetime
    witnesses: tuple[Witness, ...]
    calibration_days: int | None = None
    quality: str = "admitted"

    @property
    def available(self):
        return max(max(w.measured, w.public or w.measured, w.acquired) for w in self.witnesses)

    def eligible(self, cutoff, permissions):
        return (
            self.end <= cutoff.decision
            and valid(self.value)
            and bool(self.witnesses)
            and all(w.visible(cutoff, permissions) for w in self.witnesses)
        )


@dataclass(frozen=True)
class Panel:
    sample: Sample
    features: tuple[tuple[Feature, ...], ...]
    methodology: str = VERSION
    families: tuple[str, ...] = FAMILIES
    training_blocked: tuple[str, ...] = ()

    @property
    def identity(self):
        rows = tuple(
            tuple(
                (
                    f.family,
                    f.name,
                    f.value,
                    f.unit,
                    f.end,
                    tuple(w.revision for w in f.witnesses),
                    f.calibration_days,
                    f.quality,
                )
                for f in row
            )
            for row in self.features
        )
        return fingerprint(self.methodology, self.sample.identity, rows)

    def missing_at(self, row):
        return tuple(family for family in self.families if not any(f.family == family for f in row))

    def coverage(self):
        return tuple(
            (family, sum(any(f.family == family for f in row) for row in self.features))
            for family in self.families
        )


def technical(path, decision):
    """Close-only, bounded warm-up. Never infer intraday ranges or volume."""
    if len(path) != 31:
        return ()
    levels = [float(price.value) for price in path]
    differences = [b - a for a, b in zip(levels, levels[1:], strict=False)]
    gain = wilder([max(x, 0) for x in differences], 14)[-1]
    loss = wilder([max(-x, 0) for x in differences], 14)[-1]
    average = sum(levels[-20:]) / 20
    spread = pstdev(levels[-20:])
    witnesses = tuple(p.witness for p in path)
    metrics = (
        (
            "rsi_14",
            50 if not gain and not loss else 100 if not loss else 100 * gain / (gain + loss),
            "points",
        ),
        (
            "macd_line_normalized",
            (ema(levels, 12)[-1] - ema(levels, 26)[-1]) / levels[-1],
            "fraction",
        ),
        ("bollinger_width_20", 4 * spread / average, "fraction"),
        ("return_14", levels[-1] / levels[-15] - 1, "fraction"),
        ("momentum_acceleration_7", levels[-1] / levels[-8] - levels[-8] / levels[-15], "fraction"),
    )
    return tuple(
        Feature("technical", name, D(str(value)), unit, decision, witnesses)
        for name, value, unit in metrics
    )


def venue_indicators(path, stamp):
    bars = tuple(p.bar for p in path)
    if not all(bars):
        return ()
    indicators = segment_indicators(bars, Parameters(averages=(20,)), "USDT", "SOL")
    return tuple(
        Feature("venue_ohlcv", name, D(str(value)), unit, stamp, tuple(p.witness for p in path))
        for name, key, unit in (
            ("normalized_atr", "ATR percentage", "percent"),
            ("adx", "ADX", "points"),
            ("relative_base_volume", "Relative volume", "ratio"),
        )
        if (value := indicators[key].values[-1]) is not None
    )


def extensions(research, asset, start, end):
    output = defaultdict(list)
    sentiment = {row.end: row for row in research.sentiment_series(asset, start - 7 * DAY, end)}
    for stamp, row in sentiment.items():
        past = sentiment.get(stamp - 7 * DAY)
        if past is not None:
            output[stamp].append(
                Feature("sentiment", "btc_fear_greed", row.value, "points", stamp, row.witnesses)
            )
            output[stamp].append(
                Feature(
                    "sentiment",
                    "btc_sentiment_change_7",
                    row.value - past.value,
                    "points",
                    stamp,
                    (*past.witnesses, *row.witnesses),
                )
            )
    chain = research.points.get(CODES[asset], {})
    for (metric, stamp), row in chain.items():
        if not start <= stamp <= end:
            continue
        for key, name in NETWORK:
            if key != metric:
                continue
            prior = chain.get((metric, stamp - 7 * DAY))
            if prior and prior.value > ZERO:
                output[stamp].append(
                    Feature(
                        "blockchain",
                        f"{name}_change_7",
                        row.value / prior.value - ONE,
                        "fraction",
                        stamp,
                        (chain_witness(prior), chain_witness(row)),
                    )
                )
    sources = (
        (
            "macro",
            MACRO,
            macro_history(research.macro, asset, start, end, research.cutoff, research.permissions),
        ),
        (
            "derivatives",
            DERIVATIVE,
            derivative_history(
                research.derivatives, asset, start, end, research.cutoff, research.permissions
            ),
        ),
    )
    for family, names, features in sources:
        for row in features:
            if row.name in names:
                output[row.end].append(
                    Feature(family, row.name, row.value, row.unit, row.end, row.witnesses)
                )
    return output


def build_panel(research, protocol, *, venue=(), claim=None):
    if research.cutoff.basis != Basis.LATEST:
        raise ValueError(
            "Additional feature families require reviewed vintage adapters for point-in-time replay"
        )
    sample = rebuild(research, protocol, venue=venue)
    prices = (
        venue_index(venue, research.cutoff, research.permissions)
        if venue
        else {p.end: p for p in reference_prices(research, protocol.asset)}
    )
    extra = extensions(research, protocol.asset, protocol.start, protocol.end)
    rows = []
    for example in sample.examples:
        stamp = example.feature.decision
        path = tuple(prices[stamp - n * DAY] for n in range(30, -1, -1))
        features = (*technical(path, stamp), *venue_indicators(path, stamp), *extra[stamp])
        boundary = Cutoff(stamp, research.cutoff.recorded, Basis.LATEST)

        def eligible(feature, boundary=boundary):
            scope = research.permissions
            if feature.family == "macro" and MACRO_PERMISSION in scope:
                # The Phase 07 adapter has already restricted the series and provider.
                scope = scope | {w.permission for w in feature.witnesses}
            return feature.eligible(boundary, scope)

        kept = tuple(sorted((f for f in features if eligible(f)), key=lambda f: (f.family, f.name)))
        if len({(f.family, f.name) for f in kept}) != len(kept):
            raise ValueError("Conflicting feature revisions at one decision boundary")
        rows.append(kept)
    result = Panel(sample, tuple(rows))
    if claim is not None and result != claim:
        raise ValueError("Claimed feature panel does not reconstruct from admitted sources")
    return result


def linked(evidence):
    # Preserve the current observation and complete calibration ancestry.
    return tuple(
        {
            w.revision: w
            for item in evidence
            for row in (item.feature, *item.calibration)
            for w in row.witnesses
        }.values()
    )


def intelligence_features(stamp, scores, regimes, window):
    for score in scores:
        if score.value is not None:
            evidence = tuple(i.evidence for i in score.inputs if i.evidence is not None)
            yield Feature(
                score.definition.code,
                score.definition.code,
                score.value,
                "points",
                stamp,
                linked(evidence),
                window,
                score.scope,
            )
    for regime in regimes:
        if regime.name in REGIME_FEATURES and not regime.missing:
            state = {"Contradicted": -1, "Mixed": 0, "Supported": 1}[regime.state]
            yield Feature(
                "regime",
                regime.name,
                D(state),
                "state",
                stamp,
                linked(regime.evidence),
                window,
                regime.state,
            )


def macro_release_features(rows, stamp, basis):
    for name in ("inflation_acceleration", "unemployment", "liquidity_change"):
        spec = METHODS[name]
        eligible = []
        for row in rows:
            if row.name != name or row.end > stamp:
                continue
            if (
                not max(
                    (w.public or w.measured)
                    if basis != Basis.RECORDED
                    else max(w.acquired, w.public or w.measured)
                    for w in row.witnesses
                )
                <= stamp
            ):
                continue
            if stamp - row.end < spec.days * DAY:
                eligible.append(row)
        if eligible:
            row = max(eligible, key=lambda row: row.end)
            yield Feature(
                "macro_release",
                name,
                row.value,
                row.unit,
                row.end,
                row.witnesses,
                quality="latest revised component" if basis == Basis.LATEST else "as-of release",
            )


def build_decision_panel(research, protocol, *, venue=(), claim=None, window=180):
    """Replay admissible information before attaching separately admitted outcomes."""
    retrospective = research.cutoff.basis == Basis.LATEST
    base = build_panel(research, protocol, venue=venue) if retrospective else None
    sample = base.sample if base else rebuild(research, protocol, venue=venue)
    anchors = tuple(row.feature.decision for row in sample.examples)
    if not anchors:
        result = Panel(sample, (), DECISION_VERSION, DECISION_FAMILIES)
        if claim is not None and claim != result:
            raise ValueError("Claimed decision panel failed reconstruction")
        return result
    data = ()
    if retrospective:
        data = macro_history(
            research.macro,
            protocol.asset,
            anchors[0] - 45 * DAY,
            anchors[-1],
            research.cutoff,
            research.permissions,
        )
    history = iter(phase09_rows(research, protocol.asset, anchors, window=window, venue=venue))
    output = []
    for i, example in enumerate(sample.examples):
        stamp = example.feature.decision
        boundary = decision_cutoff(research.cutoff, stamp)
        if retrospective:
            extras = base.features[i]
            macro = data
        else:
            historical = replace(research, cutoff=boundary)
            prices = (
                venue_index(venue, boundary, research.permissions)
                if venue
                else {p.end: p for p in reference_prices(historical, protocol.asset)}
            )
            path = tuple(prices.get(stamp - n * DAY) for n in range(30, -1, -1))
            if not all(path) or tuple(p.witness for p in path) != example.feature.inputs:
                raise ValueError("Decision path does not match authenticated historical prices")
            extras = (
                *technical(path, stamp),
                *venue_indicators(path, stamp),
                *extensions(historical, protocol.asset, stamp, stamp)[stamp],
            )
            macro = macro_history(
                historical.macro,
                protocol.asset,
                stamp - 45 * DAY,
                stamp,
                boundary,
                historical.permissions,
            )
        _, scores, regimes = next(history)
        intelligence = tuple(intelligence_features(stamp, scores, regimes, window))
        candidates = (*extras, *macro_release_features(macro, stamp, boundary.basis), *intelligence)
        scope = research.permissions
        if MACRO_PERMISSION in scope:
            scope = scope | {w.permission for row in macro for w in row.witnesses}
            # Earlier calibration vintages carry the same registered Phase 07 rights.
            from cryptorisk.macro.registry import SERIES

            scope = scope | {spec.rights for spec in SERIES.values() if spec.provider == "FRED"}
        kept = tuple(
            sorted(
                (f for f in candidates if f.eligible(boundary, scope)),
                key=lambda f: (f.family, f.name),
            )
        )
        if len({(f.family, f.name) for f in kept}) != len(kept):
            raise ValueError("Conflicting decision feature revisions")
        output.append(kept)
    result = Panel(sample, tuple(output), DECISION_VERSION, DECISION_FAMILIES)
    if claim is not None and result != claim:
        raise ValueError("Claimed decision panel failed reconstruction")
    return result
