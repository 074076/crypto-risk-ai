"""Thin adapters over the existing permissioned macro and derivatives engines."""

from datetime import timedelta
from decimal import Decimal

from cryptorisk.intelligence.indices import Feature
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness
from cryptorisk.macro.contracts import Basis as MacroBasis
from cryptorisk.macro.contracts import Book
from cryptorisk.onchain.contracts import DAY, midnight
from cryptorisk.participation.collection import ResearchCollection
from cryptorisk.participation.features import construct
from cryptorisk.participation.sources import PERMISSION as DERIVATIVE_PERMISSION

MACRO_PERMISSION = "Session-approved Phase 07 series"
MACRO_BASIS = {
    Basis.LATEST: MacroBasis.LATEST,
    Basis.PUBLIC: MacroBasis.PUBLIC,
    Basis.RECORDED: MacroBasis.RECORDED,
}
MAPPINGS = {
    "US CPI inflation acceleration": ("inflation_acceleration", "percentage points", Decimal(1)),
    "US unemployment rate change": ("unemployment", "percentage points", Decimal(1)),
    "US liquidity proxy change": ("liquidity_change", "USD billion", Decimal("1e-9")),
}
DERIVATIVES = {
    "daily funding": ("funding", Decimal(1)),
    "OI quantity change": ("oi", Decimal(1)),
    "premium": ("premium", Decimal(1)),
    "derivatives taker imbalance": ("sell_imbalance", Decimal(-1)),
}


def macro_latest(book, asset, boundary, view, permissions):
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
    for item in derive(views):
        if item.name not in MAPPINGS:
            continue
        name, unit, scale = MAPPINGS[item.name]
        linked = tuple(map(witness, item.witnesses))
        stamp = max(w.measured for w in linked)
        output.append(
            Feature(name, f"US macro overlay for {asset}", stamp, item.value * scale, unit, linked)
        )
    # The yield level is a directly admitted Phase 07 observation, not a Fisher estimate.
    for row in views["DFII10"]:
        w = witness(row)
        if boundary - timedelta(days=760) <= w.measured <= boundary:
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


def derivative_latest(collection, asset, boundary, view, permissions):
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
    rows, conflicts = collection.view(asset, receipt, permitted=True)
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
