"""Compatible archive revisions, feature construction, and descriptive hypotheses."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from itertools import groupby

from cryptorisk.onchain import VERSION
from cryptorisk.onchain.archive_store import StoredArchive
from cryptorisk.onchain.contracts import (
    DAY,
    ONE,
    STABLES,
    ZERO,
    Asset,
    Metric,
    Observation,
    Receipt,
    Withdrawal,
    decimal,
    midnight,
    revision,
    utc,
)
from cryptorisk.onchain.sources import SPECS, Archive

MAX_ARCHIVES = 24
MAX_OBSERVATIONS = 400_000
LOOKBACK = 7


@dataclass(frozen=True)
class RevisionIssue:
    metric: Metric
    day: date
    prior_revision: str
    receipt: Receipt
    reason: str


@dataclass(frozen=True)
class ArchiveView:
    rows: tuple[Observation, ...] = ()
    issues: tuple[RevisionIssue, ...] = ()


def _observation(event):
    return event.prior if isinstance(event, Withdrawal) else event


def _key(event):
    row = _observation(event)
    return row.asset, row.metric, row.start, row.end


def _signature(event):
    if isinstance(event, Withdrawal):
        return (event.prior.revision, event.reason)
    return event.value, event.published, event.source_completion


class _RevisionState:
    def __init__(self):
        self.current = {}
        self.prior = {}
        self.issues = {}

    def apply(self, events):
        at_receipt = {}
        for event in events:
            key = _key(event)
            previous = at_receipt.setdefault(key, event)
            if (
                type(event) is not type(previous)
                or _observation(event).scope != _observation(previous).scope
                or _signature(event) != _signature(previous)
            ):
                raise ValueError("Conflicting same-time revisions")

        for key, event in at_receipt.items():
            row = _observation(event)
            prior = self.prior.get(key)
            if prior and prior.scope != row.scope:
                raise ValueError("Incompatible source, method, finality or origin revisions")
            if isinstance(event, Withdrawal):
                if prior is None or prior != row:
                    raise ValueError("Withdrawal must reference the latest admitted observation")
                self.exclude(key, event.receipt, "explicit withdrawal")
            else:
                old = self.current.get(key)
                if old is None or _signature(old) != _signature(row):
                    self.current[key] = self.prior[key] = row
                self.issues.pop(key, None)

    def exclude(self, key, receipt, reason):
        self.current.pop(key, None)
        prior = self.prior[key]
        self.issues[key] = RevisionIssue(
            prior.metric, prior.start.date(), prior.revision, receipt, reason
        )

    def view(self):
        return ArchiveView(
            tuple(sorted(self.current.values(), key=lambda r: (r.end, r.metric))),
            tuple(sorted(self.issues.values(), key=lambda r: (r.day, r.metric))),
        )


@dataclass(frozen=True)
class ResearchCollection:
    archives: tuple[Archive | StoredArchive, ...] = ()

    def add(self, archive: Archive | StoredArchive, *, permitted: bool):
        if not permitted or archive.spec != SPECS.get(archive.spec.code):
            raise ValueError("Local research permission required")
        if any(a == archive for a in self.archives):
            return self
        existing = self.archives
        if isinstance(archive, StoredArchive):
            previous = tuple(
                a
                for a in existing
                if isinstance(a, StoredArchive) and (a.path, a.spec) == (archive.path, archive.spec)
            )
            if previous and previous[0].receipt.acquired > archive.receipt.acquired:
                return self
            existing = tuple(a for a in existing if a not in previous)
        archives = (*existing, archive)
        manual = tuple(a for a in archives if isinstance(a, Archive))
        if (
            len(manual) > MAX_ARCHIVES
            or len(archives) - len(manual) > 64
            or sum(len(a.rows) + len(a.withdrawals) + len(a.blanks) for a in manual)
            > MAX_OBSERVATIONS
        ):
            raise ValueError(
                "Collection budget exceeded. Clear the session collection before reloading."
            )
        return ResearchCollection(archives)

    def snapshot(self, code: str, cutoff: datetime, *, permitted: bool, window=None) -> ArchiveView:
        if not permitted or code not in SPECS:
            return ArchiveView()
        cutoff = utc(cutoff)
        if window is not None and not window[0] <= window[1]:
            raise ValueError("Invalid Coin Metrics observation window")
        entries = []
        for a in self.archives:
            if a.spec.code != code:
                continue
            if isinstance(a, StoredArchive):
                entries.extend((stamp, False, a, digest) for _, stamp, digest in a.versions(cutoff))
            elif a.receipt.acquired <= cutoff:
                entries.append((a.receipt.acquired, a.receipt.origin != "direct", a, None))
        archives = (
            a.load(stamp, digest, window) if digest is not None else a
            for stamp, _, a, digest in sorted(entries, key=lambda entry: entry[:2])
        )
        state = _RevisionState()
        for _received, group in groupby(archives, key=lambda a: a.receipt.acquired):
            batch = tuple(group)
            exports = tuple(a for a in batch if not a.partial)
            if exports and any(
                (a.receipt.fingerprint, a.partial, a.withdrawals)
                != (exports[0].receipt.fingerprint, False, exports[0].withdrawals)
                for a in batch
            ):
                raise ValueError("Conflicting same-time archive snapshots")
            events = tuple(
                item
                for a in batch
                for item in (*a.rows, *a.withdrawals)
                if _observation(item).visible(cutoff)
                and (window is None or window[0] <= _observation(item).start.date() <= window[1])
            )
            reported = {_key(item) for item in events}
            blanks = {
                (a.spec.asset, metric, midnight(day), midnight(day) + DAY): a.receipt
                for a in batch
                for day, metric in a.blanks
                if window is None or window[0] <= day <= window[1]
            }
            if reported & blanks.keys():
                raise ValueError("Conflicting same-time observation and blank")
            state.apply(events)
            for key in state.current.keys() & blanks.keys():
                state.exclude(key, blanks[key], "ambiguous blank in archive")
            if exports:
                # The named full-export route is a replacement. Blanks, missing days,
                # missing columns and truncated tails do not authenticate a retraction.
                for key in state.current.keys() - reported:
                    state.exclude(
                        key, exports[0].receipt, "ambiguous omission from replacement archive"
                    )
        return state.view()

    def view(
        self, code: str, cutoff: datetime, *, permitted: bool, window=None
    ) -> tuple[Observation, ...]:
        return self.snapshot(code, cutoff, permitted=permitted, window=window).rows


def latest_rows(rows, cutoff: datetime) -> tuple[Observation, ...]:
    cutoff = utc(cutoff)
    state = _RevisionState()
    eligible = sorted(
        (r for r in rows if r.available <= cutoff and _observation(r).visible(cutoff)),
        key=lambda r: (r.available, _observation(r).revision),
    )
    for _received, group in groupby(eligible, key=lambda row: row.available):
        state.apply(group)
    return state.view().rows


@dataclass(frozen=True)
class Rule:
    metric: Metric
    change: str
    direction: int
    threshold: Decimal


@dataclass(frozen=True)
class Hypothesis:
    name: str
    requirements: tuple[Rule, ...]
    alternatives: tuple[str, ...]
    optional: tuple[Metric, ...] = ()


def rule(metric, change, direction, threshold):
    return Rule(metric, change, direction, decimal(threshold))


REGISTRY = (
    Hypothesis(
        "Network activity expansion",
        (
            rule(Metric.TRANSACTIONS, "mean change", 1, "0.10"),
            rule(Metric.ACTIVE, "mean change", 1, "0.05"),
        ),
        ("Automation, batching, bridge traffic or changed transaction composition",),
        (Metric.TRANSFERS, Metric.FEES),
    ),
    Hypothesis(
        "Network activity contraction",
        (
            rule(Metric.TRANSACTIONS, "mean change", -1, "0.10"),
            rule(Metric.ACTIVE, "mean change", -1, "0.05"),
        ),
        ("Batching, protocol changes or changes in observation coverage",),
        (Metric.TRANSFERS,),
    ),
    Hypothesis(
        "Elevated congestion",
        (
            rule(Metric.FEES, "mean change", 1, "0.25"),
            rule(Metric.UTILIZATION, "mean", 1, "0.75"),
        ),
        ("Fee bidding, gas schedule changes and changes in transaction mix",),
        (Metric.TRANSACTIONS,),
    ),
    Hypothesis(
        "Elevated large-transfer activity",
        (rule(Metric.LARGE_COUNT, "mean change", 1, "0.25"),),
        ("Custody operations, self-transfers and bridge rebalancing",),
        (Metric.TRANSFERS,),
    ),
    Hypothesis(
        "Potential exchange deposit pressure",
        (
            rule(Metric.EXCHANGE_IN, "mean change", 1, "0.20"),
            rule(Metric.EXCHANGE_OUT, "mean change", -1, "0"),
        ),
        ("Custody consolidation or transfers with no subsequent trade",),
    ),
    Hypothesis(
        "Potential exchange withdrawal pressure",
        (
            rule(Metric.EXCHANGE_OUT, "mean change", 1, "0.20"),
            rule(Metric.EXCHANGE_IN, "mean change", -1, "0"),
        ),
        ("Custody or collateral movements unrelated to market purchases",),
    ),
    Hypothesis(
        "Stablecoin supply expansion",
        (rule(Metric.SUPPLY, "endpoint change", 1, "0.01"),),
        ("Treasury inventory movements, bridge migration and issuance timing",),
    ),
    Hypothesis(
        "Stablecoin supply contraction",
        (rule(Metric.SUPPLY, "endpoint change", -1, "0.01"),),
        ("Inventory, chain migration and contract changes",),
    ),
    Hypothesis(
        "DeFi valuation expansion",
        (rule(Metric.TVL, "endpoint change", 1, "0.10"),),
        ("Higher token marks, migrations, FX and changing scope",),
        (Metric.TVL_QUANTITY,),
    ),
    Hypothesis(
        "DeFi quantity-driven growth",
        (rule(Metric.TVL_QUANTITY, "total", 1, "0"),),
        ("Token migration or classification changes",),
        (Metric.TVL,),
    ),
    Hypothesis(
        "Mining revenue pressure",
        (
            rule(Metric.SUBSIDY, "mean change", -1, "0.05"),
            rule(Metric.FEES, "mean change", -1, "0.25"),
        ),
        ("Scheduled subsidy reduction and block-timing variance",),
        (Metric.PRICE,),
    ),
    Hypothesis(
        "Hash-rate contraction",
        (rule(Metric.HASHRATE, "mean change", -1, "0.10"),),
        ("Stochastic block times and changing difficulty",),
        (Metric.BLOCKS,),
    ),
    Hypothesis(
        "Elevated movement of older outputs",
        (rule(Metric.OLD_SPENT, "mean change", 1, "0.25"),),
        ("Custody rotation, self-spends and relabeling",),
    ),
    Hypothesis(
        "Elevated realized-value ratio",
        (rule(Metric.MVRV, "percentile", 1, "0.90"),),
        ("Historical valuation convention and changing supply composition",),
    ),
    Hypothesis(
        "Depressed realized-value ratio",
        (rule(Metric.MVRV, "percentile", -1, "0.10"),),
        ("Historical valuation convention and changing supply composition",),
    ),
)
HYPOTHESES = {h.name: h for h in REGISTRY}


@dataclass(frozen=True)
class Feature:
    rule: Rule
    asset: Asset
    start: datetime
    end: datetime
    value: Decimal
    available: datetime
    revisions: tuple[Observation, ...]
    revision: str


@dataclass(frozen=True)
class Evidence:
    hypothesis: Hypothesis
    state: str
    supports: tuple[Feature, ...]
    contradictions: tuple[Feature, ...]
    missing: tuple[str, ...]
    optional_observed: tuple[Metric, ...]
    confirmed: datetime | None
    version: str = VERSION


def _window(points, end, n):
    dates = [end - i * DAY for i in reversed(range(n))]
    if any(d not in points for d in dates):
        return None
    return tuple(points[d] for d in dates)


def construct(rows, asset: Asset, spec: Rule, end: datetime, asof: datetime) -> Feature | None:
    """Exact contiguous windows, with revisions frozen at the actual information cutoff."""
    end, asof = utc(end), utc(asof)
    if end > asof or end.time() != datetime.min.time():
        raise ValueError("Historical evidence requires a closed UTC daily boundary")
    selected = latest_rows(
        (r for r in rows if _observation(r).metric == spec.metric and _observation(r).end <= end),
        asof,
    )
    if not selected:
        return None
    if (
        any(r.asset != asset or r.end - r.start != DAY for r in selected)
        or len({r.scope for r in selected}) != 1
    ):
        raise ValueError("Feature observations must be one compatible daily series")
    by_day = {r.end: r for r in selected}
    counts = {
        "percentile": 31,
        "mean change": 2 * LOOKBACK,
        "endpoint change": LOOKBACK + 1,
        "mean": LOOKBACK,
        "total": LOOKBACK,
    }
    needed = _window(by_day, end, counts[spec.change])
    if not needed:
        return None
    values = tuple(row.value for row in needed)
    with localcontext() as ctx:
        ctx.prec = 64
        if spec.change == "mean change":
            before = sum(values[:LOOKBACK], ZERO)
            value = sum(values[LOOKBACK:], ZERO) / before - ONE if before else None
        elif spec.change == "endpoint change":
            value = values[-1] / values[0] - ONE if values[0] else None
        elif spec.change == "mean":
            value = sum(values, ZERO) / LOOKBACK
        elif spec.change == "total":
            value = sum(values, ZERO)
        else:
            target = values[-1]
            earlier = values[:-1]
            value = (
                sum(x < target for x in earlier)
                + Decimal("0.5") * sum(x == target for x in earlier)
            ) / len(earlier)
    if value is None:
        return None
    return Feature(
        spec,
        asset,
        needed[0].start,
        end,
        value,
        max(o.available for o in needed),
        needed,
        revision(spec, *(o.revision for o in needed)),
    )


def assess(
    hypothesis: Hypothesis,
    rows,
    asset: Asset,
    end: datetime,
    cutoff: datetime,
    *,
    decision_at: datetime | None = None,
) -> Evidence:
    end, cutoff = utc(end), utc(cutoff)
    asof = utc(decision_at) if decision_at is not None else cutoff
    if not end <= asof <= cutoff:
        raise ValueError("Invalid evaluation chronology")
    rows = tuple(rows)
    if (
        any(r.asset != asset for r in rows)
        or len(
            {
                (
                    r.receipt.dataset,
                    r.receipt.source,
                    r.receipt.permission,
                    r.receipt.origin == "synthetic",
                )
                for r in rows
            }
        )
        > 1
    ):
        raise ValueError("Do not mix chain, data source, permission or synthetic scope")
    supports = []
    contradicts = []
    missing = []
    stable_rule = hypothesis.name.startswith("Stablecoin")
    applicable = not stable_rule or asset in {item.asset for item in STABLES.values()}
    for requirement in hypothesis.requirements:
        feature = construct(rows, asset, requirement, end, asof) if applicable else None
        if feature is None:
            missing.append(f"{requirement.metric} · compatible complete window required")
            continue
        threshold = requirement.threshold
        if requirement.change == "percentile":
            passes = (
                feature.value >= threshold
                if requirement.direction > 0
                else feature.value <= threshold
            )
        else:
            directed = feature.value * requirement.direction
            passes = directed >= threshold if threshold else directed > ZERO
        (supports if passes else contradicts).append(feature)
    if missing:
        state = "Insufficient evidence"
    elif not contradicts:
        state = "Supported"
    elif supports:
        state = "Mixed"
    else:
        state = "Contradicted"
    optional = tuple(
        m
        for m in hypothesis.optional
        if any(row.metric == m and row.end == end and row.visible(asof) for row in rows)
    )
    confirmed = max((f.available for f in (*supports, *contradicts)), default=None)
    return Evidence(
        hypothesis, state, tuple(supports), tuple(contradicts), tuple(missing), optional, confirmed
    )


def compatible_marks(rows, asset: Asset, cutoff: datetime) -> dict[datetime, Observation]:
    marks = latest_rows((r for r in rows if _observation(r).metric == Metric.PRICE), cutoff)
    if (
        any(r.asset != asset or r.end - r.start != DAY for r in marks)
        or len({r.scope for r in marks}) > 1
    ):
        raise ValueError("Study needs one daily USD price methodology and identity")
    return {row.end: row for row in marks}


@dataclass(frozen=True)
class Episode:
    entry: datetime
    exit: datetime
    result: Decimal
    drawdown: Decimal
    annualized_volatility: Decimal
    event: Feature
    marks: tuple[Observation, ...]


@dataclass(frozen=True)
class StudyArm:
    outcomes: tuple[Episode, ...]
    nonoverlapping: int
    missing_entry: int
    incomplete: int
    censored: int
    incompatible: int
    exploratory_mean: Decimal | None


@dataclass(frozen=True)
class Study(StudyArm):
    horizon: int
    candidate_dates: int
    missing_feature_windows: int
    nonqualifying: int
    qualifying: int
    benchmark: StudyArm | None
    scope: str

    @property
    def benchmark_relative_mean(self) -> Decimal | None:
        if (
            self.exploratory_mean is None
            or self.benchmark is None
            or self.benchmark.exploratory_mean is None
        ):
            return None
        with localcontext() as ctx:
            ctx.prec = 64
            return self.exploratory_mean - self.benchmark.exploratory_mean


@dataclass(frozen=True)
class ActivityCohort:
    start: datetime
    end: datetime
    cutoff: datetime
    recorded: bool
    windows: tuple[Feature | None, ...]


ACTIVITY_RULE = HYPOTHESES["Network activity expansion"].requirements[0]


def _candidate_feature(index, asset, day, cutoff):
    rows = (row for i in range(2 * LOOKBACK) for row in index.get(day - i * DAY, ()))
    return construct(rows, asset, ACTIVITY_RULE, day, cutoff)


def _feature_index(rows, asset):
    result = {}
    scopes = set()
    for item in rows:
        row = _observation(item)
        if row.metric == ACTIVITY_RULE.metric:
            if row.asset != asset:
                raise ValueError("Historical cohort requires one asset")
            scopes.add(row.scope)
            result.setdefault(row.end, []).append(item)
    if len(scopes) > 1:
        raise ValueError("Historical cohort requires a single compatible methodology")
    return result


def cohort_from_activity(
    rows, asset: Asset, end: datetime, cutoff: datetime, *, recorded=False, days=365
) -> ActivityCohort:
    """Account for every predeclared date, including sessions with no eligible feature."""
    end, cutoff = utc(end), utc(cutoff)
    if (
        type(days) is not int
        or not 1 <= days <= 365
        or type(recorded) is not bool
        or end > cutoff
        or end.time() != datetime.min.time()
    ):
        raise ValueError("Invalid cohort window")
    index = _feature_index(rows, asset)
    start = end - (days - 1) * DAY
    dates = tuple(start + i * DAY for i in range(days))
    return ActivityCohort(
        start,
        end,
        cutoff,
        recorded,
        tuple(_candidate_feature(index, asset, day, day if recorded else cutoff) for day in dates),
    )


def _path_arm(windows, marks, horizon, *, recorded):
    from cryptorisk.behaviour.study import MIN_EVENTS, designated_entry

    end = max(marks, default=None)
    mark_scope = next(iter(marks.values())).receipt if marks else None
    outcomes = []
    missing_entry = incomplete = censored = incompatible = 0
    for event in windows:
        if mark_scope and any(
            (r.receipt.origin == "synthetic") != (mark_scope.origin == "synthetic")
            or (r.receipt.source, r.receipt.dataset, r.receipt.permission)
            != (mark_scope.source, mark_scope.dataset, mark_scope.permission)
            for r in event.revisions
        ):
            incompatible += 1
            continue
        boundary = max(
            event.end,
            *(r.published or max(r.end, r.source_completion or r.end) for r in event.revisions),
        )
        if recorded:
            boundary = max(boundary, event.available)
        entry = designated_entry(boundary)
        exit_at = entry + horizon * DAY
        if end is None or exit_at > end:
            censored += 1
        elif entry not in marks:
            missing_entry += 1
        elif (path := _window(marks, exit_at, horizon + 1)) is None:
            incomplete += 1
        else:
            outcomes.append(_episode(event, entry, exit_at, path))

    outcomes.sort(key=lambda outcome: (outcome.entry, outcome.exit, outcome.event.end))
    nonoverlap = 0
    latest = None
    for outcome in outcomes:
        if latest is None or outcome.entry >= latest:
            nonoverlap += 1
            latest = outcome.exit
    with localcontext() as ctx:
        ctx.prec = 64
        avg = (
            sum((x.result for x in outcomes), ZERO) / len(outcomes)
            if len(outcomes) >= MIN_EVENTS
            else None
        )
    return StudyArm(
        tuple(outcomes), nonoverlap, missing_entry, incomplete, censored, incompatible, avg
    )


def _episode(event, entry, exit_at, path):
    with localcontext() as ctx:
        ctx.prec = 64
        peak = path[0].value
        draw = ZERO
        for point in path:
            peak = max(peak, point.value)
            draw = max(draw, ONE - point.value / peak)
        increments = tuple(b.value / a.value - ONE for a, b in zip(path, path[1:], strict=False))
        mean = sum(increments, ZERO) / len(increments)
        volatility = (
            sum(((x - mean) ** 2 for x in increments), ZERO) / (len(increments) - 1) * 365
        ).sqrt()
        return Episode(
            entry, exit_at, path[-1].value / path[0].value - ONE, draw, volatility, event, path
        )


def event_study(
    events: ActivityCohort | tuple[Feature, ...],
    prices: tuple[Observation, ...],
    asset: Asset,
    cutoff: datetime,
    *,
    horizon: int,
    observations=None,
) -> Study:
    """Validate dated features and compare against every feature-eligible benchmark date."""
    from cryptorisk.behaviour.study import HORIZONS

    cutoff = utc(cutoff)
    if horizon not in HORIZONS:
        raise ValueError("Unsupported study horizon")
    rows = tuple(prices if observations is None else observations)
    marks = compatible_marks(prices, asset, cutoff)
    benchmark = None
    recorded = False
    missing = nonqualifying = 0
    if isinstance(events, ActivityCohort):
        days = (events.end - events.start) // DAY + 1
        if events.cutoff != cutoff or not 1 <= days <= 365:
            raise ValueError("Study cutoff or candidate grid does not match the cohort")
        reconstructed = cohort_from_activity(
            rows, asset, events.end, cutoff, recorded=events.recorded, days=days
        )
        if reconstructed != events:
            raise ValueError("Cohort features or candidate window do not match admitted witnesses")
        eligible = tuple(feature for feature in reconstructed.windows if feature is not None)
        wanted = tuple(feature for feature in eligible if feature.value >= ACTIVITY_RULE.threshold)
        count = len(events.windows)
        missing = count - len(eligible)
        nonqualifying = len(eligible) - len(wanted)
        recorded = events.recorded
        benchmark = _path_arm(eligible, marks, horizon, recorded=recorded)
    else:
        # Explicit subsets support research fixtures. Observed events still need independent
        # source observations. A caller-selected subset cannot establish a date benchmark.
        count = len(events)
        if count > 1000 or len({event.end for event in events}) != count:
            raise ValueError("Unsupported event budget or duplicate study boundary")
        index = _feature_index(rows, asset)
        wanted = tuple(sorted(events, key=lambda event: event.end))
        for event in wanted:
            witnesses_are_synthetic = bool(event.revisions) and all(
                r.receipt.origin == "synthetic" for r in event.revisions
            )
            witness_index = (
                _feature_index(event.revisions, asset)
                if not index and witnesses_are_synthetic
                else index
            )
            if (
                _candidate_feature(witness_index, asset, event.end, cutoff) != event
                or event.value < ACTIVITY_RULE.threshold
            ):
                raise ValueError("Event feature does not match complete eligible witnesses")

    arm = _path_arm(wanted, marks, horizon, recorded=recorded)
    return Study(
        arm.outcomes,
        arm.nonoverlapping,
        arm.missing_entry,
        arm.incomplete,
        arm.censored,
        arm.incompatible,
        arm.exploratory_mean,
        horizon,
        count,
        missing,
        nonqualifying,
        len(wanted),
        benchmark,
        "Recorded feature eligibility · descriptive forward paths"
        if recorded
        else "Retrospective descriptive research",
    )
