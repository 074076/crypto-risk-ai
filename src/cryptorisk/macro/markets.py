"""Exact return alignment and dependence-aware descriptive event research."""

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, localcontext
from zoneinfo import ZoneInfo

from cryptorisk.macro.events import Event, snapshot_view
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, Metric, midnight, utc

HORIZONS = (1, 7, 30, 90)
WINDOWS = (30, 90, 180, 365)
MIN_EVENT_BENCHMARK = 12


@dataclass(frozen=True)
class Instrument:
    identity: str
    asset: str
    currency: str
    market: str
    kind: str
    return_basis: str
    source: str
    permission: str

    def __post_init__(self):
        if not all(
            (
                self.identity,
                self.asset,
                self.currency,
                self.market,
                self.kind,
                self.return_basis,
                self.source,
                self.permission,
            )
        ):
            raise ValueError("Unverified market instrument")


@dataclass(frozen=True)
class Mark:
    instrument: Instrument
    close: datetime
    value: Decimal
    available: datetime
    witness: str
    synthetic: bool = False

    def __post_init__(self):
        if (
            utc(self.close) > utc(self.available)
            or type(self.value) is not Decimal
            or not self.value.is_finite()
            or not self.witness
            or self.value <= ZERO
            and self.instrument.kind != "spot commodity"
        ):
            raise ValueError("Invalid market price, clock or witness")


def crypto_marks(rows, asset, cutoff):
    from cryptorisk.onchain.contracts import PERMISSION
    from cryptorisk.onchain.sources import SPECS

    spec = SPECS.get(asset.lower())
    if spec is None or asset not in {"BTC", "ETH", "SOL"}:
        raise ValueError("Unapproved crypto asset")
    rows = tuple(rows)
    typed = tuple(
        r
        for r in rows
        if (r.metric == Metric.PRICE and r.visible(cutoff) and r.unit == f"USD/{asset}")
    )
    if not typed:
        return ()
    if len({r.scope for r in typed}) != 1 or any(
        r.asset.symbol != asset or r.end - r.start != DAY for r in typed
    ):
        raise ValueError("Incompatible crypto price scope")
    if any(
        (r.receipt.dataset, r.receipt.source, r.receipt.permission)
        != (spec.dataset, spec.url, PERMISSION)
        or r.receipt.origin == "synthetic"
        for r in typed
    ):
        raise ValueError("Only the previously approved observed crypto archive may join")
    first = typed[0]
    instrument = Instrument(
        first.receipt.dataset,
        asset,
        "USD",
        "continuous UTC",
        "crypto reference",
        "price",
        first.receipt.source,
        first.receipt.permission,
    )
    return tuple(Mark(instrument, r.end, r.value, r.available, r.revision) for r in typed)


def session_close(
    day: date, calendar: frozenset[date], *, timezone="America/New_York", close=time(16)
) -> datetime:
    """An explicit session calendar must include holidays and caller-selected early closes."""
    if day not in calendar:
        raise ValueError("Market has no admitted session that date")
    return utc(datetime.combine(day, close, ZoneInfo(timezone)))


def _market(marks, cutoff):
    points = {}
    scope = {(m.instrument, m.synthetic) for m in marks}
    if len(scope) > 1:
        raise ValueError("Mixed market scopes or synthetic observations")
    for m in marks:
        if m.available <= utc(cutoff):
            if m.close in points:
                raise ValueError("Duplicate or conflicting price marks")
            points[m.close] = m
    return points


@dataclass(frozen=True)
class Returns:
    pairs: tuple[tuple[Decimal, Decimal], ...]
    windows: tuple[tuple[datetime, datetime], ...]
    missing: int
    revisions: tuple[tuple[str, ...], ...]


def aligned_returns(left, right, closes, cutoff) -> Returns:
    closes = tuple(utc(c) for c in closes)
    if len(closes) > 367 or any(a >= b for a, b in zip(closes, closes[1:], strict=False)):
        raise ValueError("Explicit chronological template required")
    a, b = (_market(rows, cutoff) for rows in (left, right))
    if a and b:
        x, y = next(iter(a.values())), next(iter(b.values()))
        if (
            x.instrument.currency != y.instrument.currency
            or x.instrument.return_basis != y.instrument.return_basis
            or x.synthetic != y.synthetic
        ):
            raise ValueError("Different currencies, return bases or provenance")
    values, windows, witnesses = [], [], []
    missing = 0
    for start, end in zip(closes, closes[1:], strict=False):
        if start not in a or start not in b or end not in a or end not in b:
            missing += 1
            continue
        items = (a[start], a[end], b[start], b[end])
        if any(m.value <= ZERO for m in items):
            missing += 1
            continue
        with localcontext() as ctx:
            ctx.prec = 48
            values.append(
                (a[end].value / a[start].value - ONE, b[end].value / b[start].value - ONE)
            )
        windows.append((start, end))
        witnesses.append(tuple(m.witness for m in items))
    return Returns(tuple(values), tuple(windows), missing, tuple(witnesses))


def _ranks(values):
    ranks = [ZERO] * len(values)
    ordered = sorted(range(len(values)), key=lambda i: values[i])
    i = 0
    while i < len(values):
        k = i + 1
        while k < len(values) and values[ordered[k]] == values[ordered[i]]:
            k += 1
        rank = Decimal(i + 1 + k) / 2
        for j in ordered[i:k]:
            ranks[j] = rank
        i = k
    return ranks


@dataclass(frozen=True)
class Association:
    count: int
    pearson: Decimal
    spearman: Decimal
    slope: Decimal
    intercept: Decimal
    residual_sse: Decimal


def association(pairs, *, reference=False) -> Association:
    pairs = tuple(pairs)
    n = len(pairs)
    if not (3 if reference else 30) <= n <= 365 or any(
        type(v) is not Decimal or not v.is_finite() for p in pairs for v in p
    ):
        raise ValueError("An adequate bounded finite return sample is required")

    def centered(a, b):
        ma, mb = sum(a, ZERO) / n, sum(b, ZERO) / n
        x, y = ([v - m for v in vs] for vs, m in ((a, ma), (b, mb)))
        xx, yy = sum((v * v for v in x), ZERO), sum((v * v for v in y), ZERO)
        if not xx or not yy:
            raise ValueError("Constant sample prevents correlation or regression")
        xy = sum((u * v for u, v in zip(x, y, strict=True)), ZERO)
        return xy / (xx * yy).sqrt(), xy / xx, ma, mb

    with localcontext() as ctx:
        ctx.prec = 48
        rx, ry = zip(*pairs, strict=True)
        rho, slope, mx, my = centered(rx, ry)
        rank, _, _, _ = centered(_ranks(rx), _ranks(ry))
        intercept = my - slope * mx
        error = sum(((y - intercept - slope * x) ** 2 for x, y in pairs), ZERO)
        return Association(n, rho, rank, slope, intercept, error)


def rolling_association(returns: Returns, window: int, *, lag=0):
    """Describe rolling returns without bridging an excluded interior window."""
    if window not in WINDOWS or type(lag) is not int or abs(lag) > 5:
        raise ValueError("Window or lag is outside the bounded research scope")
    pairs, slots = returns.pairs, returns.windows
    result = []
    for i in range(max(0, -lag), len(pairs) - max(0, lag) - window + 1):
        used = slots[min(i, i + lag) : max(i, i + lag) + window]
        if any(a[1] != b[0] for a, b in zip(used, used[1:], strict=False)):
            continue
        selected = tuple((pairs[j][0], pairs[j + lag][1]) for j in range(i, i + window))
        try:
            stat = association(selected)
        except ValueError:
            continue
        result.append((used[-1][1], stat))
    return tuple(result)


@dataclass(frozen=True)
class Regression:
    count: int
    intercept: Decimal
    slopes: tuple[Decimal, ...]
    residual_sse: Decimal


def multivariate(predictors, outcomes) -> Regression:
    """Descriptive OLS with a conservative scaled-pivot collinearity gate."""
    xs, ys = tuple(tuple(row) for row in predictors), tuple(outcomes)
    if not 30 <= len(xs) == len(ys) <= 365 or not 1 <= len(xs[0]) <= 4:
        raise ValueError("Require 30–365 complete rows and at most four predictors")
    width = len(xs[0])
    if any(len(row) != width for row in xs) or any(
        type(value) is not Decimal or not value.is_finite()
        for value in (*ys, *(x for row in xs for x in row))
    ):
        raise ValueError("Ragged or nonfinite regression data")
    with localcontext() as ctx:
        ctx.prec = 48
        columns = tuple(zip(*xs, strict=True))
        means = [sum(c, ZERO) / len(ys) for c in columns]
        ybar = sum(ys, ZERO) / len(ys)
        center = [[v - mean for v in c] for c, mean in zip(columns, means, strict=True)]
        scales = [sum((v * v for v in c), ZERO).sqrt() for c in center]
        if not all(scales) or len(set(ys)) == 1:
            raise ValueError("Constant variable")
        unit = [[v / s for v in c] for c, s in zip(center, scales, strict=True)]
        y = [v - ybar for v in ys]

        def dot(a, b):
            return sum((x * z for x, z in zip(a, b, strict=True)), ZERO)

        matrix = [[*(dot(c, d) for d in unit), dot(c, y)] for c in unit]
        for i in range(width):
            pivot = max(range(i, width), key=lambda j: abs(matrix[j][i]))
            matrix[i], matrix[pivot] = matrix[pivot], matrix[i]
            step = matrix[i][i]
            if abs(step) < Decimal("1e-10"):
                raise ValueError("Singular or nearly collinear predictors")
            matrix[i] = [v / step for v in matrix[i]]
            for j in range(width):
                if j != i:
                    factor = matrix[j][i]
                    matrix[j] = [a - factor * b for a, b in zip(matrix[j], matrix[i], strict=True)]
        slopes = tuple(row[-1] / scale for row, scale in zip(matrix, scales, strict=True))
        intercept = ybar - dot(means, slopes)
        error = sum(
            (
                (observed - intercept - dot(row, slopes)) ** 2
                for row, observed in zip(xs, ys, strict=True)
            ),
            ZERO,
        )
        return Regression(len(ys), intercept, slopes, error)


def performance_difference(observed: Decimal, benchmark: Decimal):
    if min(observed, benchmark) <= -ONE:
        raise ValueError("Performance requires positive terminal wealth")
    with localcontext() as ctx:
        ctx.prec = 48
        return observed - benchmark, (ONE + observed) / (ONE + benchmark) - ONE


@dataclass(frozen=True)
class ReactionPath:
    start: datetime
    end: datetime
    result: Decimal
    witnesses: tuple[str, ...]


@dataclass(frozen=True)
class Reaction:
    event: Event
    mode: str
    horizon: int
    outcome: ReactionPath | None
    benchmark: tuple[ReactionPath, ...]
    eligible_mean: Decimal | None
    excess: Decimal | None
    relative: Decimal | None
    candidates: int
    excluded: tuple[tuple[str, int], ...]
    warnings: tuple[str, ...]
    pre_event: ReactionPath | None


def event_reaction(
    event: Event,
    marks,
    cutoff: datetime,
    *,
    horizon: int,
    confounds=(),
    recorded=False,
    snapshots=(),
    permitted=True,
):
    """Daily UTC reaction from the first close strictly beyond the decision boundary."""
    if (
        not permitted
        or horizon not in HORIZONS
        or not event.verified
        or event.receipt.acquired > utc(cutoff)
    ):
        raise ValueError("Verified event and supported horizon required")
    cutoff = utc(cutoff)
    if event.receipt.origin != "fixture":
        admitted = snapshot_view(snapshots, cutoff, permitted=permitted)
        if event not in admitted:
            raise ValueError("Event is not witnessed by the eligible primary-source snapshot")
        confounds = admitted
    points = _market(marks, cutoff)
    if points:
        scope = next(iter(points.values()))
        if (
            scope.synthetic != (event.receipt.origin == "fixture")
            or scope.instrument.market != "continuous UTC"
            or scope.instrument.currency != "USD"
            or scope.instrument.return_basis != "price"
            or any(stamp != midnight(stamp.date()) for stamp in points)
        ):
            raise ValueError("Reaction requires compatible daily UTC USD close histories")
    research_boundary = (
        max(event.public_boundary, event.receipt.acquired) if recorded else event.public_boundary
    )
    entry = midnight(research_boundary.date() + DAY)
    ending = entry + horizon * DAY
    if recorded and entry > cutoff:
        points = {}

    def path(start, stop):
        days = (stop - start) // DAY + 1
        sequence = tuple(points.get(start + i * DAY) for i in range(days))
        if any(m is None or m.value <= ZERO for m in sequence):
            return None
        with localcontext() as ctx:
            ctx.prec = 48
            return ReactionPath(
                start,
                stop,
                sequence[-1].value / sequence[0].value - ONE,
                tuple(m.witness for m in sequence),
            )

    valid_confounds = [
        e
        for e in confounds
        if e.verified
        and e.receipt.acquired <= cutoff
        and e.root != event.root
        and (e.receipt.origin == "fixture") == (event.receipt.origin == "fixture")
    ]
    confounding = {e.identity: e.public_boundary for e in valid_confounds}
    benchmark = []
    counts = {
        "window touches event or pre-period": 0,
        "confounded date": 0,
        "overlaps benchmark": 0,
        "incomplete path": 0,
    }
    pre = midnight(event.public_boundary.date() - DAY)
    # Compare the same UTC weekday over the preceding 52 weeks. Exclude periods
    # touching the conservative pre-event boundary and greedily avoid overlap.
    for i in range(1, 53):
        start = entry - i * 7 * DAY
        stop = start + horizon * DAY
        if stop >= pre:
            counts["window touches event or pre-period"] += 1
        elif any(start <= point <= stop for point in confounding.values()):
            counts["confounded date"] += 1
        elif benchmark and stop > benchmark[-1].start:
            counts["overlaps benchmark"] += 1
        elif (sample := path(start, stop)) is None:
            counts["incomplete path"] += 1
        else:
            benchmark.append(sample)
    outcome = path(entry, ending)
    warnings = []
    if event.announced_at is None:
        warnings.append("Official action date only. No verified intraday announcement time.")
    if any(pre <= t <= ending for t in confounding.values()):
        warnings.append("Another admitted event intersects the study. Attribution is unresolved.")
    if outcome is None:
        warnings.append("Missing or censored event price path.")
    if len(benchmark) < MIN_EVENT_BENCHMARK:
        warnings.append("Fewer than 12 complete nonoverlapping benchmark windows.")
    with localcontext() as ctx:
        ctx.prec = 48
        mean = (
            sum((x.result for x in benchmark), ZERO) / len(benchmark)
            if len(benchmark) >= MIN_EVENT_BENCHMARK
            else None
        )
        excess, relative = (
            performance_difference(outcome.result, mean)
            if outcome is not None and mean is not None
            else (None, None)
        )
    return Reaction(
        event,
        "Recorded receipt sensitivity" if recorded else "Retrospective action-window",
        horizon,
        outcome,
        tuple(reversed(benchmark)),
        mean,
        excess,
        relative,
        52,
        tuple(counts.items()),
        tuple(warnings),
        path(pre - horizon * DAY, pre),
    )
