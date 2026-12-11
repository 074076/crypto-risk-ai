"""Common-grid daily sentiment event studies and dependence-aware summaries."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from math import isfinite
from random import Random
from statistics import fmean, median, stdev

from cryptorisk.behaviour.sentiment import (
    CLASSES,
    DATASET,
    DAY,
    PROVIDER,
    History,
    Reading,
    midnight,
)
from cryptorisk.live import HISTORY_IDS, reference_dataset
from cryptorisk.models import Origin
from cryptorisk.technical.inputs import Series

HORIZONS = (7, 30, 90, 180)
MIN_EVENTS = 30
MIN_INDEPENDENT = 10
SEED = 804
REPLICATIONS = 1000
BLOCK_LENGTH = 2
MAX_RESAMPLE = 500
EXTREMES = {"Extreme Fear", "Extreme Greed"}


@dataclass(frozen=True)
class Prices:
    btc: Series
    eth: Series

    def __post_init__(self):
        a, b = self.btc.scope, self.eth.scope
        if a.origin == Origin.OBSERVED:
            for scope, asset_id in zip((a, b), HISTORY_IDS, strict=True):
                approved = reference_dataset(asset_id)
                instrument = approved.instrument
                if (
                    scope.dataset,
                    scope.instrument,
                    scope.provider,
                    scope.venue,
                    scope.volume_unit,
                    scope.price_basis,
                    scope.retrospective,
                ) != (
                    approved.dataset_id,
                    instrument.instrument_id,
                    approved.provider,
                    instrument.venue,
                    "USD reported volume",
                    "aggregate reference",
                    True,
                ):
                    raise ValueError("Unapproved daily reference identity or methodology")
        if (
            (a.asset, b.asset) != ("BTC", "ETH")
            or a.instrument == b.instrument
            or a.origin not in {Origin.OBSERVED, Origin.SYNTHETIC}
            or not a.permitted
            or not b.permitted
            or a.currency != "USD"
            or b.currency != "USD"
            or a.interval != 86400
            or b.interval != 86400
            or (a.provider, a.venue, a.origin, a.price_basis)
            != (b.provider, b.venue, b.origin, b.price_basis)
        ):
            raise ValueError("BTC and ETH must use compatible eligible daily USD references")
        if a.origin == Origin.OBSERVED:
            for series in (self.btc, self.eth):
                if issue := series.eligibility():
                    raise ValueError(issue)

    @property
    def origin(self) -> str:
        return "synthetic" if self.btc.scope.origin == Origin.SYNTHETIC else "observed"

    def eligible_series(self, cutoff: datetime) -> tuple[Series | None, Series | None]:
        if cutoff.utcoffset() is None:
            raise ValueError("Research cutoff requires a timezone")
        sources = []
        for series in (self.btc, self.eth):
            end = min(series.end, midnight(cutoff.astimezone(UTC).date()))
            if end <= series.start:
                sources.append(None)
                continue
            selected = replace(
                series,
                cutoff=cutoff,
                end=end,
                bars=tuple(
                    bar
                    for bar in series.bars
                    if bar.end <= end and max(bar.available, bar.retrieved) <= cutoff
                ),
            )
            if self.origin == "observed" and (issue := selected.eligibility()):
                raise ValueError(issue)
            sources.append(selected)
        return tuple(sources)

    def marks(self, cutoff: datetime):
        return tuple(
            {bar.end.astimezone(UTC).date(): bar for bar in series.bars} if series else {}
            for series in self.eligible_series(cutoff)
        )


def validate_history(history: History, prices: Prices) -> None:
    if (
        not history.permitted
        or prices.origin != history.latest.origin
        or (
            prices.origin == "observed"
            and (history.dataset, history.provider) != (DATASET, PROVIDER)
        )
    ):
        raise ValueError("Incompatible or unauthorized research inputs")


def designated_entry(boundary: datetime, delay_days: int = 0) -> datetime:
    return midnight(boundary.astimezone(UTC).date() + (delay_days + 1) * DAY)


@dataclass(frozen=True)
class FeatureEvent:
    """Dated feature decision and its reproducible research inputs."""

    day: date
    confirmed_at: datetime
    available_at: datetime
    sentiment_revision: str
    input_revisions: tuple[str, ...]
    values: tuple[tuple[str, float], ...]
    research_eligible: bool
    matched: bool
    origin: str
    kind: str
    asset: str

    def __post_init__(self):
        if (
            self.confirmed_at.utcoffset() is None
            or self.available_at.utcoffset() is None
            or self.confirmed_at < midnight(self.day)
            or self.kind not in {"divergence", "capitulation"}
            or self.asset not in {"BTC", "ETH"}
            or not self.sentiment_revision
            or not self.input_revisions
            or not self.values
            or any(not isfinite(value) for _, value in self.values)
        ):
            raise ValueError("Invalid timed feature evidence")


@dataclass(frozen=True)
class Cohort:
    name: str
    kind: str = "published"
    low: int = 0
    high: int = 100
    days: int = 5
    points: int = 15

    def __post_init__(self):
        if (
            self.kind
            not in {
                "published",
                "custom",
                "entry",
                "exit",
                "sustained",
                "gain",
                "loss",
                "all",
                "divergence",
                "capitulation",
            }
            or (self.kind == "published" and self.name not in CLASSES)
            or not 0 <= self.low <= self.high <= 100
            or not 2 <= self.days <= 365
            or not 1 <= self.points <= 100
        ):
            raise ValueError("Invalid predeclared cohort")


DEFAULT_COHORTS = tuple(Cohort(label) for label in CLASSES) + (
    Cohort("Custom 0–20", "custom", high=20),
    Cohort("Entry into an extreme", "entry"),
    Cohort("Exit from an extreme", "exit"),
    Cohort("Fifth consecutive extreme day", "sustained"),
    Cohort("Increase of at least 15 points", "gain"),
    Cohort("Decrease of at least 15 points", "loss"),
    Cohort("Confirmed divergence", "divergence"),
    Cohort("Capitulation proxy", "capitulation"),
)


@dataclass(frozen=True)
class Outcome:
    event: Reading
    entry: datetime
    exit: datetime
    entry_prices: tuple[float, float]
    exit_prices: tuple[float, float]
    paths: tuple[tuple[float, ...], tuple[float, ...]]
    returns: tuple[float, float]
    drawdowns: tuple[float, float]
    latest_input_receipt: datetime
    feature: FeatureEvent | None = None


@dataclass(frozen=True)
class Exclusion:
    event: Reading
    reason: str
    entry: datetime | None = None
    feature: FeatureEvent | None = None


@dataclass(frozen=True)
class Evaluation:
    assessed: tuple[Outcome | Exclusion, ...]
    horizon: int
    delay_days: int
    cutoff: datetime
    recorded: bool
    common_window: tuple[date, date] | None
    scheduled_window: tuple[date, date] | None
    delivered: int
    duplicate_or_conflicting: int
    unavailable_at_cutoff: int
    origin: str
    feature_kind: str | None = None
    feature_asset: str | None = None


@dataclass(frozen=True)
class Summary:
    count: int
    mean: float
    median: float
    sd: float | None
    minimum: float
    maximum: float
    percentiles: tuple[float, float, float]
    positive: float
    zero: float
    negative: float
    drawdown_percentiles: tuple[float, float, float]
    median_drawdown: float
    worst_drawdown: float


@dataclass(frozen=True)
class Report:
    outcomes: tuple[Outcome, ...]
    exclusions: tuple[tuple[str, int], ...]
    candidates: int
    nonoverlap: tuple[Outcome, ...]
    episode_sensitivity: tuple[Outcome, ...]
    full: Summary | None
    sensitivity: Summary | None
    benchmark: Summary | None
    episode_summary: Summary | None
    uncertainty: tuple[float, float] | None
    inference_reason: str | None
    delivered: int
    duplicate_or_conflicting: int
    outside_window: int
    unavailable_at_cutoff: int
    outside_cohort: int
    benchmark_count: int
    sensitivity_limits: tuple[str, ...]
    disjoint_episode_count: int
    unavailable_features: int
    resampling_sensitivity: tuple[tuple[str, tuple[float, float]], ...] = ()
    formal_inference: bool = False

    @property
    def descriptive_eligible(self) -> bool:
        return self.full is not None


def max_drawdown(path: tuple[float, ...]) -> float:
    if not path or any(not isfinite(mark) or mark <= 0 for mark in path):
        raise ValueError("Drawdown requires positive finite marks")
    peak = path[0]
    worst = 0.0
    for value in path:
        peak = max(value, peak)
        worst = max(worst, 1 - value / peak)
    return worst


def assess(
    history: History,
    prices: Prices,
    horizon: int,
    cutoff: datetime,
    *,
    delay_days=0,
    recorded=False,
    feature_kind: str | None = None,
    features: tuple[FeatureEvent, ...] = (),
) -> Evaluation:
    validate_history(history, prices)
    if (
        horizon not in HORIZONS
        or not 0 <= delay_days <= 7
        or cutoff.utcoffset() is None
        or feature_kind not in {None, "divergence", "capitulation"}
        or (features and feature_kind is None)
        or (recorded and history.acquisition == "imported")
    ):
        raise ValueError("Incompatible or unauthorized research inputs")
    series = prices.eligible_series(cutoff)
    marks = tuple(
        {bar.end.astimezone(UTC).date(): bar for bar in item.bars} if item else {}
        for item in series
    )
    common = sorted(marks[0].keys() & marks[1].keys())
    window = (common[0], common[-1]) if common else None
    schedule = None
    if all(item is not None for item in series):
        first = max(item.start for item in series) + DAY
        last = min(item.end for item in series)
        if first <= last:
            schedule = (first.astimezone(UTC).date(), last.astimezone(UTC).date())
    results = []
    by_date = {item.day: item for item in features}
    feature_assets = {item.asset for item in features}
    if (
        len(by_date) != len(features)
        or len(feature_assets) > 1
        or any(item.kind != feature_kind for item in features)
    ):
        raise ValueError("Conflicting feature evidence scope or dates")
    revisions = {
        f"price:{ref}": (bar.end, max(bar.available, bar.retrieved))
        for grid in marks
        for bar in grid.values()
        for ref in bar.refs
    }
    revisions.update(
        {
            f"sentiment:{item.revision}": (item.historical_boundary, item.available_at)
            for item in history.readings
            if item.available_at <= cutoff
        }
    )
    for event in history.readings:
        if event.available_at > cutoff:
            continue
        feature = by_date.get(event.day)
        if feature_kind and not _feature_is_eligible(
            feature, event, prices.origin, cutoff, revisions
        ):
            results.append(Exclusion(event, "Eligible feature evidence unavailable"))
            continue
        boundary = event.historical_boundary
        if recorded:
            boundary = max(boundary, event.available_at)
        if feature:
            boundary = max(boundary, feature.confirmed_at)
            if recorded:
                boundary = max(boundary, feature.available_at)
        entry = designated_entry(boundary, delay_days)
        results.append(
            _assess_path(event, feature, entry, horizon, cutoff, schedule, window, marks, recorded)
        )
    return Evaluation(
        tuple(results),
        horizon,
        delay_days,
        cutoff,
        recorded,
        window,
        schedule,
        len(history.readings) + history.duplicates + len(history.conflicts),
        history.duplicates + len(history.conflicts),
        len(history.readings) - len(results),
        prices.origin,
        feature_kind,
        next(iter(feature_assets), None),
    )


def _feature_is_eligible(feature, event, origin, cutoff, revisions):
    if (
        feature is None
        or not feature.research_eligible
        or feature.origin != origin
        or feature.sentiment_revision != event.revision
        or f"sentiment:{event.revision}" not in feature.input_revisions
        or max(feature.confirmed_at, feature.available_at) > cutoff
    ):
        return False
    return all(
        ref in revisions
        and revisions[ref][0] <= feature.confirmed_at
        and revisions[ref][1] <= feature.available_at
        for ref in feature.input_revisions
    )


def _assess_path(event, feature, entry, horizon, cutoff, schedule, window, marks, recorded):
    exit_at = entry + horizon * DAY
    if not schedule or entry.date() < schedule[0]:
        return Exclusion(event, "No common entry coverage", entry, feature)
    if not all(entry.date() in grid for grid in marks) and entry.date() <= schedule[1]:
        return Exclusion(event, "Missing common entry mark", entry, feature)
    if exit_at.date() > schedule[1] or exit_at > cutoff:
        return Exclusion(event, "Right-censored at common cutoff", entry, feature)
    days = tuple(entry.date() + i * DAY for i in range(horizon + 1))
    # A truncated tail can occur even inside a declared grid (including mathematical fixtures).
    if not window or exit_at.date() > window[1]:
        return Exclusion(event, "Right-censored at common cutoff", entry, feature)
    if any(day not in marks[0] or day not in marks[1] for day in days):
        return Exclusion(event, "Incomplete common daily path", entry, feature)
    bars = tuple(tuple(grid[day] for day in days) for grid in marks)
    receipts = tuple(max(bar.available, bar.retrieved) for row in bars for bar in row)
    if recorded and any(max(bar.available, bar.retrieved) > bar.end for row in bars for bar in row):
        return Exclusion(event, "Price receipt exceeds scheduled mark time", entry, feature)
    paths = tuple(tuple(float(bar.candle.close) for bar in row) for row in bars)
    if any(not isfinite(value) or value <= 0 for path in paths for value in path):
        return Exclusion(event, "Unavailable numeric price", entry, feature)
    wealth = tuple(tuple(mark / path[0] for mark in path) for path in paths)
    if any(not isfinite(value) or value <= 0 for path in wealth for value in path):
        return Exclusion(event, "Unavailable numeric return", entry, feature)
    return Outcome(
        event,
        entry,
        exit_at,
        tuple(path[0] for path in paths),
        tuple(path[-1] for path in paths),
        wealth,
        tuple(path[-1] - 1 for path in wealth),
        tuple(max_drawdown(path) for path in paths),
        max(event.available_at, feature.available_at if feature else event.available_at, *receipts),
        feature,
    )


def nonoverlapping(outcomes: tuple[Outcome, ...], *, latest=False) -> tuple[Outcome, ...]:
    selected = []
    for event in sorted(
        outcomes, key=lambda item: (item.entry, item.exit, item.event.day), reverse=latest
    ):
        if not selected or (
            event.exit <= selected[-1].entry if latest else event.entry >= selected[-1].exit
        ):
            selected.append(event)
    return tuple(reversed(selected)) if latest else tuple(selected)


def quantile(values, probability):
    ordered = sorted(values)
    index = probability * (len(ordered) - 1)
    left = int(index)
    right = min(left + 1, len(ordered) - 1)
    weight = index - left
    return ordered[left] * (1 - weight) + ordered[right] * weight


def summarize(returns, drawdowns) -> Summary | None:
    if (
        not returns
        or len(returns) != len(drawdowns)
        or any(not isfinite(x) for x in returns)
        or any(not isfinite(x) or not 0 <= x <= 1 for x in drawdowns)
    ):
        return None
    n = len(returns)
    scale = max(map(abs, returns)) or 1
    normalized = tuple(value / scale for value in returns)
    deviation = stdev(normalized) * scale if n > 1 else None
    middle = quantile(returns, 0.5)
    return Summary(
        n,
        fmean(normalized) * scale,
        middle,
        deviation if deviation is None or isfinite(deviation) else None,
        min(returns),
        max(returns),
        tuple(quantile(returns, p) for p in (0.05, 0.5, 0.95)),
        sum(x > 0 for x in returns) / n,
        sum(x == 0 for x in returns) / n,
        sum(x < 0 for x in returns) / n,
        tuple(quantile(drawdowns, p) for p in (0.05, 0.5, 0.95)),
        median(drawdowns),
        max(drawdowns),
    )


def bootstrap(values: tuple[float, ...], block: int = BLOCK_LENGTH) -> tuple[float, float]:
    if (
        not MIN_INDEPENDENT <= len(values) <= MAX_RESAMPLE
        or not 1 <= block <= len(values)
        or any(not isfinite(value) for value in values)
    ):
        raise ValueError("Sample outside resampling limits")
    rng = Random(SEED)
    means = []
    scale = max(map(abs, values)) or 1
    normalized = tuple(value / scale for value in values)
    for _ in range(REPLICATIONS):
        sample = []
        while len(sample) < len(values):
            start = rng.randrange(len(values) - block + 1)
            sample.extend(normalized[start : start + block])
        means.append(fmean(sample[: len(values)]))
    return quantile(means, 0.025) * scale, quantile(means, 0.975) * scale


def _member(event, previous, streak, cohort, feature):
    kind = cohort.kind
    if kind == "all":
        return True
    if kind == "published":
        return event.classification == cohort.name
    if kind == "custom":
        return cohort.low <= event.value <= cohort.high
    if kind == "sustained":
        return event.classification in EXTREMES and streak == cohort.days
    if kind in {"divergence", "capitulation"}:
        return bool(feature and feature.matched)
    if previous is None:
        return False
    if kind == "entry":
        return event.classification in EXTREMES and previous.classification != event.classification
    if kind == "exit":
        return (
            previous.classification in EXTREMES and previous.classification != event.classification
        )
    delta = event.value - previous.value
    return delta >= cohort.points if kind == "gain" else delta <= -cohort.points


def report(
    evaluation: Evaluation,
    cohort: Cohort,
    asset: str,
    *,
    uncertainty=False,
) -> Report:
    if asset not in ("BTC", "ETH") or evaluation.feature_asset not in {None, asset}:
        raise ValueError("Unsupported cohort asset")
    if (evaluation.feature_kind is not None and cohort.kind != evaluation.feature_kind) or (
        cohort.kind in {"divergence", "capitulation"} and evaluation.feature_kind != cohort.kind
    ):
        raise ValueError("Feature cohort requires a timed feature assessment")
    i = ("BTC", "ETH").index(asset)
    matched, episode_only, baseline = [], [], []
    exclusions = Counter()
    previous = None
    streak = 0
    prior_episode_selected = False
    outside = outside_cohort = unavailable_features = 0
    schedule = evaluation.scheduled_window
    for result in evaluation.assessed:
        event = result.event
        if previous is not None and (
            previous.day + DAY != event.day
            or previous.historical_boundary > event.historical_boundary
            or (evaluation.recorded and previous.available_at > event.available_at)
        ):
            previous = None
        same_class = previous is not None and event.classification == previous.classification
        streak = streak + 1 if same_class else 1
        if not same_class:
            prior_episode_selected = False
        in_window = bool(
            schedule and result.entry and schedule[0] <= result.entry.date() <= schedule[1]
        )
        if result.entry is None:
            unavailable_features += 1
        elif not in_window:
            outside += 1
        else:
            if isinstance(result, Outcome):
                baseline.append(result)
            if not _member(event, previous, streak, cohort, result.feature):
                outside_cohort += 1
            elif isinstance(result, Exclusion):
                exclusions[result.reason] += 1
            else:
                matched.append(result)
                if not prior_episode_selected:
                    episode_only.append(result)
                    prior_episode_selected = True
        previous = event
    chosen = tuple(matched)
    nonoverlap = nonoverlapping(chosen)
    episodes = tuple(episode_only)
    disjoint_episodes = nonoverlapping(episodes)

    def stats(rows):
        return summarize(
            tuple(row.returns[i] for row in rows), tuple(row.drawdowns[i] for row in rows)
        )

    descriptive = len(chosen) >= MIN_EVENTS
    reason = None
    if not descriptive:
        reason = f"At least {MIN_EVENTS} eligible events required"
    elif len(nonoverlap) < MIN_INDEPENDENT:
        reason = f"At least {MIN_INDEPENDENT} nonoverlapping windows required"
    elif len({item.returns[i] for item in nonoverlap}) < 2:
        reason = "Nonoverlapping outcomes have no observed return variation"
    elif len(nonoverlap) > MAX_RESAMPLE:
        reason = "Uncertainty calculation exceeds the configured sample limit"
    elif evaluation.origin != "synthetic" and len(disjoint_episodes) < MIN_INDEPENDENT:
        reason = f"At least {MIN_INDEPENDENT} disjoint sentiment episodes required for experimental resampling"

    interval = None
    alternatives = ()
    if uncertainty and not reason:
        values = tuple(item.returns[i] for item in nonoverlap)
        interval = bootstrap(values)
        alternatives = tuple(
            (f"Chronological, block {block}", bootstrap(values, block)) for block in (1, 3)
        )
        recent_first = nonoverlapping(chosen, latest=True)
        if MIN_INDEPENDENT <= len(recent_first) <= MAX_RESAMPLE:
            alternatives += (
                (
                    "Latest-first selection, block 2",
                    bootstrap(tuple(item.returns[i] for item in recent_first)),
                ),
            )
        if len(disjoint_episodes) >= MIN_INDEPENDENT:
            grouped = tuple(item.returns[i] for item in disjoint_episodes)
            alternatives += (("One observation per disjoint episode, block 2", bootstrap(grouped)),)
    limits = (
        f"Nonoverlapping sensitivity uses {len(nonoverlap)} observations. The initial floor is {MIN_INDEPENDENT}.",
        f"Episode sensitivity uses {len(episodes)} observations across {len(disjoint_episodes)} disjoint episode windows.",
        "Disjoint returns can remain dependent. Resampling estimates one cohort mean under experimental assumptions.",
    )
    return Report(
        chosen,
        tuple(sorted(exclusions.items())),
        len(chosen) + sum(exclusions.values()),
        nonoverlap,
        episodes,
        stats(chosen) if descriptive else None,
        stats(nonoverlap) if descriptive else None,
        stats(baseline) if descriptive and len(baseline) >= MIN_EVENTS else None,
        stats(episodes) if descriptive else None,
        interval,
        reason,
        evaluation.delivered,
        evaluation.duplicate_or_conflicting,
        outside,
        evaluation.unavailable_at_cutoff,
        outside_cohort,
        len(baseline),
        limits,
        len(disjoint_episodes),
        unavailable_features,
        alternatives,
    )
