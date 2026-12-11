"""Common-grid daily sentiment event studies and dependence-aware summaries."""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from math import isfinite
from random import Random
from statistics import fmean, median, stdev

from cryptorisk.behaviour.sentiment import CLASSES, DAY, History, Reading, midnight
from cryptorisk.models import Origin
from cryptorisk.technical.inputs import Series

HORIZONS = (7, 30, 90, 180)
MIN_EVENTS = 30
MIN_INDEPENDENT = 10
SEED = 804
REPLICATIONS = 1000
BLOCK_LENGTH = 2
EXTREMES = {"Extreme Fear", "Extreme Greed"}


@dataclass(frozen=True)
class Prices:
    btc: Series
    eth: Series

    def __post_init__(self):
        a, b = self.btc.scope, self.eth.scope
        if (
            (a.asset, b.asset) != ("BTC", "ETH")
            or a.instrument == b.instrument
            or not a.permitted
            or not b.permitted
            or a.currency != "USD"
            or b.currency != "USD"
            or a.interval != 86400
            or b.interval != 86400
            or (a.provider, a.venue, a.origin, a.price_basis)
            != (b.provider, b.venue, b.origin, b.price_basis)
            or (
                a.origin == Origin.OBSERVED
                and (a.provider != "coinlore" or a.price_basis != "aggregate reference")
            )
        ):
            raise ValueError("BTC and ETH must use compatible eligible daily USD references")

    @property
    def origin(self) -> str:
        return "synthetic" if self.btc.scope.origin == Origin.SYNTHETIC else "observed"

    def marks(self, cutoff: datetime):
        return tuple(
            {
                bar.end.astimezone(UTC).date(): bar
                for bar in series.bars
                if max(bar.available, bar.retrieved) <= cutoff
            }
            for series in (self.btc, self.eth)
        )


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


@dataclass(frozen=True)
class Exclusion:
    event: Reading
    reason: str


@dataclass(frozen=True)
class Evaluation:
    assessed: tuple[Outcome | Exclusion, ...]
    horizon: int
    delay_days: int
    cutoff: datetime
    recorded: bool
    common_window: tuple[date, date] | None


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
) -> Evaluation:
    if (
        horizon not in HORIZONS
        or not 0 <= delay_days <= 7
        or cutoff.utcoffset() is None
        or not history.permitted
        or prices.origin != history.latest.origin
    ):
        raise ValueError("Incompatible or unauthorized research inputs")
    marks = prices.marks(cutoff)
    common = sorted(marks[0].keys() & marks[1].keys())
    window = (common[0], common[-1]) if common else None
    results = []
    for event in history.readings:
        if event.available_at > cutoff:
            continue
        boundary = event.available_at if recorded else event.historical_boundary
        boundary += delay_days * DAY
        entry = midnight(boundary.astimezone(UTC).date() + DAY)
        exit_at = entry + horizon * DAY
        if not window or entry.date() < window[0]:
            results.append(Exclusion(event, "No common entry coverage"))
            continue
        if exit_at.date() > window[1] or exit_at > cutoff:
            results.append(Exclusion(event, "Right-censored at common cutoff"))
            continue
        days = tuple(entry.date() + i * DAY for i in range(horizon + 1))
        if any(day not in marks[0] or day not in marks[1] for day in days):
            results.append(Exclusion(event, "Incomplete common daily path"))
            continue
        bars = tuple(tuple(grid[day] for day in days) for grid in marks)
        if recorded and any(
            max(bar.available, bar.retrieved) > bar.end for row in bars for bar in row
        ):
            results.append(Exclusion(event, "Price receipt exceeds scheduled mark time"))
            continue
        paths = tuple(tuple(float(bar.candle.close) for bar in row) for row in bars)
        if any(not isfinite(value) or value <= 0 for path in paths for value in path):
            results.append(Exclusion(event, "Unavailable numeric price"))
            continue
        returns = tuple(path[-1] / path[0] - 1 for path in paths)
        wealth = tuple(tuple(mark / path[0] for mark in path) for path in paths)
        if any(not isfinite(value) or value <= 0 for path in wealth for value in path):
            results.append(Exclusion(event, "Unavailable numeric return"))
            continue
        results.append(
            Outcome(
                event,
                entry,
                exit_at,
                tuple(path[0] for path in paths),
                tuple(path[-1] for path in paths),
                wealth,
                returns,
                tuple(max_drawdown(path) for path in paths),
                max(
                    event.available_at,
                    *(max(bar.available, bar.retrieved) for row in bars for bar in row),
                ),
            )
        )
    return Evaluation(tuple(results), horizon, delay_days, cutoff, recorded, window)


def nonoverlapping(outcomes: tuple[Outcome, ...]) -> tuple[Outcome, ...]:
    selected = []
    for event in sorted(outcomes, key=lambda item: (item.entry, item.exit, item.event.day)):
        if not selected or event.entry >= selected[-1].exit:
            selected.append(event)
    return tuple(selected)


def quantile(values, probability):
    ordered = sorted(values)
    index = probability * (len(ordered) - 1)
    left = int(index)
    right = min(left + 1, len(ordered) - 1)
    weight = index - left
    return ordered[left] * (1 - weight) + ordered[right] * weight


def summarize(returns, drawdowns) -> Summary | None:
    if not returns:
        return None
    n = len(returns)
    return Summary(
        n,
        fmean(returns),
        median(returns),
        stdev(returns) if n > 1 else None,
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


def bootstrap(values: tuple[float, ...]) -> tuple[float, float]:
    if not MIN_INDEPENDENT <= len(values) <= 500:
        raise ValueError("Independent sample outside research resource limits")
    rng = Random(SEED)
    means = []
    for _ in range(REPLICATIONS):
        sample = []
        while len(sample) < len(values):
            start = rng.randrange(len(values) - BLOCK_LENGTH + 1)
            sample.extend(values[start : start + BLOCK_LENGTH])
        means.append(fmean(sample[: len(values)]))
    return quantile(means, 0.025), quantile(means, 0.975)


def _member(event, previous, streak, cohort, feature_days):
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
        return event.day in feature_days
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
    feature_days=frozenset(),
) -> Report:
    if asset not in ("BTC", "ETH"):
        raise ValueError("Unsupported cohort asset")
    i = ("BTC", "ETH").index(asset)
    matched, episode_only, baseline = [], [], []
    exclusions = Counter()
    previous = None
    streak = 0
    prior_episode_selected = False
    window = evaluation.common_window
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
        if isinstance(result, Outcome):
            baseline.append(result)
        if (
            window is not None
            and window[0] - (evaluation.delay_days + 2) * DAY <= event.day <= window[1]
        ):
            if _member(event, previous, streak, cohort, feature_days):
                if isinstance(result, Exclusion):
                    exclusions[result.reason] += 1
                else:
                    matched.append(result)
                    if not prior_episode_selected:
                        episode_only.append(result)
                        prior_episode_selected = True
        previous = event
    chosen = tuple(matched)
    nonoverlap = nonoverlapping(chosen)

    def stats(rows):
        return summarize(
            tuple(row.returns[i] for row in rows), tuple(row.drawdowns[i] for row in rows)
        )

    reason = None
    if len(chosen) < MIN_EVENTS:
        reason = f"At least {MIN_EVENTS} eligible events required"
    elif len(nonoverlap) < MIN_INDEPENDENT:
        reason = f"At least {MIN_INDEPENDENT} nonoverlapping windows required"
    elif len({item.returns[i] for item in nonoverlap}) < 2:
        reason = "Nonoverlapping outcomes have no observed return variation"
    elif len(nonoverlap) > 500:
        reason = "Uncertainty calculation exceeds the configured sample limit"
    interval = (
        bootstrap(tuple(item.returns[i] for item in nonoverlap))
        if uncertainty and not reason
        else None
    )
    return Report(
        chosen,
        tuple(sorted(exclusions.items())),
        len(chosen) + sum(exclusions.values()),
        nonoverlap,
        tuple(episode_only),
        stats(chosen),
        stats(nonoverlap),
        stats(baseline),
        stats(episode_only),
        interval,
        reason,
    )
