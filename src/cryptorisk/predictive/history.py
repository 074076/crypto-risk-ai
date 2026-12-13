"""Point-in-time features and separately constructed hypothetical outcomes."""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from statistics import stdev

from cryptorisk.intelligence.research import CODES, Research, Snapshot, authenticate, chain_witness
from cryptorisk.intelligence.universe import Basis, Cutoff, Witness, valid
from cryptorisk.onchain.contracts import DAY, ONE, ZERO, midnight, utc
from cryptorisk.onchain.sources import SPECS
from cryptorisk.quant.analytics import drawdown
from cryptorisk.technical.inputs import Bar

D = Decimal
VERSION = "historical-price-features-v1"
HORIZONS = (1, 3, 7, 14, 30, 90)
FEATURES = ("return_1", "return_7", "trend_20", "volatility_30", "drawdown_30")
ASSETS = ("BTC", "ETH", "SOL")
TRAIN_SCOPE = "Phase 10 attributed local noncommercial experimental fitting"
VENUE_SCOPE = "Binance Vision CC BY-NC-SA · local attributed noncommercial SOL/USDT"
VENUE_DATASET = "binance-vision:SOL-USDT:spot:1d"
MAX_DAYS = 6500


def fingerprint(*parts):
    return sha256(repr(parts).encode()).hexdigest()


@dataclass(frozen=True)
class Price:
    end: datetime
    value: Decimal
    witness: Witness
    bar: Bar | None = None

    def __post_init__(self):
        if (
            utc(self.end) != midnight(utc(self.end).date())
            or not valid(self.value, positive=True)
            or self.end != self.witness.measured
            or self.bar is not None
            and (
                self.witness.dataset != VENUE_DATASET
                or self.bar.end != self.end
                or self.bar.candle.close != self.value
                or self.bar.retrieved != self.witness.acquired
                or not all(self.witness.fingerprint in ref for ref in self.bar.refs)
            )
        ):
            raise ValueError("Invalid daily USD reference close")


@dataclass(frozen=True)
class FeatureRow:
    asset: str
    instrument: str
    decision: datetime
    receipt_bound: datetime
    basis: Basis
    values: tuple[Decimal, ...]
    inputs: tuple[Witness, ...]
    methodology: str = VERSION

    @property
    def identity(self):
        return fingerprint(self)


@dataclass(frozen=True)
class Label:
    decision: datetime
    entry: datetime
    exit: datetime
    gross: Decimal
    net: Decimal
    drawdown: Decimal
    volatility: Decimal | None
    adverse: Decimal
    favorable: Decimal
    revisions: tuple[str, ...]
    equity_path: tuple[Decimal, ...] = ()


@dataclass(frozen=True)
class Example:
    feature: FeatureRow
    label: Label


@dataclass(frozen=True)
class Sample:
    asset: str
    instrument: str
    basis: Basis
    asof: datetime
    start: datetime
    end: datetime
    permissions: frozenset[str]
    horizon: int
    fee_bps: Decimal
    expected: int
    marks: int
    examples: tuple[Example, ...]
    exclusions: tuple[tuple[str, int], ...]
    source_identity: str

    @property
    def coverage(self):
        return D(len(self.examples)) / self.expected if self.expected else ZERO

    @property
    def identity(self):
        return fingerprint(
            VERSION,
            self.asset,
            self.instrument,
            self.basis,
            self.asof,
            self.start,
            self.end,
            tuple(sorted(self.permissions)),
            self.horizon,
            self.fee_bps,
            self.expected,
            self.source_identity,
            self.marks,
            self.exclusions,
            tuple((row.feature.identity, row.label) for row in self.examples),
        )


def reference_prices(research: Research, asset: str) -> tuple[Price, ...]:
    if not isinstance(research, Research) or asset not in ASSETS:
        raise ValueError("Requires an admitted BTC, ETH or SOL archive research view")
    return tuple(
        Price(end, row.value, chain_witness(row))
        for end, row in sorted(research.closes(asset).items())
    )


def checked_index(prices: tuple[Price, ...]) -> dict[datetime, Price]:
    index = {p.end: p for p in prices}
    if len(prices) > MAX_DAYS or len(index) != len(prices):
        raise ValueError("Duplicate close or bounded archive size exceeded")
    if (
        len(
            {
                (p.witness.dataset, p.witness.source, p.witness.methodology, p.witness.permission)
                for p in prices
            }
        )
        > 1
    ):
        raise ValueError("Reference panels cannot splice different series")
    return index


def decision_cutoff(cutoff, stamp):
    stamp = utc(stamp)
    if stamp > cutoff.decision:
        raise ValueError("Decision exceeds the admitted research boundary")
    recorded = stamp if cutoff.basis == Basis.RECORDED else cutoff.recorded
    return Cutoff(stamp, recorded, cutoff.basis)


def venue_index(prices, cutoff, permissions):
    from cryptorisk.predictive.spot_archive import spot_address
    from cryptorisk.technical.binance_vision import ENDPOINT

    if VENUE_SCOPE not in permissions or len(prices) > 3 * MAX_DAYS:
        raise ValueError(
            "SOL venue history requires explicit local research scope and bounded receipts"
        )
    selected = {}
    seen = {}
    for p in prices:
        w = p.witness
        archive_url = (
            spot_address("SOL", (p.end - DAY).strftime("%Y-%m"))[0]
            if w.source != ENDPOINT
            else None
        )
        if (
            (w.dataset, w.permission, w.methodology)
            != (VENUE_DATASET, VENUE_SCOPE, "binance-spot-daily-v1")
            or w.source not in {ENDPOINT, archive_url}
            or w.source == archive_url
            and (p.bar is None or w.public is not None)
        ):
            raise ValueError("Cannot splice an unapproved series into SOL/USDT")
        if not w.visible(cutoff, permissions):
            continue
        key = (p.end, w.acquired)
        if key in seen and seen[key] != p:
            raise ValueError("Conflicting SOL quote at the same receipt time")
        seen[key] = p
        if p.end not in selected or w.acquired > selected[p.end].witness.acquired:
            selected[p.end] = p
    return checked_index(tuple(selected[k] for k in sorted(selected)))


def features(asset, decision, index, cutoff, permissions, *, instrument=None):
    stamp = utc(decision)
    if asset not in ASSETS or stamp != midnight(stamp.date()) or stamp > cutoff.decision:
        raise ValueError("Unsupported asset or decision boundary")
    path = tuple(index.get(stamp - n * DAY) for n in range(30, -1, -1))
    effective = decision_cutoff(cutoff, stamp)
    if any(p is None or not p.witness.visible(effective, permissions) for p in path):
        return None
    dataset = instrument or SPECS[CODES[asset]].dataset
    if dataset != SPECS[CODES[asset]].dataset and (asset != "SOL" or dataset != VENUE_DATASET):
        raise ValueError("Unregistered SOL venue identity")
    if any(p.witness.dataset != dataset for p in path):
        raise ValueError("Reference asset does not match admitted dataset")
    marks = tuple(p.value for p in path)
    changes = tuple(float(b / a - ONE) for a, b in zip(marks, marks[1:], strict=False))
    return FeatureRow(
        asset,
        dataset,
        stamp,
        effective.recorded,
        effective.basis,
        (
            marks[-1] / marks[-2] - ONE,
            marks[-1] / marks[-8] - ONE,
            marks[-1] / (sum(marks[-20:], ZERO) / 20) - ONE,
            D(str(stdev(changes) * 365**0.5)),
            drawdown(marks).maximum,
        ),
        tuple(p.witness for p in path),
    )


def label(index, decision, horizon, fee_bps, asof):
    """Outcome begins strictly after decision. All daily reference marks must exist."""
    if horizon not in HORIZONS or not valid(fee_bps) or not ZERO <= fee_bps <= 500:
        raise ValueError("Unsupported label horizon or per-side costs")
    entry = utc(decision) + DAY
    exit = entry + horizon * DAY
    if exit > asof:
        return None
    path = tuple(index.get(entry + k * DAY) for k in range(horizon + 1))
    if any(p is None or p.witness.acquired > asof for p in path):
        return None
    prices = tuple(p.value for p in path)
    fee = fee_bps / 10_000
    gross = prices[-1] / prices[0] - ONE
    moves = tuple(float(b / a - ONE) for a, b in zip(prices, prices[1:], strict=False))
    return Label(
        decision,
        entry,
        exit,
        gross,
        (ONE + gross) * (ONE - fee) / (ONE + fee) - ONE,
        drawdown(prices).maximum,
        D(str(stdev(moves) * 365**0.5)) if len(moves) > 1 else None,
        min(prices) / prices[0] - ONE,
        max(prices) / prices[0] - ONE,
        tuple(p.witness.revision for p in path),
        tuple(p / prices[0] / (ONE + fee) for p in prices[:-1])
        + (prices[-1] / prices[0] * (ONE - fee) / (ONE + fee),),
    )


def assemble(
    research: Research,
    asset: str,
    start: datetime,
    end: datetime,
    *,
    horizon: int,
    fee_bps: Decimal,
):
    start, end = utc(start), utc(end)
    if (
        not start < end <= research.cutoff.decision
        or (end - start).days >= MAX_DAYS
        or (start != midnight(start.date()) or end != midnight(end.date()))
    ):
        raise ValueError("Invalid bounded UTC experiment schedule")
    if horizon not in HORIZONS or not valid(fee_bps) or not ZERO <= fee_bps <= 500:
        raise ValueError("Invalid horizon or reference simulation costs")
    # Outcomes are observations known at research receipt, even for a historical decision mode.
    retrospective = replace(research, cutoff=Cutoff(end, research.cutoff.recorded, Basis.LATEST))
    prices = checked_index(reference_prices(retrospective, asset))
    return _assemble(
        research,
        asset,
        start,
        end,
        horizon,
        fee_bps,
        prices,
        SPECS[CODES[asset]].dataset,
        research.cutoff,
        research.permissions,
    )


def assemble_venue(prices, cutoff, permissions, start, end, *, horizon, fee_bps):
    start, end = utc(start), utc(end)
    if (
        not start < end <= cutoff.decision
        or (end - start).days >= MAX_DAYS
        or any(d != midnight(d.date()) for d in (start, end))
        or horizon not in HORIZONS
        or not valid(fee_bps)
        or not ZERO <= fee_bps <= 500
    ):
        raise ValueError("Invalid SOL venue experiment schedule or costs")
    index = venue_index(prices, Cutoff(end, cutoff.recorded, Basis.LATEST), permissions)
    return _assemble(
        None,
        "SOL",
        start,
        end,
        horizon,
        fee_bps,
        index,
        VENUE_DATASET,
        cutoff,
        permissions,
        venue=prices,
    )


def _assemble(
    research,
    asset,
    start,
    end,
    horizon,
    fee_bps,
    prices,
    instrument,
    cutoff,
    permissions,
    *,
    venue=(),
):
    choices = (end - start).days + 1
    if cutoff.basis != Basis.LATEST and choices > 366:
        raise ValueError("Replay public or recorded views in bounded one-year batches")
    examples = []
    exclusions = {"feature unavailable": 0, "missing outcome path": 0, "censored": 0}
    for offset in range(choices):
        stamp = start + offset * DAY
        panel, row_cutoff = prices, decision_cutoff(cutoff, stamp)
        if cutoff.basis != Basis.LATEST:
            if venue:
                panel = venue_index(venue, row_cutoff, permissions)
            else:
                historical = replace(research, cutoff=row_cutoff)
                panel = checked_index(reference_prices(historical, asset))
        row = features(asset, stamp, panel, row_cutoff, permissions, instrument=instrument)
        if row is None:
            exclusions["feature unavailable"] += 1
            continue
        if stamp + (horizon + 1) * DAY > end:
            exclusions["censored"] += 1
            continue
        target = label(prices, stamp, horizon, fee_bps, cutoff.recorded)
        if target is None:
            exclusions["missing outcome path"] += 1
            continue
        examples.append(Example(row, target))
    return Sample(
        asset,
        instrument,
        cutoff.basis,
        cutoff.recorded,
        start,
        end,
        permissions,
        horizon,
        fee_bps,
        choices,
        sum(start <= key <= end for key in prices),
        tuple(examples),
        tuple(exclusions.items()),
        fingerprint(tuple((p.end, p.witness.revision) for p in prices.values())),
    )


def freeze_phase09(
    research: Research, snapshot: Snapshot, *, weights=None, transform="percentile"
) -> Snapshot:
    """Retain an authenticated Phase 09 feature vector separately from price targets."""
    return authenticate(snapshot, research, weights=weights, transform=transform)
