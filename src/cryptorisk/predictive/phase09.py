"""Bounded Phase 09 reconstruction for research panels."""

from bisect import bisect_left, bisect_right
from dataclasses import replace

from cryptorisk.intelligence.indices import DEFINITIONS, WINDOWS, compose, normalize
from cryptorisk.intelligence.integrations import MAPPINGS
from cryptorisk.intelligence.regimes import classify
from cryptorisk.intelligence.research import market_features, price_feature_range
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.onchain.contracts import DAY, utc
from cryptorisk.predictive.history import VENUE_DATASET, decision_cutoff, venue_index

MAX_ANCHORS = 6500
MACRO_COMPONENTS = {value[0] for value in MAPPINGS.values()} | {"real_yield"}


def phase09_rows(research, asset, anchors, *, window=180, venue=()):
    """Yield exact registered scores and regimes, reusing raw history in latest mode."""
    dates = tuple(utc(stamp) for stamp in anchors)
    if (
        len(dates) > MAX_ANCHORS
        or dates != tuple(sorted(set(dates)))
        or window not in WINDOWS
        or dates
        and (dates[-1] > research.cutoff.decision or (dates[-1] - dates[0]).days >= 6500)
    ):
        raise ValueError("Invalid bounded Phase 09 decision schedule")
    if not dates:
        return
    if research.cutoff.basis != Basis.LATEST:
        if len(dates) > 366:
            raise ValueError("Point-in-time decisions require calendar-year batches")
        for stamp in dates:
            historical = replace(research, cutoff=decision_cutoff(research.cutoff, stamp))
            if venue:
                admitted = tuple(
                    venue_index(venue, historical.cutoff, research.permissions).values()
                )
                latest = replace(
                    historical, cutoff=Cutoff(stamp, historical.cutoff.recorded, Basis.LATEST)
                )
                if admitted:
                    yield from phase09_rows(latest, asset, (stamp,), window=window, venue=admitted)
                else:
                    yield (
                        stamp,
                        tuple(compose(definition, {}) for definition in DEFINITIONS),
                        classify({}, asset),
                    )
            else:
                scores, normalized = historical.score(asset, stamp, window)
                yield stamp, scores, classify(normalized, asset)
        return

    beginning = dates[0] - (window + 45) * DAY
    if venue:
        if asset != "SOL":
            raise ValueError("Expected an approved SOL/USDT venue archive")
        index = venue_index(venue, research.cutoff, research.permissions)
        series = price_feature_range(
            index, beginning, dates[-1], VENUE_DATASET, lambda p: p.witness
        )
    else:
        series = research.feature_range(asset, beginning, dates[-1], include_market=False)
    indexed = {}
    for name, observations in series.items():
        ordered = tuple(sorted(observations, key=lambda f: f.end))
        if ordered:
            indexed[name] = (tuple(f.end for f in ordered), ordered)
    for stamp in dates:
        normalized = {}
        for name, (ends, observations) in indexed.items():
            left = bisect_left(
                ends, stamp - (window + (45 if name in MACRO_COMPONENTS else 0)) * DAY
            )
            right = bisect_right(ends, stamp)
            item = normalize(name, observations[left:right], stamp, window)
            if item is not None:
                normalized[name] = item
        if not venue and len(research.observed_universe.events) >= 20:
            for feature in market_features(research.snapshot_market(stamp), stamp):
                normalized[feature.name] = normalize(feature.name, (feature,), stamp, window)
        scores = tuple(compose(definition, normalized) for definition in DEFINITIONS)
        yield stamp, scores, classify(normalized, asset)
