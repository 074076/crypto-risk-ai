"""Thin adapters over the existing permissioned macro and derivatives engines."""

from decimal import Decimal

from cryptorisk.intelligence.indices import Feature
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness
from cryptorisk.intelligence.venue import SPOT_SCOPE, spot_prices
from cryptorisk.macro.contracts import Basis as MacroBasis
from cryptorisk.macro.contracts import Book
from cryptorisk.onchain.contracts import DAY, midnight
from cryptorisk.participation.collection import ResearchCollection
from cryptorisk.participation.contracts import Clock, Observation, Receipt
from cryptorisk.participation.features import construct
from cryptorisk.participation.sources import PERMISSION as DERIVATIVE_PERMISSION
from cryptorisk.participation.sources import instrument

MACRO_PERMISSION = "Session-approved Phase 07 series"
MACRO_BASIS = {
    Basis.LATEST: MacroBasis.LATEST,
    Basis.PUBLIC: MacroBasis.PUBLIC,
    Basis.RECORDED: MacroBasis.RECORDED,
}
MAPPINGS = {
    "US CPI inflation acceleration": ("inflation_acceleration", "percentage points", Decimal(1)),
    "US unemployment rate change": ("unemployment", "percentage points", Decimal(1)),
    "US liquidity proxy change": ("liquidity_change", "USD billion", Decimal(1)),
}
DERIVATIVES = {
    "daily funding": ("funding", Decimal(1)),
    "OI quantity change": ("oi", Decimal(1)),
    "premium": ("premium", Decimal(1)),
    "derivatives taker imbalance": ("sell_imbalance", Decimal(-1)),
}


def macro_history(book, asset, start, boundary, view, permissions):
    if book is None or MACRO_PERMISSION not in permissions:
        return ()
    if not isinstance(book, Book):
        raise ValueError("Macro inputs require the admitted Phase 07 book")
    native_basis = MACRO_BASIS[view.basis]
    asof = view.recorded if view.basis == Basis.LATEST else min(boundary, view.recorded)
    macro_cut = Cutoff(boundary, view.recorded, view.basis)

    def witness(row):
        return Witness(
            row.spec.key,
            row.receipt.source,
            row.identity,
            midnight(row.period[1]),
            row.receipt.acquired,
            row.public_at,
            row.receipt.rights,
            "phase-07",
            row.receipt.fingerprint,
        )

    def admitted(row):
        return row.receipt.origin in {"direct", "imported"} and macro_cut.admits(
            midnight(row.period[1]), row.receipt.acquired, row.public_at
        )

    filtered = Book(
        tuple(dataset for dataset in book.snapshots if dataset.receipt.acquired <= view.recorded)
    )
    # Latest-revised admission chooses the present vintage, then filters reference periods.
    # Other modes select on their Phase 07 information clocks.
    series_names = {"CPIAUCSL", "UNRATE", "WALCL", "WDTGAL", "RRPONTSYD", "DFII10"}
    views = {
        key: tuple(
            row
            for row in filtered.view(key, asof, native_basis, permitted=True).observations
            if admitted(row)
        )
        for key in series_names
    }
    from cryptorisk.macro.analytics import derive

    output = []
    reference = {key: {row.day: row for row in rows} for key, rows in views.items()}
    # Prefixes consist only of exact observations used by the established Phase 07 engine.
    for key in ("CPIAUCSL", "UNRATE"):
        points = reference[key]
        for last in views[key]:
            if midnight(last.period[1]) < start:
                continue
            earlier = last.day.replace(day=1) - DAY
            before = earlier.replace(day=1)
            stamps = [last.day, before]
            if key == "CPIAUCSL":
                stamps += [d.replace(year=d.year - 1) for d in stamps]
            rows = tuple(points[d] for d in stamps if d in points)
            for item in derive({key: rows}):
                if item.name in MAPPINGS and last in item.witnesses:
                    output.append(macro_feature(item, asset, witness))

    liquidity_keys = ("WALCL", "WDTGAL", "RRPONTSYD")
    common = set.intersection(*(set(reference[key]) for key in liquidity_keys))
    for day in sorted(common):
        prior = day - 7 * DAY
        if prior not in common or midnight(day + DAY) < start:
            continue
        rows = {key: (reference[key][prior], reference[key][day]) for key in liquidity_keys}
        for item in derive(rows):
            if item.name == "US liquidity proxy change":
                output.append(macro_feature(item, asset, witness))

    # The yield level is a directly admitted Phase 07 observation, not a Fisher estimate.
    for row in views["DFII10"]:
        w = witness(row)
        if start <= w.measured <= boundary:
            output.append(
                Feature(
                    "real_yield",
                    f"US macro overlay for {asset}",
                    w.measured,
                    row.value,
                    "percent",
                    (w,),
                )
            )
    return tuple(output)


def macro_feature(item, asset, witness):
    name, unit, scale = MAPPINGS[item.name]
    linked = tuple(map(witness, item.witnesses))
    return Feature(
        name,
        f"US macro overlay for {asset}",
        max(w.measured for w in linked),
        item.value * scale,
        unit,
        linked,
    )


def macro_latest(book, asset, boundary, view, permissions):
    rows = macro_history(book, asset, boundary - 760 * DAY, boundary, view, permissions)
    newest = {}
    for row in sorted(rows, key=lambda row: row.end):
        newest[row.name] = row
    return tuple(newest.values())


def derivative_history(collection, asset, start, boundary, view, permissions, *, venue=()):
    if (
        collection is None
        or DERIVATIVE_PERMISSION not in permissions
        or asset not in {"BTC", "ETH"}
    ):
        return ()
    if not isinstance(collection, ResearchCollection):
        raise ValueError("Derivatives require an admitted Phase 05 collection")
    cut = Cutoff(boundary, view.recorded, view.basis)
    receipt = min(boundary, view.recorded) if view.basis == Basis.RECORDED else view.recorded
    rows, conflicts = collection.view(
        asset, receipt, permitted=True, start=start - DAY, end=boundary, daily=True
    )
    if conflicts:
        return ()
    rows = tuple(
        row
        for row in rows
        if row.clock.receipt.origin in {"direct", "imported"}
        and cut.admits(row.clock.observed, row.clock.receipt.retrieved, row.clock.published)
    )
    if not rows:
        return ()
    from collections import defaultdict

    daily = defaultdict(list)
    for row in rows:
        stamp = row.clock.observed
        close = midnight(stamp.date())
        day = close if stamp == close else close + DAY
        if start - DAY <= day <= boundary + DAY:
            daily[day].append(row)
    spot = spot_prices(asset, venue, cut, daily) if SPOT_SCOPE in permissions else {}
    for at, (value, witness) in spot.items():
        raw = Receipt(
            witness.source, "direct", witness.permission, witness.acquired, witness.fingerprint
        )
        daily[at].append(
            Observation(
                "spot",
                instrument(asset),
                Clock(at, raw, witness.revision),
                value,
                "USDT",
                DAY,
                methodology=witness.methodology,
            )
        )
    output = []
    for end in sorted(day for day in daily if start <= day <= boundary):
        witnesses = (*daily.get(end - DAY, ()), *daily[end])
        output.extend(derivative_features(witnesses, asset, end, receipt))
    return tuple(output)


def derivative_latest(collection, asset, boundary, view, permissions):
    return tuple(
        row
        for row in derivative_history(collection, asset, boundary, boundary, view, permissions)
        if row.end == boundary
    )


def derivative_features(rows, asset, boundary, receipt):
    raw = {row.clock.revision: row for row in rows}
    facts = construct(rows, asset=asset, end=boundary, interval=DAY, cutoff=receipt).facts
    output = []
    for item in facts:
        if item.metric not in DERIVATIVES:
            continue
        name, scale = DERIVATIVES[item.metric]
        observations = tuple(raw[r.revision] for r in item.revisions if r.revision in raw)
        if not observations or len(observations) != len(item.revisions):
            continue
        linked = tuple(
            Witness(
                f"{r.instrument.venue}:{r.instrument.symbol}",
                r.clock.receipt.source,
                r.clock.revision,
                r.clock.observed,
                r.clock.receipt.retrieved,
                r.clock.published,
                r.clock.receipt.permission,
                r.methodology,
                r.clock.receipt.fingerprint,
            )
            for r in observations
        )
        output.append(
            Feature(
                name,
                f"{asset}:{item.instrument.venue}:{item.instrument.symbol}",
                boundary,
                item.value * scale,
                "fraction",
                linked,
            )
        )
    return tuple(output)
