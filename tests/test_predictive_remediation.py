"""Independent checks for feature, financial and acquisition boundaries."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from test_predictive import NOW, START, archive, price, research

from cryptorisk.crisis.catalogue import MILESTONES, Revision
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.predictive.ablation import evaluate_families, risk_coverage
from cryptorisk.predictive.acquisition import acquire, plan, validate
from cryptorisk.predictive.authentication import Protocol, rebuild, reconstruct_fit
from cryptorisk.predictive.backtest import Costs, Order, OrderKind, execute
from cryptorisk.predictive.events import EVENT_SCOPE, events
from cryptorisk.predictive.history import checked_index, label
from cryptorisk.predictive.panels import build_panel
from cryptorisk.predictive.release_events import admit_releases


def test_realized_sample_volatility_distinguishes_unavailable_constant_and_variable():
    constant = checked_index(tuple(price(i, D(100) * D("1.1") ** i) for i in range(1, 9)))
    assert label(constant, START, 1, D(0), NOW).volatility is None
    assert label(constant, START, 3, D(0), NOW).volatility == 0
    variable = checked_index(tuple(price(i, x) for i, x in enumerate((100, 100, 110, 99), 1)))
    assert float(label(variable, START, 3, D(0), NOW).volatility) == pytest.approx((365**0.5) / 10)
    assert (
        label(
            {k: v for k, v in variable.items() if k != START + timedelta(days=3)},
            START,
            3,
            D(0),
            NOW,
        )
        is None
    )


def test_reconstruction_rejects_rehashed_labels_features_and_fit_claims():
    scope = research(archive(100))
    protocol = Protocol("BTC", START, START + timedelta(days=98), 7, D(20))
    sample, artifact = reconstruct_fit(scope, protocol)
    first = sample.examples[0]
    for forged in (
        replace(first, label=replace(first.label, net=D(".9"))),
        replace(first, feature=replace(first.feature, values=(D(".9"), *first.feature.values[1:]))),
    ):
        claim = replace(sample, examples=(forged, *sample.examples[1:]))
        assert claim.identity != sample.identity
        with pytest.raises(ValueError, match="Sample does not reconstruct"):
            reconstruct_fit(scope, protocol, sample_claim=claim)
    with pytest.raises(ValueError, match="Model or evaluation"):
        reconstruct_fit(scope, protocol, artifact_claim=replace(artifact, blockers=()))


def test_panel_exposes_independent_units_prefix_witnesses_and_missing_families():
    scope = research(archive(111))
    protocol = Protocol("BTC", START, START + timedelta(days=100), 7, D(20))
    panel = build_panel(scope, protocol)
    short = build_panel(scope, replace(protocol, end=START + timedelta(days=75)))
    assert short.features == panel.features[: len(short.features)]
    first = panel.features[0]
    assert {f.family for f in first} == {"technical"}
    assert next(f for f in first if f.name == "rsi_14").unit == "points"
    assert all(
        len(f.witnesses) == 31 and max(w.measured for w in f.witnesses) == f.end for f in first
    )
    assert dict(panel.coverage())["sentiment"] == 0
    forged = replace(
        panel, features=((replace(first[0], value=D(100)), *first[1:]), *panel.features[1:])
    )
    with pytest.raises(ValueError, match="does not reconstruct"):
        build_panel(scope, protocol, claim=forged)
    with pytest.raises(ValueError, match="vintage"):
        build_panel(replace(scope, cutoff=replace(scope.cutoff, basis=Basis.PUBLIC)), protocol)
    _, _, results = evaluate_families(scope, protocol)
    assert all(result.blocker and not result.models for result in results)


def test_risk_coverage_reconciles_intersections_and_preserves_missing_economics():
    scope = research(archive(85))
    rows = rebuild(scope, Protocol("BTC", START, START + timedelta(days=80), 7, D(20))).examples[:4]
    result = risk_coverage(rows, (0.51, 0.7, 0.51, 0.3), (True, False, False, True), 0.10)
    assert (result.either, result.low_margin_only, result.outside_domain_only, result.both) == (
        3,
        1,
        1,
        1,
    )
    assert result.stats.coverage == 0.25
    assert result.net is None


def test_fixed_quantity_gap_rejects_while_fixed_budget_sizes_at_execution():
    close = price(1, 200)
    known = price(0, 100)
    qty = Order(known.end, known.witness.revision, OrderKind.QUANTITY, D(1))
    budget = replace(qty, kind=OrderKind.CASH_BUDGET, amount=D(100))
    costs = Costs(D(0), fixed=D(1))
    assert execute(qty, close, D(101), D(0), costs).status == "Insufficient cash or units"
    result = execute(budget, close, D(101), D(0), costs).fill
    assert (result.delta, result.cash, result.cost) == (D(".495"), D(1), D(1))
    with pytest.raises(ValueError, match="next complete"):
        execute(qty, price(2, 200), D(101), D(0), costs)


class ByteStream(httpx.SyncByteStream):
    def __init__(self, body, interrupted=False):
        self.body, self.interrupted = body, interrupted

    def __iter__(self):
        yield self.body
        if self.interrupted:
            raise httpx.ReadError("test interruption")


def test_acquisition_resume_authorization_size_and_no_traversal(tmp_path):
    items = plan("coin-metrics", "BTC", "community")
    body = b"time,PriceUSD\n2009-01-03,100\n"
    hits = []
    stamp = NOW

    def clock():
        return stamp

    def advance(seconds):
        nonlocal stamp
        stamp += timedelta(seconds=seconds)

    def transport(req):
        hits.append(str(req.url))
        return httpx.Response(200, stream=ByteStream(body, interrupted=len(hits) == 1))

    kwargs = dict(
        authorization="coin-metrics",
        transport=httpx.MockTransport(transport),
        clock=clock,
        pace=advance,
    )
    with pytest.raises(ValueError, match="authorization"):
        acquire(items, tmp_path, **(kwargs | {"authorization": "binance-vision"}))
    with pytest.raises(ValueError, match="immutable"):
        acquire((replace(items[0], url="https://example.net/file"),), tmp_path, **kwargs)
    assert "ReadError" in acquire(items, tmp_path, **kwargs)[0][1]
    assert not tuple(tmp_path.rglob("*.csv"))
    advance(3)
    assert acquire(items, tmp_path, **kwargs)[0][1] == "Downloaded and validated"
    assert acquire(items, tmp_path, **kwargs)[0][1] == "Verified existing file"
    receipt = json.loads(next(tmp_path.rglob("*.manifest.json")).read_text())
    assert receipt["sha256"] == sha256(body).hexdigest()
    assert receipt["machine_learning"] == "separate experiment approval required"
    assert len(hits) == 2
    oversize = httpx.MockTransport(
        lambda _: httpx.Response(
            200, headers={"Content-Length": str(5_000_001)}, stream=ByteStream(b"no")
        )
    )
    other = plan("coin-metrics", "ETH", "community")
    assert (
        "ValueError"
        in acquire(other, tmp_path / "other", **(kwargs | {"transport": oversize}))[0][1]
    )


def test_binance_validator_rejects_checksum_mismatch_and_traversal():
    item = plan("binance-vision", "BTC", "funding", "2026-11", "2026-11")[0]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive_file:
        archive_file.writestr("../" + item.filename.replace(".zip", ".csv"), "bad")
    body = buf.getvalue()
    with pytest.raises(ValueError, match="checksum"):
        validate(item, body, NOW, b"inaccurate")
    checksum = f"{sha256(body).hexdigest()}  {item.filename}".encode()
    with pytest.raises(ValueError, match="unsafe"):
        validate(item, body, NOW, checksum)


def test_withdrawal_without_publication_is_visible_only_after_actual_receipt():
    original = MILESTONES[0]
    withdrawal = Revision(
        original.key, replace(original.receipt, acquired=NOW + timedelta(days=1)), None
    )
    flags = {EVENT_SCOPE}
    research_receipt = NOW + timedelta(days=5)
    before = Cutoff(NOW, research_receipt, Basis.PUBLIC)
    after = replace(before, decision=research_receipt)
    assert tuple(e.identity for e in events(before, flags, source=(original, withdrawal))) == (
        original.key,
    )
    assert events(after, flags, source=(original, withdrawal)) == ()


def test_release_metadata_identity_families_and_duplicate_rejection():
    body = {
        "id": 1,
        "tag_name": "v1.18.2",
        "draft": False,
        "prerelease": False,
        "html_url": "https://github.com/solana-labs/solana/releases/tag/v1.18.2",
        "published_at": "2024-08-01T10:15:00Z",
    }
    rows = admit_releases(json.dumps([body]).encode(), "legacy", NOW, permitted=True)
    assert rows[0].family == "solana-labs/solana:v1.18"
    assert rows[0].public == datetime(2024, 8, 1, 10, 15, tzinfo=UTC)
    assert rows[0].received == NOW
    with pytest.raises(ValueError, match="duplicate"):
        admit_releases(json.dumps([body, body]).encode(), "legacy", NOW, permitted=True)
    with pytest.raises(ValueError, match="identity"):
        admit_releases(json.dumps([body]).encode(), "agave", NOW, permitted=True)


@pytest.mark.parametrize("period,scale", [("2024-11", 1), ("2026-11", 1000)])
def test_sol_spot_archive_detects_timestamp_precision_and_missing_periods(period, scale):
    item = plan("binance-vision", "SOL", "spot daily", period, period)[0]
    opened = (
        int(datetime.fromisoformat(period + "-01").replace(tzinfo=UTC).timestamp()) * 1000 * scale
    )
    closed = opened + 86_400_000 * scale - 1

    def pack(row):
        buffer = BytesIO()
        with ZipFile(buffer, "w") as handle:
            handle.writestr(item.filename.removesuffix(".zip") + ".csv", row)
        return buffer.getvalue()

    body = pack(f"{opened},100,130,90,120,10,{closed},1000,3,6,600,0\n")
    checksum = f"{sha256(body).hexdigest()}  {item.filename}".encode()
    start, _, count, missing = validate(item, body, NOW, checksum)
    assert (start, count, len(missing)) == (period + "-01", 1, 29)
    with pytest.raises(ValueError, match="timestamp precision"):
        validate(item, pack(f"{opened},100,130,90,120,10,{closed - 1},1000,3,6,600,0\n"), NOW, None)


def test_prospective_journal_is_idempotent_and_rejects_changed_witness(tmp_path):
    from cryptorisk.predictive.records import Abstention, record_abstention

    entry = Abstention("BTC", 7, NOW, NOW, None, ("a" * 64,), "test-v1")
    db = tmp_path / "prospective.sqlite3"
    assert record_abstention(db, entry)
    assert not record_abstention(db, entry)
    with pytest.raises(ValueError, match="cannot be replaced"):
        record_abstention(db, replace(entry, inputs=("b" * 64,)))


def test_nonlinear_comparator_learns_predeclared_thresholds_without_test_inputs():
    import numpy as np

    from cryptorisk.predictive.robustness import boosted_stumps, calibration_audit

    x = np.linspace(-2, 2, 100)[:, None]
    y = (np.abs(x[:, 0]) > 1).astype(int)
    model = boosted_stumps(x, y)
    query = np.array([[-1.7], [0.1], [1.7]])
    p = model.predict(query)
    assert p[0] > 0.5 > p[1] and p[2] > 0.5
    assert model.predict(np.r_[query, [[999]]])[:3] == pytest.approx(p)
    assert calibration_audit(y, np.full(len(y), 0.5)) is None
    # Equal observed and predicted rates in each of two equally sized bins.
    labels = np.array([0] * 35 + [1] * 15 + [0] * 15 + [1] * 35)
    odds = np.array([0.3] * 50 + [0.7] * 50)
    assert calibration_audit(labels, odds) == pytest.approx((0.0, 1.0), abs=1e-4)
