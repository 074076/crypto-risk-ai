"""Unit-aware macroeconomic calculations and auditable descriptive evidence."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext

from cryptorisk.macro.contracts import BILLION, Basis, Book, Frequency, Observation, dated_boundary
from cryptorisk.macro.registry import ALFRED_URL, SERIES
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, decimal, revision, utc

HUNDRED = Decimal(100)


def proportional(current, prior) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 48
        current, prior = decimal(current), decimal(prior)
        if not prior:
            raise ValueError("Positive denominator required for proportional change")
        return current / prior - ONE


def annualize(change, periods: int) -> Decimal:
    if type(periods) is not int or periods not in {4, 12}:
        raise ValueError("Use four quarters or twelve months")
    change = decimal(change, signed=True)
    if change <= -ONE:
        raise ValueError("Cannot compound a nonpositive growth factor")
    with localcontext() as ctx:
        ctx.prec = 64
        return (ONE + change) ** periods - ONE


def basis_points(pp) -> Decimal:
    return decimal(pp, signed=True) * HUNDRED


def midpoint(lower, upper) -> Decimal:
    lower, upper = decimal(lower, signed=True), decimal(upper, signed=True)
    if lower > upper:
        raise ValueError("Policy target interval is inverted")
    return (lower + upper) / 2


def fisher(nominal_percent, inflation_percent) -> tuple[Decimal, Decimal]:
    nominal = decimal(nominal_percent, signed=True) / HUNDRED
    inflation = decimal(inflation_percent, signed=True) / HUNDRED
    if min(nominal, inflation) <= -ONE:
        raise ValueError("Rates must exceed minus 100%")
    with localcontext() as ctx:
        ctx.prec = 48
        return (ONE + nominal) / (ONE + inflation) - ONE, nominal - inflation


def spread(long_percent, short_percent) -> tuple[Decimal, Decimal]:
    diff = decimal(long_percent, signed=True) - decimal(short_percent, signed=True)
    return diff, basis_points(diff)


def _aligned(rows, keys) -> tuple[Observation, ...]:
    by_key = {row.spec.key: row for row in rows}
    if set(by_key) != set(keys) or len(by_key) != len(rows):
        raise ValueError("Expected an exact identified instrument set")
    if (
        len({r.day for r in rows}) != 1
        or any(r.value is None for r in rows)
        or len({r.receipt.origin == "fixture" for r in rows}) != 1
    ):
        raise ValueError("Incompatible dates, missing values or mixed synthetic provenance")
    return tuple(by_key[k] for k in keys)


def fed_midpoint(lower: Observation, upper: Observation):
    one, two = _aligned((lower, upper), ("DFEDTARL", "DFEDTARU"))
    if any(r.spec.family != "fed target" or r.spec.unit != "percent" for r in (one, two)):
        raise ValueError("Incompatible policy instruments")
    return midpoint(one.value, two.value)


def treasury_spread(long: Observation, short: Observation):
    one, two = _aligned((long, short), ("DGS10", short.spec.key))
    if short.spec.key not in {"DGS2", "DGS3MO"} or any(
        r.spec.family != "nominal Treasury" or r.spec.unit != "percent" for r in (one, two)
    ):
        raise ValueError("Incompatible Treasury tenors")
    return spread(one.value, two.value)


def liquidity_proxy(total: Observation, treasury: Observation, repo: Observation):
    rows = _aligned((total, treasury, repo), ("WALCL", "WDTGAL", "RRPONTSYD"))
    if rows[0].day.weekday() != 2 or any(
        r.spec.family != "USD stock"
        or r.spec.currency != "USD"
        or r.spec.unit != "nominal currency"
        or r.value < ZERO
        for r in rows
    ):
        raise ValueError("The research proxy requires aligned Wednesday USD balances")
    with localcontext() as ctx:
        ctx.prec = 64
        return rows[0].value - rows[1].value - rows[2].value


@dataclass(frozen=True)
class FxFix:
    base: str
    quote: str
    rate: Decimal
    measured: datetime
    available: datetime
    source: str
    witness: str

    def __post_init__(self):
        if (
            len(self.base) != 3
            or len(self.quote) != 3
            or self.base == self.quote
            or decimal(self.rate) <= ZERO
            or utc(self.measured) > utc(self.available)
            or not self.source
            or not self.witness
        ):
            raise ValueError("Invalid historical FX quote")


def convert(amount, base, quote, fix: FxFix, timestamp: datetime, cutoff: datetime):
    timestamp, cutoff = utc(timestamp), utc(cutoff)
    if (
        (base, quote) != (fix.base, fix.quote)
        or fix.measured > timestamp
        or fix.available > cutoff
        or timestamp > cutoff
        or timestamp - fix.measured > DAY
    ):
        raise ValueError("Incompatible or stale historical FX quote")
    with localcontext() as ctx:
        ctx.prec = 64
        return decimal(amount, signed=True) * fix.rate


def monetary_total(rows, target, fixes, timestamp, cutoff):
    if (
        not rows
        or len({r.spec.country for r in rows}) != len(rows)
        or len({(r.day, r.spec.family, r.spec.frequency, r.spec.seasonality) for r in rows}) != 1
        or len({r.receipt.origin == "fixture" for r in rows}) != 1
        or any(
            not r.spec.family
            or r.spec.unit != "nominal currency"
            or r.value is None
            or r.available > utc(cutoff)
            for r in rows
        )
    ):
        raise ValueError("Compatible monetary definitions, periods and receipts required")
    with localcontext() as ctx:
        ctx.prec = 64
        value = ZERO
        for r in rows:
            if r.spec.currency == target:
                value += r.value
            elif (fix := fixes.get(r.spec.currency)) is not None:
                value += convert(r.value, r.spec.currency, target, fix, timestamp, cutoff)
            else:
                raise ValueError("Missing dated FX")
        return value


@dataclass(frozen=True)
class Release:
    actual: Observation
    scheduled: datetime | None
    previous: Observation | None = None
    revised_previous: Observation | None = None
    consensus: Decimal | None = None
    consensus_receipt: datetime | None = None
    consensus_source: str | None = None
    first_release_verified: bool = False

    def __post_init__(self):
        if self.scheduled is not None:
            utc(self.scheduled)
        if any(
            x is not None
            and (
                x.spec != self.actual.spec
                or x.day >= self.actual.day
                or (x.receipt.origin == "fixture") != (self.actual.receipt.origin == "fixture")
            )
            for x in (self.previous, self.revised_previous)
        ):
            raise ValueError("Incompatible previous release")
        anchor = self.actual.public_at
        if self.previous is not None and anchor is None and self.actual.receipt.origin != "fixture":
            raise ValueError("Observed previous-release comparisons require a verified publication")
        if self.previous is not None and anchor is not None:
            previous_public = self.previous.public_at
            if (previous_public is None and self.previous.receipt.origin != "fixture") or (
                previous_public is not None
                and (
                    previous_public >= anchor
                    or self.previous.vintage_end not in (None, date.max)
                    and anchor
                    >= dated_boundary(self.previous.vintage_end + DAY, self.previous.spec.timezone)
                )
            ):
                raise ValueError("Previous value was not eligible immediately before this release")
        if self.revised_previous is not None and (
            anchor is None or self.revised_previous.public_at != anchor
        ):
            raise ValueError("A revised previous value must be witnessed at this release")
        if (self.consensus is None) != (self.consensus_receipt is None):
            raise ValueError("Consensus requires provenance")
        if self.consensus is not None and (
            self.actual.published is None
            or utc(self.consensus_receipt) >= self.actual.published
            or not self.consensus_source
            or not self.first_release_verified
        ):
            raise ValueError("Consensus requires a pre-release witness and verified original value")

    @property
    def surprise(self):
        if self.consensus is None or self.actual.value is None:
            return None
        return self.actual.value - decimal(self.consensus, signed=True)

    @property
    def previous_change(self):
        if self.previous is None or self.previous.value is None or self.actual.value is None:
            return None
        return self.actual.value - self.previous.value


def sahm_reference(monthly: tuple[Observation, ...], cutoff: datetime):
    """Real-time-style calculation only from a complete eligible vintage panel."""
    if (
        len(monthly) != 15
        or len({(r.spec, r.receipt.origin == "fixture") for r in monthly}) != 1
        or any(
            r.spec.key != "UNRATE"
            or r.spec.frequency != Frequency.MONTHLY
            or r.spec.unit != "percent"
            or r.value is None
            or r.public_at is None
            or r.public_at > utc(cutoff)
            for r in monthly
        )
    ):
        raise ValueError(
            "15 consecutive compatible unemployment observations with public vintage evidence required"
        )
    ordered = tuple(sorted(monthly, key=lambda r: r.day))
    if any(a.period[1] != b.day for a, b in zip(ordered, ordered[1:], strict=False)):
        raise ValueError("Missing unemployment month")
    with localcontext() as ctx:
        ctx.prec = 48
        means = [sum((r.value for r in ordered[i : i + 3]), ZERO) / 3 for i in range(13)]
        return means[-1] - min(means[:-1])


@dataclass(frozen=True)
class Feature:
    name: str
    value: Decimal
    unit: str
    day: date
    available: datetime
    witnesses: tuple[Observation, ...]

    @property
    def identity(self):
        return revision(
            "macro-feature-v1",
            self.name,
            self.value,
            self.unit,
            self.day,
            self.available,
            *(r.identity for r in self.witnesses),
        )


def _feature(name, value, unit, rows):
    if len({r.receipt.origin == "fixture" for r in rows}) > 1:
        raise ValueError("Synthetic and observed witnesses cannot be mixed")
    return Feature(
        name, value, unit, max(r.day for r in rows), max(r.available for r in rows), tuple(rows)
    )


@dataclass(frozen=True)
class Rule:
    name: str
    feature: str
    threshold: Decimal
    direction: int
    alternatives: str
    optional: tuple[str, ...] = ()
    availability: str = "Implemented"


RULES = (
    Rule(
        "Fed tightening",
        "Fed midpoint change",
        ZERO,
        1,
        "An observed range move can differ from effective rates and does not establish a cycle.",
        ("Fed target range midpoint",),
    ),
    Rule(
        "Fed easing",
        "Fed midpoint change",
        ZERO,
        -1,
        "Cuts may coincide with weakness or changes in policy framework.",
        ("Fed target range midpoint",),
    ),
    Rule(
        "US liquidity proxy expansion",
        "US liquidity proxy change",
        ZERO,
        1,
        "Treasury cash management and repo substitutions.",
    ),
    Rule(
        "US liquidity proxy contraction",
        "US liquidity proxy change",
        ZERO,
        -1,
        "Window effects and collateral demand.",
    ),
    Rule(
        "Inflation acceleration",
        "US CPI inflation acceleration",
        ZERO,
        1,
        "Base effects and seasonal revisions.",
    ),
    Rule(
        "Disinflation",
        "US CPI inflation acceleration",
        ZERO,
        -1,
        "Base effects. Price levels may still be rising.",
    ),
    Rule(
        "Real GDP expansion",
        "US real GDP quarterly growth",
        ZERO,
        1,
        "Composition, inventory changes and subsequent revisions.",
    ),
    Rule(
        "Real GDP deterioration",
        "US real GDP quarterly growth",
        ZERO,
        -1,
        "Inventories, fiscal timing and subsequent revisions.",
    ),
    Rule(
        "Labor market weakening",
        "US unemployment rate change",
        Decimal("0.2"),
        1,
        "Participation, sampling and revisions.",
    ),
    Rule("US curve inversion", "US 10Y–2Y", ZERO, -1, "Term premia and expected policy paths."),
    Rule(
        "US real yield increase",
        "US 10Y real yield 7-day change",
        ZERO,
        1,
        "Inflation-indexed yield changes can reflect real-rate expectations, liquidity and risk premia.",
        ("US 10Y inflation-indexed yield",),
    ),
    Rule(
        "Credit stress",
        "Credit spread change",
        Decimal("0.25"),
        1,
        "Composition and liquidity effects. A matched credit yield history is required.",
        availability="Reference only",
    ),
    Rule(
        "Broad dollar strength",
        "Broad dollar move",
        ZERO,
        1,
        "Trade weights and large bilateral moves.",
    ),
    Rule("WTI pressure", "WTI spot move", ZERO, 1, "Demand and supply effects differ."),
    Rule(
        "Nominal US output expansion",
        "US nominal GDP annual growth",
        ZERO,
        1,
        "Inflation, valuation and revisions can raise nominal output without real expansion.",
    ),
    Rule(
        "Nominal Japanese output expansion",
        "Japan nominal GDP annual growth",
        ZERO,
        1,
        "Domestic price changes and revisions are separate from real output growth.",
    ),
    Rule(
        "Nominal Indian output expansion",
        "India nominal GDP annual growth",
        ZERO,
        1,
        "Domestic price changes and revisions are separate from real output growth.",
    ),
    Rule(
        "Nominal US receipt expansion",
        "US historical receipt growth",
        ZERO,
        1,
        "Tax rules, timing, inflation and changing income composition.",
    ),
    Rule(
        "Cross-asset risk-off",
        "Cross-asset risk-off evidence",
        ZERO,
        1,
        "Common shocks and sample selection. Requires eligible traditional-market and crypto inputs.",
        availability="Unavailable",
    ),
    Rule(
        "Regulatory uncertainty",
        "Verified proposal awaiting outcome",
        ZERO,
        1,
        "The admitted samples do not establish complete legal status or measure uncertainty.",
        availability="Unavailable",
    ),
)


@dataclass(frozen=True)
class Evidence:
    rule: Rule
    state: str
    witness: Feature | None
    missing: tuple[str, ...] = ()
    corroborating: tuple[Feature, ...] = ()


MAX_AGE = {
    Frequency.DAILY: 7,
    Frequency.WEEKLY: 21,
    Frequency.MONTHLY: 65,
    Frequency.QUARTERLY: 150,
    Frequency.ANNUAL: 760,
}


SERIES_MAX_AGE = {
    "DFEDTARL": 7,
    "DFEDTARU": 7,
    "EFFR": 5,
    "WALCL": 14,
    "WDTGAL": 14,
    "CPIAUCSL": 55,
    "CPILFESL": 55,
    "PCEPI": 65,
    "PAYEMS": 55,
    "UNRATE": 55,
    "GDPC1": 135,
}


def observation_fresh(row: Observation, cutoff: datetime) -> bool:
    return (utc(cutoff).date() - row.period[1]).days <= SERIES_MAX_AGE.get(
        row.spec.key, MAX_AGE[row.spec.frequency]
    )


def feature_fresh(feature: Feature, cutoff: datetime) -> bool:
    latest = [row for row in feature.witnesses if row.day == feature.day]
    return bool(latest) and all(observation_fresh(row, cutoff) for row in latest)


def evaluate(
    rule: Rule,
    facts: tuple[Feature, ...],
    *,
    book: Book | None = None,
    cutoff: datetime | None = None,
    basis: Basis = Basis.LATEST,
    permitted: bool = True,
) -> Evidence:
    if (
        book is not None
        and any(item.receipt.origin != "fixture" for item in book.snapshots)
        and rule not in RULES
    ):
        raise ValueError("Observed evidence requires a registered rule")
    if not permitted or rule.availability != "Implemented":
        return Evidence(
            rule, rule.availability if permitted else "Permission required", None, (rule.feature,)
        )
    names = {rule.feature, *rule.optional}
    candidates = tuple(f for f in facts if f.name in names)
    if len({f.name for f in candidates}) != len(candidates):
        raise ValueError("Ambiguous feature evidence")
    if book is not None:
        if cutoff is None:
            raise ValueError("An admitted book requires an explicit research cutoff")
        expected = derive_book(book, cutoff, basis, permitted=True)
    else:
        if any(w.receipt.origin != "fixture" for f in candidates for w in f.witnesses):
            raise ValueError("Observed evidence requires an admitted book and research cutoff")
        expected = ()
    checked = []
    for feature in candidates:
        if book is None:
            grouped = {}
            for row in feature.witnesses:
                grouped.setdefault(row.spec.key, []).append(row)
            expected = derive({k: tuple(rows) for k, rows in grouped.items()})
        if feature not in expected:
            raise ValueError("Feature does not match eligible reconstructed witnesses")
        checked.append(feature)
    found = next((f for f in checked if f.name == rule.feature), None)
    if found is None:
        return Evidence(rule, "Insufficient evidence", None, (rule.feature,))
    if cutoff is not None and not feature_fresh(found, cutoff):
        return Evidence(rule, "Historical evidence · stale at cutoff", found)
    movement = found.value * rule.direction
    if movement > ZERO and movement >= rule.threshold:
        state = "Supported"
    elif movement < ZERO:
        state = "Contradicted"
    else:
        state = "Mixed evidence"
    return Evidence(
        rule,
        state,
        found,
        corroborating=tuple(
            f
            for f in checked
            if f.name in rule.optional and (cutoff is None or feature_fresh(f, cutoff))
        ),
    )


def derive_book(book: Book, cutoff: datetime, basis: Basis, *, permitted: bool):
    views = {
        key: book.view(key, cutoff, basis, permitted=permitted).observations
        for key in {item.spec.key for item in book.snapshots}
    }
    return derive(views)


def derive(series: dict[str, tuple[Observation, ...]]) -> tuple[Feature, ...]:
    """Build exact-calendar features from a selected per-series panel."""
    facts = []
    points = {}
    homogeneous = {}
    for key, rows in series.items():
        if (
            any(
                r.spec != SERIES.get(key)
                or r.withdrawn
                or r.receipt.source
                not in ({r.spec.source, ALFRED_URL} if r.vintage else {r.spec.source})
                for r in rows
            )
            or len({(r.spec, r.receipt.origin == "fixture") for r in rows}) > 1
            or len({r.day for r in rows}) != len(rows)
        ):
            raise ValueError("Incompatible feature witnesses")
        points[key] = {r.day: r for r in rows}
        if rows:
            homogeneous[key] = max(rows, key=lambda r: r.day)

    def prior_for(row):
        return next((r for r in points[row.spec.key].values() if r.period[1] == row.day), None)

    def latest_pair(keys):
        shared = None
        for k in keys:
            dates = set(points.get(k, ()))
            shared = dates if shared is None else shared & dates
        return tuple(tuple(points[k][d] for k in keys) for d in sorted(shared or ()))

    for key, name in (
        ("GDPC1", "US real GDP quarterly growth"),
        ("WDI_GDP_USA", "US nominal GDP annual growth"),
        ("WDI_GDP_JPN", "Japan nominal GDP annual growth"),
        ("WDI_GDP_IND", "India nominal GDP annual growth"),
        ("OMB_FY17_RECEIPTS", "US historical receipt growth"),
        ("UNRATE", "US unemployment rate change"),
        ("PAYEMS", "US payroll employment change"),
        ("M2SL", "US M2 growth"),
    ):
        if (last := homogeneous.get(key)) is None or (before := prior_for(last)) is None:
            continue
        level = key not in {"UNRATE", "PAYEMS"}
        if level and min(last.value, before.value) <= ZERO:
            continue
        value = proportional(last.value, before.value) if level else last.value - before.value
        unit = "fraction" if level else "people" if key == "PAYEMS" else "percentage points"
        facts.append(_feature(name, value, unit, (before, last)))
        if key == "GDPC1":
            facts.append(
                _feature(
                    "US real GDP quarterly growth annualized",
                    annualize(value, 4),
                    "fraction",
                    (before, last),
                )
            )
    real_gdp = homogeneous.get("GDPC1")
    if real_gdp is not None:
        annual_base = points["GDPC1"].get(real_gdp.day.replace(year=real_gdp.day.year - 1))
        if annual_base is not None and min(real_gdp.value, annual_base.value) > ZERO:
            facts.append(
                _feature(
                    "US real GDP annual growth",
                    proportional(real_gdp.value, annual_base.value),
                    "fraction",
                    (annual_base, real_gdp),
                )
            )
    for key, label in (
        ("CPIAUCSL", "US CPI"),
        ("CPILFESL", "US core CPI"),
        ("PCEPI", "US PCE"),
        ("PCEPILFE", "US core PCE"),
    ):
        if (last := homogeneous.get(key)) is None:
            continue
        if (before := prior_for(last)) is not None:
            monthly = proportional(last.value, before.value)
            facts.extend(
                (
                    _feature(f"{label} monthly inflation", monthly, "fraction", (before, last)),
                    _feature(
                        f"{label} monthly inflation annualized",
                        annualize(monthly, 12),
                        "fraction",
                        (before, last),
                    ),
                )
            )
        base = points[key].get(last.day.replace(year=last.day.year - 1))
        if base is not None:
            yearly = proportional(last.value, base.value)
            facts.append(_feature(f"{label} annual inflation", yearly, "fraction", (base, last)))
            prior_base = (
                points[key].get(before.day.replace(year=before.day.year - 1)) if before else None
            )
            if prior_base is not None:
                facts.append(
                    _feature(
                        f"{label} inflation acceleration",
                        (yearly - proportional(before.value, prior_base.value)) * HUNDRED,
                        "percentage points",
                        (prior_base, base, before, last),
                    )
                )
    bounds = ("DFEDTARL", "DFEDTARU")
    targets = latest_pair(bounds)
    if targets:
        for earlier, later in reversed(tuple(zip(targets, targets[1:], strict=False))):
            if later[0].day - earlier[0].day == DAY:
                delta = fed_midpoint(*later) - fed_midpoint(*earlier)
                if delta != ZERO:
                    facts.append(
                        _feature(
                            "Last observed Fed midpoint change",
                            delta,
                            "percentage points",
                            (*earlier, *later),
                        )
                    )
                    break
        latest = targets[-1]
        if all(homogeneous[k].day == latest[0].day for k in bounds):
            value = fed_midpoint(*latest)
            facts.append(_feature("Fed target range midpoint", value, "percent", latest))
            if len(targets) > 1 and latest[0].day - targets[-2][0].day == DAY:
                previous = targets[-2]
                facts.append(
                    _feature(
                        "Fed midpoint change",
                        value - fed_midpoint(*previous),
                        "percentage points",
                        (*previous, *latest),
                    )
                )
    ecb = homogeneous.get("ECB_DFR")
    if ecb is not None:
        facts.append(
            _feature("ECB deposit facility change-date rate", ecb.value, "percent", (ecb,))
        )
        if pair := latest_pair((*bounds, "ECB_DFR")):
            lower, upper, deposit = pair[-1]
            facts.append(
                _feature(
                    "Fed midpoint minus ECB deposit rate on shared change date",
                    fed_midpoint(lower, upper) - deposit.value,
                    "percentage points",
                    pair[-1],
                )
            )
    effr = homogeneous.get("EFFR")
    if effr is not None:
        facts.append(_feature("Effective federal funds rate", effr.value, "percent", (effr,)))
        if pair := latest_pair((*bounds, "EFFR")):
            lower, upper, effective = pair[-1]
            facts.append(
                _feature(
                    "Fed midpoint minus effective rate",
                    fed_midpoint(lower, upper) - effective.value,
                    "percentage points",
                    pair[-1],
                )
            )
    for key, label in (
        ("DGS3MO", "US 3M nominal yield"),
        ("DGS2", "US 2Y nominal yield"),
        ("DGS10", "US 10Y nominal yield"),
        ("DFII10", "US 10Y inflation-indexed yield"),
    ):
        if (last := homogeneous.get(key)) is None:
            continue
        facts.append(_feature(label, last.value, "percent", (last,)))
        if (prior := points[key].get(last.day - 7 * DAY)) is not None:
            change_name = "US 10Y real yield" if key == "DFII10" else label
            facts.append(
                _feature(
                    f"{change_name} 7-day change",
                    last.value - prior.value,
                    "percentage points",
                    (prior, last),
                )
            )
    if pair := latest_pair(("DGS10", "DFII10")):
        nominal, real = pair[-1]
        facts.append(
            _feature(
                "US 10Y nominal minus real yield",
                nominal.value - real.value,
                "percentage points",
                pair[-1],
            )
        )
    for short, label in (("DGS2", "US 10Y–2Y"), ("DGS3MO", "US 10Y–3M")):
        pairs = latest_pair(("DGS10", short))
        if pairs:
            best = pairs[-1]
            spread_value = treasury_spread(*best)[0]
            facts.append(_feature(label, spread_value, "percentage points", best))
            earlier = {rows[0].day: rows for rows in pairs}
            if (prior := earlier.get(best[0].day - 7 * DAY)) is not None:
                facts.append(
                    _feature(
                        f"{label} 7-day spread change",
                        spread_value - treasury_spread(*prior)[0],
                        "percentage points",
                        (*prior, *best),
                    )
                )
    liquidity = latest_pair(("WALCL", "WDTGAL", "RRPONTSYD"))
    if liquidity:
        recent = liquidity[-1]
        value = liquidity_proxy(*recent)
        facts.append(_feature("Simplified US liquidity research proxy", value, "USD", recent))
        by_day = {rows[0].day: rows for rows in liquidity}
        for weeks, name in (
            (1, "US liquidity proxy change"),
            (4, "US liquidity proxy 4-week change"),
            (13, "US liquidity proxy 13-week change"),
        ):
            if (earlier := by_day.get(recent[0].day - weeks * 7 * DAY)) is not None:
                facts.append(
                    _feature(
                        name,
                        (value - liquidity_proxy(*earlier)) / BILLION,
                        "USD billions",
                        (*earlier, *recent),
                    )
                )
    for key, label in (("DTWEXBGS", "Broad dollar move"), ("DCOILWTICO", "WTI spot move")):
        rows = tuple(sorted(points.get(key, {}).values(), key=lambda r: r.day))
        if len(rows) >= 2 and rows[-1].day - rows[-2].day <= 4 * DAY:
            first, last = rows[-2:]
            change = last.value - first.value
            facts.append(_feature(label, change, last.spec.unit, (first, last)))
    return tuple(facts)


@dataclass(frozen=True)
class PolicyDecision:
    institution: str
    framework: str
    previous: tuple[Decimal, Decimal]
    new: tuple[Decimal, Decimal]
    announced: datetime
    effective: datetime
    receipt: datetime

    def __post_init__(self):
        if (
            self.institution != "Federal Reserve"
            or self.framework != "target range"
            or utc(self.effective) < utc(self.announced)
            or utc(self.receipt) < utc(self.announced)
        ):
            raise ValueError("Invalid policy framework or announcement timeline")
        for low, high in (self.previous, self.new):
            midpoint(low, high)

    @property
    def change_bp(self):
        return basis_points(midpoint(*self.new) - midpoint(*self.previous))

    @property
    def action(self):
        return "Hike" if self.change_bp > 0 else "Cut" if self.change_bp < 0 else "Hold"


def credit_spread(
    credit_yield,
    matched_government_yield,
    *,
    credit_tenor,
    government_tenor,
    credit_currency,
    government_currency,
):
    """Simple matched yield differential, never an estimate of an option-adjusted spread."""
    if (credit_tenor, credit_currency) != (
        government_tenor,
        government_currency,
    ) or not credit_tenor:
        raise ValueError("A comparable currency and maturity are required")
    return spread(credit_yield, matched_government_yield)
