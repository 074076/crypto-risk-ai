"""Compatible archive revisions, feature construction, and descriptive hypotheses."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from cryptorisk.onchain import VERSION
from cryptorisk.onchain.contracts import (
    DAY,
    ONE,
    STABLES,
    ZERO,
    Asset,
    Metric,
    Observation,
    decimal,
    revision,
    utc,
)
from cryptorisk.onchain.sources import SPECS, Archive

MAX_ARCHIVES = 14
MAX_OBSERVATIONS = 150_000
LOOKBACK = 7


@dataclass(frozen=True)
class ResearchCollection:
    archives: tuple[Archive, ...] = ()

    def add(self, archive: Archive, *, permitted: bool):
        if not permitted or archive.spec != SPECS.get(archive.spec.code):
            raise ValueError("Local research permission required")
        if any(
            a.spec == archive.spec
            and a.receipt.fingerprint == archive.receipt.fingerprint
            and a.receipt.origin == archive.receipt.origin
            for a in self.archives
        ):
            return self
        archives = (*self.archives, archive)
        if len(archives) > MAX_ARCHIVES or sum(len(a.rows) for a in archives) > MAX_OBSERVATIONS:
            raise ValueError(
                "Collection budget exceeded. Clear the session collection before reloading."
            )
        return ResearchCollection(archives)

    def view(self, code: str, cutoff: datetime, *, permitted: bool) -> tuple[Observation, ...]:
        if not permitted or code not in SPECS:
            return ()
        cutoff = utc(cutoff)
        return latest_rows(
            (
                r
                for a in self.archives
                if a.spec.code == code and a.receipt.acquired <= cutoff
                for r in a.rows
            ),
            cutoff,
        )


def latest_rows(rows, cutoff: datetime) -> tuple[Observation, ...]:
    cutoff = utc(cutoff)
    revisions: dict[tuple, Observation] = {}
    for row in sorted(rows, key=lambda r: (r.available, r.revision)):
        if not row.visible(cutoff):
            continue
        key = row.asset, row.metric, row.start, row.end
        old = revisions.get(key)
        if old is None:
            revisions[key] = row
        elif old.scope != row.scope:
            raise ValueError("Incompatible source, method, finality or origin revisions")
        elif row.available == old.available and (
            row.value,
            row.published,
            row.source_completion,
        ) != (old.value, old.published, old.source_completion):
            raise ValueError("Conflicting same-time revisions")
        elif row.available > old.available and (
            row.value,
            row.published,
            row.source_completion,
        ) != (old.value, old.published, old.source_completion):
            revisions[key] = row
    return tuple(sorted(revisions.values(), key=lambda r: (r.end, r.metric)))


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
    selected = latest_rows((r for r in rows if r.metric == spec.metric and r.end <= end), asof)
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
    marks = latest_rows((r for r in rows if r.metric == Metric.PRICE), cutoff)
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
class Study:
    outcomes: tuple[Episode, ...]
    nonoverlapping: int
    missing_entry: int
    incomplete: int
    censored: int
    incompatible: int
    horizon: int
    exploratory_mean: Decimal | None
    scope: str = "retrospective descriptive research"


def event_study(
    events: tuple[Feature, ...],
    prices: tuple[Observation, ...],
    asset: Asset,
    cutoff: datetime,
    *,
    horizon: int,
) -> Study:
    """Next-day-boundary study with a prescribed exit and no filled observations."""
    from cryptorisk.behaviour.study import HORIZONS, MIN_EVENTS, designated_entry

    if horizon not in HORIZONS or len(events) > 1000:
        raise ValueError("Unsupported event budget or study horizon")
    cutoff = utc(cutoff)
    marks = compatible_marks(prices, asset, cutoff)
    end = max(marks, default=None)
    mark_scope = next(iter(marks.values())).receipt if marks else None
    outcomes = []
    excluded = [0, 0, 0, 0]
    seen = set()
    for event in sorted(events, key=lambda e: e.end):
        if event.end in seen:
            raise ValueError("Multiple events share the same study boundary")
        seen.add(event.end)
        if (
            event.asset != asset
            or event.available > cutoff
            or not event.revisions
            or event.available != max(r.available for r in event.revisions)
            or any(
                not r.visible(cutoff)
                or r.asset != asset
                or r.end > event.end
                or mark_scope
                and (
                    (r.receipt.origin == "synthetic") != (mark_scope.origin == "synthetic")
                    or (r.receipt.source, r.receipt.dataset, r.receipt.permission)
                    != (mark_scope.source, mark_scope.dataset, mark_scope.permission)
                )
                for r in event.revisions
            )
        ):
            excluded[3] += 1
            continue
        # Backfilled chain metrics have no historical publication clock. This is an
        # explicit next-day sensitivity, not a historically executable position.
        boundary = max(
            event.end,
            *(r.published or max(r.end, r.source_completion or r.end) for r in event.revisions),
        )
        entry = designated_entry(boundary)
        exit_at = entry + horizon * DAY
        if end is None or exit_at > end:
            excluded[2] += 1
            continue
        if entry not in marks:
            excluded[0] += 1
            continue
        path = _window(marks, exit_at, horizon + 1)
        if path is None:
            excluded[1] += 1
            continue
        with localcontext() as ctx:
            ctx.prec = 64
            peak = path[0].value
            draw = ZERO
            for point in path:
                peak = max(peak, point.value)
                draw = max(draw, ONE - point.value / peak)
            increments = tuple(
                b.value / a.value - ONE for a, b in zip(path, path[1:], strict=False)
            )
            mean = sum(increments, ZERO) / len(increments)
            volatility = (
                sum(((x - mean) ** 2 for x in increments), ZERO) / (len(increments) - 1) * 365
            ).sqrt()
            outcomes.append(
                Episode(
                    entry,
                    exit_at,
                    path[-1].value / path[0].value - ONE,
                    draw,
                    volatility,
                    event,
                    path,
                )
            )
    nonoverlap = 0
    latest = None
    for outcome in outcomes:
        if latest is None or outcome.entry >= latest:
            nonoverlap += 1
            latest = outcome.exit
    avg = (
        sum((x.result for x in outcomes), ZERO) / len(outcomes)
        if len(outcomes) >= MIN_EVENTS
        else None
    )
    return Study(tuple(outcomes), nonoverlap, *excluded, horizon, avg)


def cohort_from_activity(
    rows, asset: Asset, end: datetime, cutoff: datetime
) -> tuple[Feature, ...]:
    """Predeclared 10% rise in the weekly mean transaction count, one year maximum."""
    rows = tuple(rows)
    rule = HYPOTHESES["Network activity expansion"].requirements[0]
    tx_rows = [o for o in rows if o.metric == Metric.TRANSACTIONS]
    if any(o.asset != asset for o in tx_rows):
        raise ValueError("Historical cohort requires one asset")
    if len({o.scope for o in tx_rows}) > 1:
        raise ValueError("Historical cohort requires a single methodology")
    by_day = {r.end: r for r in latest_rows(tx_rows, cutoff)}
    events = []
    for i in range(364, -1, -1):
        day = end - timedelta(days=i)
        witnesses = _window(by_day, day, LOOKBACK * 2)
        if witnesses is None:
            continue
        before = sum((r.value for r in witnesses[:LOOKBACK]), ZERO)
        after = sum((r.value for r in witnesses[LOOKBACK:]), ZERO)
        if before and after / before - ONE >= rule.threshold:
            feature = construct(witnesses, asset, rule, day, cutoff)
            if feature is not None:
                events.append(feature)
    return tuple(events)
