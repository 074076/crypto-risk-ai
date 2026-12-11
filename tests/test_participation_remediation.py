"""Remediation regressions. Payload-shaped values are deterministic fixtures."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from cryptorisk.participation.activity import ForcedOrder, liquidation_window
from cryptorisk.participation.collection import ResearchCollection
from cryptorisk.participation.contracts import (
    DAY,
    Clock,
    Instrument,
    Kind,
    Observation,
    Receipt,
    derive,
    rate_of_change,
)
from cryptorisk.participation.derivatives import cumulative, maturity_curve, percentile
from cryptorisk.participation.disclosures import COT_FIELDS, cot_asof, cot_import
from cryptorisk.participation.evidence import REGISTRY, evaluate
from cryptorisk.participation.features import construct
from cryptorisk.participation.institutional import (
    PRODUCTS,
    Filing,
    estimated_flow,
    filings_asof,
    fund_aggregation,
)
from cryptorisk.participation.sources import (
    ARCHIVE_CSV,
    PERMISSION,
    archive_sample,
    archive_url,
    instrument,
    parse_spot,
)

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
END = datetime(2026, 11, 20, tzinfo=UTC)
H8 = timedelta(hours=8)
SPOT = instrument("BTC")
FUTURES = instrument("BTC", futures=True)
RECEIPT = Receipt("test source", "direct", PERMISSION, NOW, "sample")


def obs(
    metric,
    value,
    *,
    scope=FUTURES,
    stamp=END,
    interval=DAY,
    unit="fraction",
    receipt=RECEIPT,
    population=None,
    methodology="participation-v2",
):
    return Observation(
        metric,
        scope,
        Clock(stamp, receipt, f"{metric}/{stamp}/{receipt.fingerprint}"),
        D(value),
        unit,
        interval,
        population,
        methodology,
    )


def packaged(asset, feed, period, rows):
    _, file = archive_url(asset, feed, period)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(file, chr(10).join(",".join(map(str, row)) for row in rows))
    body = buffer.getvalue()
    witness = f"{sha256(body).hexdigest()}  {file.removesuffix('.csv')}.zip".encode()
    return body, witness


def bar(end, close, total, buy):
    start = int((end - DAY).timestamp() * 1000)
    return (
        start,
        str(close),
        str(close),
        str(close),
        str(close),
        "2",
        start + 86_400_000 - 1,
        str(total),
        20,
        "1",
        str(buy),
        "0",
    )


@pytest.fixture
def admitted():
    funding = [ARCHIVE_CSV["funding"]]
    funding.extend(
        ((END - H8 * i).strftime("%Y-%m-%d %H:%M:%S"), 8, ".0002") for i in reversed(range(4))
    )
    funding_zip, funding_hash = packaged("BTC", "funding", "2026-11", funding)
    enough = archive_sample(
        funding_zip, NOW, "BTC", "funding", "2026-11", origin="imported", checksum=funding_hash
    )
    derivatives_zip, check = packaged(
        "BTC", "futures daily", "2026-11", [bar(END - DAY, 100, 200, 80), bar(END, 106, 250, 175)]
    )
    futures = archive_sample(
        derivatives_zip, NOW, "BTC", "futures daily", "2026-11", origin="direct", checksum=check
    )
    oi_samples = []
    for end, qty in ((END - DAY, 100), (END, 110)):
        period = end.date().isoformat()
        rows = [
            ARCHIVE_CSV["positioning"],
            (end.strftime("%Y-%m-%d %H:%M:%S"), "BTCUSDT", qty, qty * 123, 1.3, 1.5, 1.2, 1.8),
        ]
        body, _ = packaged("BTC", "positioning", period, rows)
        oi_samples.append(
            archive_sample(body, NOW, "BTC", "positioning", period, origin="imported")
        )
    spot = parse_spot(
        json.dumps(
            [
                bar(END - DAY, 101, 120, 60),
                bar(END, 103, 100, 60),
                bar(NOW.replace(hour=0), 104, 130, 50),
            ]
        ).encode(),
        NOW,
        "BTC",
        "spot daily",
    )
    return (enough, futures, *oi_samples, spot)


def test_integrated_archive_and_spot_path_preserves_mixed_witnesses_and_hypotheses(admitted):
    collection = ResearchCollection()
    for item in admitted:
        collection = collection.add(item, permitted=True)
    assert len(collection.samples) == 5
    assert collection.add(admitted[0], permitted=True) is collection
    raw, conflicts = collection.view("BTC", NOW, permitted=True)
    assert not conflicts
    output = construct(raw, asset="BTC", end=END, interval=DAY, cutoff=NOW)
    facts = {row.metric: row for row in output.facts}
    assert facts["daily funding"].value == D(".0006")
    assert facts["OI quantity change"].value == D(".10")
    assert facts["derivatives/spot turnover"].value == D("2.5")
    assert facts["derivatives taker imbalance"].value == D(".4")
    assert facts["spot volume change"].value == D(100) / 120 - 1
    assert facts["premium"].value == D(106) / 103 - 1
    assert facts["top-trader position ratio"].population == "top-trader positions"
    assert "OI valuation contribution" not in facts
    assert {r.receipt.origin for r in facts["premium"].revisions} == {"direct"}
    assert {r.receipt.origin for r in facts["daily funding"].revisions} == {"imported"}
    assert len(facts["OI quantity change"].revisions) == 2
    for label in (
        "Crowded long",
        "Derivatives-heavy rising activity",
        "Rising prices / weakening spot activity",
    ):
        rule = next(item for item in REGISTRY if item.name == label)
        result = evaluate(rule, output.facts, NOW, historical_anchor=END)
        assert result.state == "Supporting observable evidence" and result.confirmation == NOW
        assert result.coverage and result.revisions
    assert collection.view("ETH", NOW, permitted=True) == ((), ())
    assert collection.view("BTC", NOW, permitted=False) == ((), ())
    assert collection.view("BTC", NOW - timedelta(seconds=1), permitted=True) == ((), ())
    with pytest.raises(ValueError):
        collection.add(admitted[0], permitted=False)


def test_newer_conflicting_archive_cannot_rewrite_earlier_collection_view(admitted):
    first = admitted[0]
    collection = ResearchCollection().add(first, permitted=True)
    body, checksum = packaged(
        "BTC",
        "funding",
        "2026-11",
        [ARCHIVE_CSV["funding"], (END.strftime("%Y-%m-%d %H:%M:%S"), 8, "-.0001")],
    )
    later = NOW + timedelta(minutes=1)
    conflict = archive_sample(
        body, later, "BTC", "funding", "2026-11", origin="imported", checksum=checksum
    )
    changed = collection.add(conflict, permitted=True)
    assert collection.view("BTC", NOW, permitted=True) == changed.view("BTC", NOW, permitted=True)
    visible, warnings = changed.view("BTC", later, permitted=True)
    assert len(visible) == 3 and len(warnings) == 1


def test_filename_only_is_not_archive_identity_even_with_parseable_funding():
    rows = [ARCHIVE_CSV["funding"], ("2026-11-19 08:00:00", 8, ".0001")]
    btc, checksum = packaged("BTC", "funding", "2026-11", rows)
    parsed = archive_sample(btc, NOW, "BTC", "funding", "2026-11", origin="imported")
    with pytest.raises(ValueError, match="identity"):
        ResearchCollection().add(parsed, permitted=True)
    eth, _ = packaged("ETH", "funding", "2026-11", rows)
    with pytest.raises(ValueError, match="checksum"):
        archive_sample(eth, NOW, "ETH", "funding", "2026-11", origin="imported", checksum=checksum)
    with pytest.raises(ValueError, match="member"):
        archive_sample(btc, NOW, "ETH", "funding", "2026-11", origin="direct")


def test_actual_expected_grid_handles_mixed_regimes_and_gaps():
    rows = [
        ARCHIVE_CSV["funding"],
        ("2026-11-01 00:00:00", 8, ".1"),
        ("2026-11-01 08:00:00", 8, ".1"),
        ("2026-11-01 16:00:00", 4, "-.1"),
        ("2026-11-02 00:00:00", 4, "-.1"),
    ]
    body, check = packaged("BTC", "funding", "2026-11", rows)
    sample = archive_sample(
        body, NOW, "BTC", "funding", "2026-11", origin="imported", checksum=check
    )
    assert sample.expected is None
    assert [v for _, v in cumulative(sample.rows, NOW)] == [D(".1"), D(".2"), D("-.1"), D("-.1")]


@pytest.mark.parametrize(
    "changes",
    [
        {"population": "different accounts"},
        {"scope": SPOT},
        {"unit": "fraction"},
    ],
)
def test_observed_ratios_require_their_exact_population_and_instrument(changes):
    kwargs = {"unit": "ratio", "population": "top-trader positions", **changes}
    with pytest.raises(ValueError, match="population"):
        obs("top-trader position ratio", "1.5", **kwargs)


@pytest.mark.parametrize(
    "changes",
    [
        {"population": "other"},
        {"receipt": replace(RECEIPT, source="second source")},
        {"methodology": "incompatible"},
    ],
)
def test_feature_rate_of_change_does_not_switch_series(changes):
    before = obs("turnover", 100, scope=SPOT, stamp=END - DAY, unit="USDT")
    after = obs("turnover", 110, **({"scope": SPOT, "unit": "USDT"} | changes))
    with pytest.raises(ValueError, match="adjacent"):
        rate_of_change(before, after, "spot volume change", NOW)


def test_price_driven_oi_uses_exact_marks_instead_of_reported_notional_ratio():
    rows = []
    for at, price, notional in ((END - DAY, 50000, 5_000_000), (END, 55000, 5_500_000)):
        rows.extend(
            (
                obs("mark", price, stamp=at, unit="USDT"),
                obs("reported open interest quantity", 100, stamp=at, unit="BTC"),
                obs("reported open interest notional", notional, stamp=at, unit="USDT"),
            )
        )
    result = {
        x.metric: x for x in construct(rows, asset="BTC", end=END, interval=DAY, cutoff=NOW).facts
    }
    assert result["OI quantity change"].value == 0
    assert result["OI notional change"].value == D(".1")
    assert result["OI valuation contribution"].value == 500000
    assert len(result["OI valuation contribution"].revisions) == 4
    only_book = construct(
        [r for r in rows if r.metric != "mark"], asset="BTC", end=END, interval=DAY, cutoff=NOW
    )
    assert "OI valuation contribution" not in {r.metric for r in only_book.facts}


def test_historical_decision_ignores_later_revisions_and_rejects_future_snapshot():
    early = replace(RECEIPT, retrieved=END + timedelta(minutes=1))
    first = obs("settled funding", ".001", stamp=END - H8, interval=H8, receipt=early)
    target = obs("settled funding", ".002", interval=H8, receipt=early)
    revision = obs("settled funding", ".003", stamp=END - H8, interval=H8)
    assert percentile(target, (first, revision), NOW, minimum=1) == 0
    assert percentile(target, (first, revision), NOW, minimum=1, decision_at=early.retrieved) == 1
    with pytest.raises(ValueError):
        percentile(target, (first,), NOW, decision_at=NOW + DAY)
    old = construct(
        (target,), asset="BTC", end=END, interval=H8, cutoff=NOW, decision_at=early.retrieved
    )
    delayed = obs("settled funding", ".004", stamp=END - H8 * 2, interval=H8)
    assert old == construct(
        (target, delayed),
        asset="BTC",
        end=END,
        interval=H8,
        cutoff=NOW,
        decision_at=early.retrieved,
    )


def test_venue_and_synthetic_contamination_and_unknown_retail_identity(admitted):
    raw = tuple(row for item in admitted for row in item.rows)
    report = construct(raw, asset="BTC", end=END, interval=DAY, cutoff=NOW)
    facts = {r.metric: r for r in report.facts}
    other = replace(facts["OI quantity change"], instrument=replace(FUTURES, venue="other"))
    rule = next(r for r in REGISTRY if r.name == "Crowded long")
    incompatible = evaluate(
        rule, (facts["daily funding"], other, facts["premium"]), NOW, historical_anchor=END
    )
    assert incompatible.state == "Insufficient evidence"
    simulated = obs("settled funding", ".01", receipt=replace(RECEIPT, origin="synthetic"))
    with pytest.raises(ValueError, match="synthetic"):
        construct((*raw, simulated), asset="BTC", end=END, interval=DAY, cutoff=NOW)
    attention = obs("attention change", "-.1", scope=SPOT, population="price sentiment index")
    rule = next(r for r in REGISTRY if r.name.startswith("Negative attention"))
    assert "attention change" in evaluate(rule, (attention,), NOW, historical_anchor=END).missing


def test_term_structure_rejects_prices_five_minutes_either_side_of_same_reference():
    at = NOW - timedelta(minutes=5)
    reference = obs("spot", 100, scope=SPOT, stamp=at, unit="USDT")
    short = replace(FUTURES, kind=Kind.DATED, expiry=NOW + 30 * DAY)
    long = replace(short, expiry=NOW + 60 * DAY)
    early = obs("last", 102, scope=short, stamp=at - timedelta(minutes=5), unit="USDT")
    late = obs("last", 105, scope=long, stamp=NOW, unit="USDT")
    with pytest.raises(ValueError, match="maturities"):
        maturity_curve(((early, reference), (late, reference)), NOW)


def test_stale_spot_is_not_current_when_a_later_receipt_only_contains_old_bars(admitted):
    spot = admitted[-1]
    assert spot.current(NOW)
    assert not spot.current(NOW + DAY)
    older = replace(spot, rows=tuple(r for r in spot.rows if r.clock.observed.date() < NOW.date()))
    assert not older.current(NOW)
    assert ResearchCollection().add(older, permitted=True).view("BTC", NOW, permitted=True) == (
        (),
        (),
    )


def test_same_spot_payload_after_fresh_receipt_restores_current_evidence(admitted):
    spot = admitted[-1]
    later = NOW + timedelta(hours=2)
    receipt = replace(spot.receipt, retrieved=later)
    refreshed = replace(
        spot,
        receipt=receipt,
        rows=tuple(replace(row, clock=replace(row.clock, receipt=receipt)) for row in spot.rows),
    )
    collection = ResearchCollection().add(spot, permitted=True)
    assert collection.view("BTC", later, permitted=True) == ((), ())
    updated = collection.add(refreshed, permitted=True)
    first, _ = updated.view("BTC", NOW, permitted=True)
    current, _ = updated.view("BTC", later, permitted=True)
    assert {r.clock.available for r in first} == {NOW}
    assert {r.clock.available for r in current} == {later}


def test_left_censored_forced_updates_and_mid_chain_quote_reversal():
    start = NOW - DAY
    order = ForcedOrder(
        FUTURES,
        Clock(start + timedelta(hours=1), RECEIPT, "ex1"),
        "order",
        "sell",
        D(4),
        D(100),
        True,
    )
    window = liquidation_window((order,), NOW, start, NOW)
    assert window.left_censored == ("order",) and window.totals["long"]["orders"] == 0
    identified = replace(order, created=start, cumulative_quote=D(400))
    next_row = replace(
        identified,
        clock=Clock(start + timedelta(hours=2), RECEIPT, "ex2"),
        executed_quantity=D(5),
        cumulative_quote=D(510),
    )
    assert (
        liquidation_window((identified, next_row, next_row), NOW, start, NOW).totals["long"][
            "quote notional"
        ]
        == 510
    )
    with pytest.raises(ValueError):
        liquidation_window(
            (identified, replace(next_row, cumulative_quote=D(390))), NOW, start, NOW
        )


def _cot():
    fields = {field: "20" for keys in COT_FIELDS.values() for field in keys if field}
    fields.update(
        id="official-test",
        cftc_contract_market_code="133741",
        market_and_exchange_names="BITCOIN - CHICAGO MERCANTILE EXCHANGE",
        report_date_as_yyyy_mm_dd="2026-12-08T00:00:00.000",
        open_interest_all="180",
        futonly_or_combined="FutOnly",
    )
    return fields


@pytest.mark.parametrize(
    "bad", ["missing type", "missing classification", "unreconciled", "missing id"]
)
def test_cot_admission_reconciles_complete_explicit_report(bad):
    row = _cot()
    changes = {
        "missing type": "futonly_or_combined",
        "missing classification": "asset_mgr_positions_short",
        "missing id": "id",
    }
    if bad in changes:
        row.pop(changes[bad])
    else:
        row["nonrept_positions_long_all"] = "19"
    with pytest.raises(ValueError):
        cot_import(json.dumps([row]).encode(), NOW, official_futures_only=True)


def test_cot_vintage_cannot_mix_a_later_partial_report():
    rows = cot_import(json.dumps([_cot()]).encode(), NOW, official_futures_only=True)
    later = NOW + DAY
    other = replace(
        rows[0],
        clock=Clock(
            rows[0].clock.observed, replace(rows[0].clock.receipt, retrieved=later), "revision"
        ),
    )
    assert cot_asof((*rows, other), NOW) == rows
    with pytest.raises(ValueError, match="vintage"):
        cot_asof((*rows, other), later)


def test_fund_identity_and_distribution_return_conventions():
    assert estimated_flow(100, 105, ".10", cash_distributions=5, return_basis="total") == 0
    assert estimated_flow(100, 105, ".05", cash_distributions=5, return_basis="NAV price") == 0
    a = PRODUCTS[0]
    with pytest.raises(ValueError, match="distinct"):
        fund_aggregation((), (a, replace(a, name="changed name")), (date(2026, 12, 10),), NOW)


def test_filing_partial_addition_and_complete_restatement_scope():
    receipt = replace(RECEIPT, retrieved=END + DAY)
    original = Filing(
        "fund",
        "class A",
        "original",
        "13F",
        END.date(),
        Clock(END, receipt, "A", END),
        D(10),
        D(200),
        "USD",
        "fund shares",
    )
    added = replace(
        original,
        instrument="class B",
        accession="addition",
        supersedes="original",
        amendment="add lines",
        clock=Clock(END, replace(RECEIPT, retrieved=END + 2 * DAY), "B", END + DAY),
    )
    restated = replace(
        original,
        accession="restatement",
        supersedes="addition",
        amendment="restatement",
        clock=Clock(END, RECEIPT, "C", END + 2 * DAY),
    )
    assert len(filings_asof((original, added, restated), END + 2 * DAY)) == 2
    assert filings_asof((original, added, restated), NOW) == (restated,)
    assert filings_asof((replace(original, position_date=date(2025, 1, 1)),), NOW) == ()


def test_sol_identity_can_be_described_but_not_implicitly_enabled():
    sol = Instrument(
        "SOLUSDT", "unverified", "SOL", "USDT", "USDT", "USDT", Kind.LINEAR, None, "base"
    )
    with pytest.raises(ValueError, match="SOL"):
        obs("settled funding", ".01", scope=sol)
    with pytest.raises(ValueError, match="scope"):
        instrument("SOL", futures=True)
    data = obs("spot", 100, scope=SPOT, unit="USDT")
    with pytest.raises(ValueError, match="cutoff"):
        derive("spot price return", D(".1"), SPOT, "fraction", DAY, END, (data,), END)


def test_funding_retains_original_subsecond_clock_and_exact_expected_grid():
    rows = [ARCHIVE_CSV["funding"], ("2026-11-19 08:00:00.004", 8, ".0001")]
    body, check = packaged("BTC", "funding", "2026-11", rows)
    sample = archive_sample(
        body, NOW, "BTC", "funding", "2026-11", origin="imported", checksum=check
    )
    (funding,) = sample.rows
    assert sample.expected == 90
    assert funding.clock.observed.microsecond == 0
    assert funding.revisions[0].source_observed.microsecond == 4000


def test_liquidation_features_require_complete_verified_execution_window():
    from cryptorisk.participation.activity import liquidation_features

    start = NOW - DAY
    order = ForcedOrder(
        FUTURES,
        Clock(start + timedelta(hours=1), RECEIPT, "execution"),
        "id",
        "buy",
        D(2),
        D(100),
        False,
        created=start,
        cumulative_quote=D(200),
    )
    assert not liquidation_features((order,), NOW, start, NOW)
    assert not liquidation_features(
        (replace(order, sampled=True),), NOW, start, NOW, continuity_verified=True
    )
    features = liquidation_features((order,), NOW, start, NOW, continuity_verified=True)
    assert {r.metric: r.value for r in features} == {
        "long liquidation execution notional": 0,
        "short liquidation execution notional": 200,
    }
    assert features[-1].clock.dependencies == ("execution",)


@pytest.mark.parametrize(
    ("spot_closes", "futures_closes", "turnover", "expected"),
    [
        ((100, 102), (100, 97), 80, ("Supporting observable evidence", "Mixed evidence")),
        ((100, 98), (100, 103), 250, ("Mixed evidence", "Supporting observable evidence")),
    ],
)
def test_spot_and_derivatives_rules_keep_opposing_close_returns(
    spot_closes, futures_closes, turnover, expected
):
    rows = []
    for scope, closes, af_volume, af_buy in (
        (SPOT, spot_closes, 100, 60),
        (FUTURES, futures_closes, turnover, turnover * 7 // 10),
    ):
        for stamp, close, total, buy in (
            (END - DAY, closes[0], 120, 60),
            (END, closes[1], af_volume, af_buy),
        ):
            for metric, value in (
                ("spot" if scope == SPOT else "last", close),
                ("turnover", total),
                ("taker buy", buy),
                ("taker sell", total - buy),
            ):
                rows.append(obs(metric, value, scope=scope, stamp=stamp, unit="USDT"))
    facts = construct(rows, asset="BTC", end=END, interval=DAY, cutoff=NOW).facts
    eligible = {r.metric: r for r in facts}
    assert "price return" not in eligible
    assert eligible["spot price return"].value == D(spot_closes[1]) / spot_closes[0] - 1
    assert (
        eligible["derivatives price return"].value == D(futures_closes[1]) / futures_closes[0] - 1
    )
    assert {w.metric for w in eligible["spot price return"].revisions} == {"spot"}
    assert {w.metric for w in eligible["derivatives price return"].revisions} == {"last"}

    def score(label, evidence=facts):
        rule = next(r for r in REGISTRY if r.name == label)
        return evaluate(rule, evidence, NOW, historical_anchor=END)

    spot_heavy = score("Spot-heavy rising activity")
    futures_heavy = score("Derivatives-heavy rising activity")
    assert (spot_heavy.state, futures_heavy.state) == expected
    if spot_closes[1] < 100:
        assert any("spot price return -0.02" in item for item in spot_heavy.contradictory)
    if futures_closes[1] < 100:
        assert any("derivatives price return -0.03" in item for item in futures_heavy.contradictory)
    weakening = score("Rising prices / weakening spot activity")
    assert weakening.state == (
        "Supporting observable evidence" if spot_closes[1] > 100 else "Mixed evidence"
    )
    assert any("spot price return" in m for m in weakening.supported + weakening.contradictory)
    incomplete = tuple(r for r in facts if r.metric != "spot price return")
    assert score("Rising prices / weakening spot activity", incomplete).missing == (
        "spot price return",
    )
    incomplete = tuple(r for r in facts if r.metric != "derivatives price return")
    assert (
        "derivatives price return" in score("Falling prices / rising exposure", incomplete).missing
    )


def test_price_reference_label_requires_correct_raw_witnesses():
    before = obs("last", "100", stamp=END - DAY, unit="USDT")
    after = obs("last", "99", unit="USDT")
    with pytest.raises(ValueError, match="spot price return"):
        derive("spot price return", D("-.01"), SPOT, "fraction", DAY, END, (before, after), NOW)
    with pytest.raises(ValueError, match="Unregistered"):
        derive("price return", D("-.01"), FUTURES, "fraction", DAY, END, (before, after), NOW)


def test_archive_decimal_and_timestamp_schema_reorders_and_preserves_measurement():
    start = datetime(2026, 11, 30, tzinfo=UTC)
    body, check = packaged(
        "ETH",
        "positioning",
        "2026-11-30",
        [
            ARCHIVE_CSV["positioning"],
            (
                "2026-11-30 00:05:00",
                "ETHUSDT",
                "101.12345678",
                "1040.23",
                "1.7",
                "1.15",
                "1.5",
                "0.7",
            ),
            (
                "2026-11-30 00:00:00",
                "ETHUSDT",
                "100.12345678",
                "1020.21",
                "1.5",
                "1.11",
                "1.3",
                "0.9",
            ),
        ],
    )
    sample = archive_sample(
        body, NOW, "ETH", "positioning", "2026-11-30", origin="imported", checksum=check
    )
    quantities = sample.metric("reported open interest quantity")
    assert [(x.clock.observed, x.clock.source_observed, x.value, x.unit) for x in quantities] == [
        (start, start, D("100.12345678"), "ETH"),
        (start + timedelta(minutes=5), start + timedelta(minutes=5), D("101.12345678"), "ETH"),
    ]
    assert [r.value for r in sample.metric("top-trader position ratio")] == [D("1.11"), D("1.15")]
    assert all(r.unit == "USDT" for r in sample.metric("reported open interest notional"))
    wrong = b"0" * 64 + b"  ETHUSDT-metrics-2026-11-30.zip"
    with pytest.raises(ValueError, match="digest or identity"):
        archive_sample(
            body, NOW, "ETH", "positioning", "2026-11-30", origin="imported", checksum=wrong
        )


def test_futures_header_import_preserves_inclusive_close_and_exclusive_boundary():
    header = (
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
        "count",
        "taker_buy_volume",
        "taker_buy_quote_volume",
        "ignore",
    )
    body, check = packaged("ETH", "futures daily", "2026-11", [header, bar(END, 102, 130, 80)])
    archive = archive_sample(
        body, NOW, "ETH", "futures daily", "2026-11", origin="imported", checksum=check
    )
    (row,) = archive.metric("last")
    assert row.clock.observed == END and row.value == D("102")
    assert row.revisions[0].source_observed == END - timedelta(milliseconds=1)
    assert row.clock.available == NOW
    assert row.clock.published is None


def test_funding_numeric_epoch_retains_millisecond_jitter_on_genuine_schema_fixture():
    stamp = int(END.timestamp() * 1000)
    body, check = packaged(
        "ETH",
        "funding",
        "2026-11",
        [ARCHIVE_CSV["funding"], (stamp + 173, 8, "-0.00003126")],
    )
    archive = archive_sample(
        body, NOW, "ETH", "funding", "2026-11", origin="imported", checksum=check
    )
    (row,) = archive.metric("settled funding")
    assert row.clock.observed == END and row.interval == H8
    assert row.revisions[0].source_observed == END + timedelta(milliseconds=173)
    assert row.value == D("-0.00003126") and archive.expected == 90
