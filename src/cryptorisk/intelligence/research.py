"""Reconstruct Phase 09 outputs from approved source collections at explicit cutoffs."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from functools import cached_property, lru_cache
from hashlib import sha256
from statistics import stdev

from cryptorisk.behaviour.sentiment import ATTRIBUTION as SENTIMENT_URL
from cryptorisk.behaviour.sentiment import DATASET as SENTIMENT_DATASET
from cryptorisk.behaviour.sentiment import PROVIDER as SENTIMENT_PROVIDER
from cryptorisk.behaviour.sentiment import History
from cryptorisk.intelligence.indices import (
    DEFINITIONS,
    METHODS,
    VERSION,
    Feature,
    Score,
    compose,
    normalize,
    normalized_weights,
)
from cryptorisk.intelligence.integrations import derivative_history, macro_history
from cryptorisk.intelligence.universe import (
    Basis,
    Cutoff,
    Listing,
    MarketRow,
    Universe,
    Version,
    Witness,
    market,
    sectors,
)
from cryptorisk.onchain.contracts import DAY, ONE, PERMISSION, STABLES, ZERO, Metric, midnight, utc
from cryptorisk.onchain.economics import peg_deviation
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.onchain.sources import ADDITIONAL_NETWORKS, REFERENCE_NETWORKS, SPECS
from cryptorisk.quant.analytics import drawdown
from cryptorisk.technical.indicators import wilder

D = Decimal
CODES = {
    spec.asset.symbol if code in {"btc", "eth", "sol"} else code.upper(): code
    for code, spec in SPECS.items()
}
SENTIMENT_SCOPE = "Alternative.me attributed local research"
VERSION_MARKS = "market-reconstruction-v1"


def chain_witness(row):
    receipt = row.receipt
    return Witness(
        receipt.dataset,
        receipt.source,
        row.revision,
        row.end,
        receipt.acquired,
        row.published,
        receipt.permission,
        row.method,
        receipt.fingerprint,
    )


class _AssetPanels(Mapping):
    """Keep a small, per-research-view cache of asset panels."""

    def __init__(self, research):
        self.codes = tuple(dict.fromkeys(a.spec.code for a in research.archives.archives))
        self.read = lru_cache(maxsize=2)(self._read)
        self.research = research

    def __getitem__(self, code):
        if code not in self.codes:
            raise KeyError(code)
        return self.read(code)

    def __iter__(self):
        return iter(self.codes)

    def __len__(self):
        return len(self.codes)

    def _read(self, code, window=None):
        cutoff = self.research.cutoff
        archive_clock = (
            min(cutoff.recorded, cutoff.decision)
            if cutoff.basis != Basis.LATEST
            else cutoff.recorded
        )
        spec = SPECS[code]
        return {
            (row.metric, row.end): row
            for row in self.research.archives.view(
                code,
                archive_clock,
                permitted=PERMISSION in self.research.permissions,
                window=window,
            )
            if row.asset == spec.asset
            and row.receipt.dataset == spec.dataset
            and row.receipt.source == spec.url
            and row.receipt.origin in {"direct", "imported"}
            and cutoff.admits(row.end, row.receipt.acquired, row.published)
        }


@dataclass(frozen=True)
class Research:
    archives: ResearchCollection
    permissions: frozenset[str]
    cutoff: Cutoff
    sentiment: History | None = None
    macro: object | None = None
    derivatives: object | None = None
    spot: tuple = ()
    depth: tuple = ()

    def __post_init__(self):
        if not isinstance(self.archives, ResearchCollection) or not isinstance(self.cutoff, Cutoff):
            raise ValueError("A Phase 06 source collection and explicit cutoff are required")
        if self.sentiment is not None and not isinstance(self.sentiment, History):
            raise ValueError("Sentiment must come from the approved Phase 04 parser")

    @cached_property
    def points(self):
        return _AssetPanels(self)

    def closes(self, asset):
        return {
            end: row
            for (metric, end), row in self.points.get(CODES.get(asset), {}).items()
            if metric == Metric.PRICE
        }

    def end(self, asset):
        return max(self.closes(asset), default=None)

    @cached_property
    def observed_universe(self):
        """Conservative first reliable reference close. Exchange listing/delisting history is unverified."""
        records = []
        for asset, code in CODES.items():
            first = min(self.closes(asset).values(), key=lambda r: r.end, default=None)
            if first is None:
                continue
            spec = SPECS[code]
            archive_only = code in ADDITIONAL_NETWORKS or code in REFERENCE_NETWORKS
            row = Listing(
                asset,
                spec.dataset,
                spec.asset.address or spec.asset.symbol,
                "Coin Metrics reference",
                "USD",
                spec.asset.chain.value,
                spec.asset.address or "native",
                midnight(spec.first),
                None,
                first.end,
                sector=(
                    None
                    if archive_only
                    else "Layer 1"
                    if spec.asset.kind == "native"
                    else "Stablecoins"
                ),
                existence_basis=(
                    "reference archive bound; exchange membership unverified"
                    if archive_only
                    else "network launch bound"
                    if spec.asset.kind == "native"
                    else "first verified contract metric bound"
                ),
            )
            records.append(Version(spec.dataset, first.end, chain_witness(first), row))
        return Universe(tuple(records))

    def snapshot_market(self, end):
        end = utc(end)
        if end > self.cutoff.decision:
            raise ValueError("Market boundary follows the decision cutoff")
        rows = []
        scope = Cutoff(end, self.cutoff.recorded, self.cutoff.basis)
        for version in self.observed_universe.view(scope, self.permissions, eligible_only=True):
            listing = version.row
            points = self.points._read(CODES[listing.asset], ((end - 31 * DAY).date(), end.date()))
            tail = tuple(points.get((Metric.PRICE, end - n * DAY)) for n in range(30, -1, -1))
            price, prior = tail[-1], tail[-2]
            supply = points.get((Metric.SUPPLY, end))
            old_supply = points.get((Metric.SUPPLY, end - DAY))
            clean = all(tail)
            change = price.value / prior.value - ONE if price and prior else None
            previous = tuple(t.value for t in tail[:-1]) if clean else ()
            cap = price.value * supply.value if price and supply else None
            old = prior.value * old_supply.value if prior and old_supply else None
            witnesses = tuple(
                dict.fromkeys(chain_witness(r) for r in (*tail, supply, old_supply) if r)
            )
            rows.append(
                MarketRow(
                    listing,
                    cap,
                    old,
                    change,
                    above_average=price.value > sum(previous[-20:], ZERO) / 20 if clean else None,
                    new_high=price.value > max(previous) if clean else None,
                    new_low=price.value < min(previous) if clean else None,
                    volatility=volatility((*previous, price.value)) if clean else None,
                    witnesses=(version.witness, *witnesses),
                )
            )
        return tuple(rows)

    def sentiment_series(self, asset, minimum, end):
        source = self.sentiment
        if (
            asset != "BTC"
            or source is None
            or not source.permitted
            or SENTIMENT_SCOPE not in self.permissions
            or source.acquisition == "fixture"
            or (source.dataset, source.provider, source.attribution)
            != (SENTIMENT_DATASET, SENTIMENT_PROVIDER, SENTIMENT_URL)
        ):
            return ()
        rows = []
        for r in source.readings:
            stamp = r.historical_boundary
            if (
                r.origin != "observed"
                or r.day in source.conflicts
                or not minimum <= stamp <= end
                or stamp > r.retrieved_at
            ):
                continue
            published = r.published_at
            witness = Witness(
                source.dataset,
                source.attribution,
                r.revision,
                stamp,
                r.retrieved_at,
                published if published == stamp else None,
                SENTIMENT_SCOPE,
                "phase-04-daily-index",
                r.receipt_digest or source.digest,
            )
            if witness.visible(self.cutoff, self.permissions):
                rows.append(Feature("sentiment", asset, stamp, D(r.value), "points", (witness,)))
        return tuple(rows)

    def feature_panel(self, asset, end, window):
        end = utc(end)
        if asset not in CODES or end > self.cutoff.decision or window not in {90, 180, 365, 730}:
            raise ValueError("Unsupported asset, anchor or replay window")
        return self.feature_range(asset, end - window * DAY, end)

    def feature_range(self, asset, start, end, *, include_market=True):
        """Reusable bounded raw history. Point-in-time callers must anchor the source view."""
        start, end = utc(start), utc(end)
        if (
            asset not in CODES
            or not start <= end <= self.cutoff.decision
            or (end - start).days > 7300
        ):
            raise ValueError("Unsupported feature range")
        closes = self.closes(asset)
        features = {name: [] for name in METHODS}
        for name, observations in price_feature_range(
            closes, start, end, asset, chain_witness
        ).items():
            features[name].extend(observations)
        features["sentiment"].extend(self.sentiment_series(asset, start, end))
        # A reference peg has its own economic identity. It never supplies exchange depth.
        if CODES[asset] in STABLES:
            for stamp, row in closes.items():
                if start <= stamp <= end:
                    features["peg"].append(
                        Feature(
                            "peg",
                            asset,
                            stamp,
                            abs(peg_deviation(row.value)),
                            "fraction",
                            (chain_witness(row),),
                        )
                    )
        for feature in (
            *(market_features(self.snapshot_market(end), end) if include_market else ()),
            *macro_history(self.macro, asset, start - 45 * DAY, end, self.cutoff, self.permissions),
            *derivative_history(
                self.derivatives, asset, start, end, self.cutoff, self.permissions, venue=self.spot
            ),
        ):
            features[feature.name].append(feature)
        return features

    def score(self, asset, end, window=180, *, weights=None, transform="percentile"):
        if self.cutoff.basis != Basis.LATEST and end < self.cutoff.decision:
            historical = replace(self, cutoff=Cutoff(end, self.cutoff.recorded, self.cutoff.basis))
            return historical.score(asset, end, window, weights=weights, transform=transform)
        if weights is not None and set(weights) - {item.code for item in DEFINITIONS}:
            raise ValueError("Weights reference an unknown research index")
        panel = self.feature_panel(asset, end, window)
        normalized = {
            name: result
            for name, series in panel.items()
            if (result := normalize(name, series, end, window, transform=transform)) is not None
        }
        return tuple(
            compose(defn, normalized, None if weights is None else weights.get(defn.code))
            for defn in DEFINITIONS
        ), normalized

    def sensitivity(self, asset, end, code, window=180, *, weights=None, transform="percentile"):
        from collections import Counter

        definition = next(d for d in DEFINITIONS if d.code == code)
        variants = []
        preferred = None if weights is None else {code: weights}
        _, baseline = self.score(asset, end, window, weights=preferred, transform=transform)
        configurations = (
            (
                ("Equal components", {p.name: D(1) for p in definition.parts}),
                (
                    "Equal evidence families",
                    {
                        p.name: ONE
                        / Counter(METHODS[x.name].family for x in definition.parts)[
                            METHODS[p.name].family
                        ]
                        for p in definition.parts
                    },
                ),
            )
            if not definition.divergence
            else ()
        )
        for label, alternative in configurations:
            variants.append((label, compose(definition, baseline, alternative)))
        for name in (p.name for p in definition.parts):
            without = {key: result for key, result in baseline.items() if key != name}
            variants.append((f"Remove {name}", compose(definition, without, weights)))
        groups = {METHODS[p.name].family for p in definition.parts}
        for family in sorted(groups):
            if sum(METHODS[p.name].family == family for p in definition.parts) <= 1:
                continue
            without = {
                name: result for name, result in baseline.items() if METHODS[name].family != family
            }
            variants.append((f"Remove {family} family", compose(definition, without, weights)))
        for days, method in (
            *((days, transform) for days in (90, 180, 365, 730) if days != window),
            (window, "robust" if transform == "percentile" else "percentile"),
        ):
            _, observations = self.score(asset, end, days, weights=preferred, transform=method)
            variants.append((f"{days} days / {method}", compose(definition, observations, weights)))
        return tuple(variants)

    def snapshot(self, asset, end, window=180, *, weights=None, transform="percentile"):
        from cryptorisk.intelligence.regimes import classify

        requested = self.cutoff
        effective = Cutoff(utc(end), requested.recorded, requested.basis)
        if effective.decision > requested.decision:
            raise ValueError("Snapshot end exceeds its requested information bound")
        fixed = replace(self, cutoff=effective) if effective != requested else self
        scores, normalized = fixed.score(asset, end, window, weights=weights, transform=transform)
        reference = fixed.observed_universe.view(effective, self.permissions, eligible_only=True)
        universe = sha256(
            repr(tuple((v.key, v.witness.revision) for v in reference)).encode()
        ).hexdigest()
        instrument = SPECS[CODES[asset]].dataset
        regimes = classify(normalized, asset)
        settings = tuple(
            (d.code, tuple(normalized_weights(d, (weights or {}).get(d.code)).items()))
            for d in DEFINITIONS
        )
        from cryptorisk.intelligence.regimes import VERSION as REGIMES_VERSION

        configuration = sha256(
            repr((VERSION, REGIMES_VERSION, VERSION_MARKS, window, transform, settings)).encode()
        ).hexdigest()
        revisions = tuple(
            sorted(
                {
                    w.revision
                    for n in normalized.values()
                    for feature in (n.feature, *n.calibration)
                    for w in feature.witnesses
                }
            )
        )
        return Snapshot(
            asset,
            end,
            effective,
            window,
            configuration,
            tuple(normalized.items()),
            tuple(name for name in METHODS if name not in normalized),
            scores,
            regimes,
            revisions,
            tuple(sorted(self.permissions)),
            requested,
            instrument,
            universe,
            (VERSION_MARKS, VERSION, REGIMES_VERSION),
        )


def price_feature_range(closes, start, end, scope, witness):
    """Shared Phase 09 price core for one instrument and a frozen evidence view."""
    features = {
        name: [] for name in ("volatility", "downside", "drawdown", "momentum", "trend", "rsi")
    }
    prices = []
    for n in range((end - start).days + 60, -1, -1):
        stamp = end - n * DAY
        prices.append(closes.get(stamp))
        if stamp < start or len(prices) < 31 or not all(prices[-31:]):
            continue
        facts = prices[-31:]
        levels = tuple(r.value for r in facts)
        changes = tuple(b / a - ONE for a, b in zip(levels[:-1], levels[1:], strict=True))
        losses = tuple(min(ZERO, r) for r in changes)
        increases = [ZERO] + [
            max(ZERO, b - a) for a, b in zip(levels[:-1], levels[1:], strict=True)
        ]
        decreases = [ZERO] + [
            max(ZERO, a - b) for a, b in zip(levels[:-1], levels[1:], strict=True)
        ]
        g = wilder([float(x) for x in increases[1:]], 14)[-1]
        loss = wilder([float(x) for x in decreases[1:]], 14)[-1]
        rsi = (
            D(50)
            if not g and not loss
            else D(100)
            if not loss
            else D(str(100 - 100 / (1 + g / loss)))
        )
        witnesses = tuple(map(witness, facts))
        for name, value in (
            ("volatility", volatility(levels)),
            ("downside", (sum((r * r for r in losses), ZERO) * 365 / len(losses)).sqrt()),
            ("drawdown", drawdown(levels).maximum),
            ("momentum", levels[-1] / levels[-8] - ONE),
            ("trend", levels[-1] / (sum(levels[-20:], ZERO) / 20) - ONE),
            ("rsi", rsi),
        ):
            features[name].append(Feature(name, scope, stamp, value, METHODS[name].unit, witnesses))
    return features


def volatility(levels):
    returns = tuple(float(b / a - ONE) for a, b in zip(levels[:-1], levels[1:], strict=True))
    return D(str(stdev(returns) * (365**0.5)))


@dataclass(frozen=True)
class Snapshot:
    asset: str
    end: datetime
    cutoff: Cutoff
    window: int
    configuration: str
    features: tuple
    missing: tuple[str, ...]
    scores: tuple[Score, ...]
    regimes: tuple
    revisions: tuple[str, ...]
    permissions: tuple[str, ...]
    requested_cutoff: Cutoff
    instrument: str
    universe: str
    methodologies: tuple[str, ...]

    @cached_property
    def identity(self):
        return sha256(
            repr(
                (
                    self.asset,
                    self.end,
                    self.cutoff,
                    self.configuration,
                    self.features,
                    self.missing,
                    self.revisions,
                    self.permissions,
                    self.requested_cutoff,
                    self.instrument,
                    self.universe,
                    self.methodologies,
                )
            ).encode()
        ).hexdigest()

    @property
    def predictive_eligible(self):
        # The approved asset-universe and execution coverage gates remain unclosed.
        return False


def authenticate(snapshot: Snapshot, research: Research, *, weights=None, transform="percentile"):
    verified = research.snapshot(
        snapshot.asset, snapshot.end, snapshot.window, weights=weights, transform=transform
    )
    if snapshot != verified:
        raise ValueError(
            "Claim does not reconstruct at the declared source and configuration cutoff"
        )
    return verified


def market_features(rows, end):
    """Publish breadth features only at the declared cross-sectional sample floor."""
    core = tuple(
        row
        for row in rows
        if row.listing.role == "primary"
        and row.listing.existence_basis != "reference archive bound; exchange membership unverified"
    )
    if len(core) < 20:
        return ()
    summary = market(core)
    minimum = (summary.expected * 4 + 4) // 5
    by_sector = tuple(
        stat
        for name, stat in sectors(core).items()
        if name != "Unclassified"
        and stat.expected >= 3
        and len(stat.leaders) * 5 >= stat.expected * 4
    )
    candidates = (
        ("breadth", summary.net, len(summary.leaders) >= minimum),
        (
            "above_average",
            summary.above_share,
            sum(row.above_average is not None for row in core) >= minimum,
        ),
        ("concentration", summary.hhi, summary.caps >= minimum),
        (
            "sector_participation",
            D(sum(stat.equal_weight > ZERO for stat in by_sector)) / len(by_sector)
            if len(by_sector) >= 3
            else None,
            len(by_sector) >= 3,
        ),
    )
    witnesses = tuple(dict.fromkeys(w for r in core for w in r.witnesses))
    return tuple(
        Feature(name, "dated-covered-reference-market", end, value, "fraction", witnesses)
        for name, value, enough in candidates
        if enough and value is not None and witnesses
    )


def market_report(research, end):
    rows = research.snapshot_market(end)
    return market(rows), rows
