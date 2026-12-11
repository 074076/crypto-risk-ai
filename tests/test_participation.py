"""Independent Phase 05 finance, provider and temporal contract checks."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from cryptorisk.models import ErrorCode
from cryptorisk.participation.activity import (
    ForcedOrder,
    Trade,
    liquidation_activity,
    small_trade_activity,
)
from cryptorisk.participation.contracts import (
    DAY,
    Clock,
    Instrument,
    Kind,
    Observation,
    Receipt,
    asof,
    number,
)
from cryptorisk.participation.derivatives import (
    concentration,
    cumulative,
    exposure,
    funding_payment,
    funding_summary,
    funding_total,
    maturity_curve,
    normalize_funding,
    open_interest_change,
    percentile,
    positioning_ratio,
    premium,
    taker_volume,
    turnover_ratio,
)
from cryptorisk.participation.disclosures import COT_FIELDS, cot_asof, cot_import
from cryptorisk.participation.evidence import REGISTRY, evaluate
from cryptorisk.participation.institutional import (
    PRODUCTS,
    Filing,
    FundReport,
    Positioning,
    estimated_flow,
    filings_asof,
    fund_aggregation,
    share_flow,
)
from cryptorisk.participation.sources import (
    VisionResearch,
    archive_sample,
    archive_url,
    instrument,
    parse_spot,
)

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
H8 = timedelta(hours=8)
LINEAR = instrument("BTC", futures=True)
SPOT = instrument("BTC")
INVERSE = Instrument(
    "XBTUSD", "BitMEX", "BTC", "USD", "BTC", "BTC", Kind.INVERSE, D(100), "contracts"
)
SOURCE = Receipt("fixture", "synthetic", "fixture", NOW, "hash")


def observation(
    metric, value, *, at=NOW, interval=DAY, contract=LINEAR, unit="fraction", source=SOURCE
):
    return Observation(
        metric, contract, Clock(at, source, f"{metric}/{at.isoformat()}"), D(value), unit, interval
    )


def test_funding_finance_expected_values_and_direction():
    assert normalize_funding("0.0001", H8) == (D("0.0003"), D("0.1095"))
    assert funding_payment(LINEAR, 2, 5000, "0.0001", long=True) == -1
    assert funding_payment(LINEAR, 2, 5000, "0.0001", long=False) == 1
    assert funding_payment(LINEAR, 2, 5000, "-0.0001", long=True) == 1
    assert funding_total(LINEAR, ((2, 5000, "0.0001"), (4, 6000, "-0.0002")), long=True) == D("3.8")
    assert funding_payment(INVERSE, 100, 50_000, "0.0001", long=True) == D("-0.00002")
    with pytest.raises(ValueError, match="conversion"):
        funding_payment(replace(LINEAR, settlement="USD"), 2, 5000, "0.0001", long=True)


def test_inverse_and_linear_contract_faces_are_not_interchangeable():
    linear = replace(LINEAR, multiplier=D("0.01"), quantity_unit="contracts")
    e = exposure(linear, 10, 50_000)
    assert (e.contracts, e.base, e.quote) == (10, D("0.1"), 5000)
    e = exposure(INVERSE, 10, 50_000)
    assert (e.contracts, e.base, e.quote) == (10, D("0.02"), 1000)
    with pytest.raises(ValueError):
        replace(INVERSE, multiplier=0)
    with pytest.raises(ValueError):
        expose = replace(INVERSE, settlement="USD")
        exposure(expose, 10, 50_000)


def test_oi_valuation_bridge_and_inverse_constant_quote_face():
    r = open_interest_change(LINEAR, 100, 50_000, 100, 55_000)
    assert (r.initial.quote, r.final.quote, r.quantity_change, r.valuation_change, r.quote_pct) == (
        5_000_000,
        5_500_000,
        0,
        500_000,
        D("0.10"),
    )
    r = open_interest_change(LINEAR, 100, 50_000, 110, 55_000)
    assert (r.quantity_contribution, r.valuation_change, r.quote_change) == (
        550_000,
        500_000,
        1_050_000,
    )
    r = open_interest_change(INVERSE, 100, 50_000, 100, 55_000)
    assert r.quantity_change == r.quote_change == 0 and r.final.base < r.initial.base
    assert open_interest_change(LINEAR, 0, 100, 100, 100).quote_pct is None


def test_futures_premium_annualization_and_curve():
    spot = observation("spot", 100, contract=SPOT, unit="USDT")
    a = replace(LINEAR, kind=Kind.DATED, expiry=NOW + DAY * 30)
    f = observation("last", 102, contract=a, unit="USDT")
    p, annual = premium(f, spot, NOW)
    assert p == D("0.02")
    assert annual == pytest.approx(D("0.2433333333333333333333333333"))
    perpetual = replace(f, instrument=LINEAR)
    assert premium(perpetual, spot, NOW) == (D(".02"), None)
    later = replace(f, instrument=replace(a, expiry=NOW + DAY * 60), value=D(105))
    assert maturity_curve(((f, spot), (later, spot)), NOW)[1] == "Contango candidate"
    assert (
        maturity_curve(((f, spot), (replace(later, value=D(98)), spot)), NOW)[1]
        == "Backwardation candidate"
    )


@pytest.mark.parametrize("change", ["currency", "expired", "near expiry", "stale", "unavailable"])
def test_basis_rejects_ineligible_market_clocks_and_denominations(change):
    spot = observation("spot", 100, contract=SPOT, unit="USDT")
    f = observation(
        "last", 102, contract=replace(LINEAR, kind=Kind.DATED, expiry=NOW + DAY * 30), unit="USDT"
    )
    if change == "currency":
        spot = replace(spot, instrument=replace(SPOT, quote="USD"), unit="USD")
    elif change in {"expired", "near expiry"}:
        f = replace(
            f,
            instrument=replace(
                f.instrument, expiry=NOW + timedelta(hours=3 if change == "near expiry" else -3)
            ),
        )
    elif change == "stale":
        spot = replace(spot, clock=replace(spot.clock, observed=NOW - DAY))
    else:
        spot = replace(
            spot, clock=replace(spot.clock, receipt=replace(SOURCE, retrieved=NOW + DAY))
        )
    with pytest.raises(ValueError):
        premium(f, spot, NOW)


def test_positioning_and_taker_denominators():
    assert positioning_ratio(".60", ".40", population="venue accounts", basis="accounts") == D(
        "1.5"
    )
    assert positioning_ratio(11, 0, population="top-trader positions", basis="positions") is None
    with pytest.raises(ValueError):
        positioning_ratio(60, 40, population="", basis="all money")
    sample = taker_volume(60, 40)
    assert (sample.total, sample.signed, sample.imbalance, sample.sell_fraction) == (
        100,
        20,
        D(".2"),
        D(".4"),
    )
    assert taker_volume(0, 0).imbalance is None


def test_cumulative_gaps_and_funding_interval_changes():
    rows = tuple(
        observation("settled funding", rate, at=NOW - H8 * i, interval=H8)
        for i, rate in ((5, ".01"), (4, "-.02"), (2, ".03"), (1, ".04"))
    )
    assert [v for _, v in cumulative(rows, NOW)] == [D(".01"), D("-.01"), D(".03"), D(".07")]
    change = observation("settled funding", "-.01", interval=timedelta(hours=4))
    summary = funding_summary((*rows, change), NOW)
    assert (summary[0], summary[1], summary[3], summary[4]) == (change, D("-.01"), 1, 3)
    wrong = observation("predicted funding", ".01", interval=H8)
    with pytest.raises(ValueError):
        cumulative((wrong,), NOW)
    with pytest.raises(ValueError):
        cumulative((rows[0], rows[0]), NOW)
    volume = tuple(
        observation("signed taker volume", value, at=NOW - i * DAY, unit="USDT")
        for i, value in ((4, 20), (3, -10), (1, 7))
    )
    assert [v for _, v in cumulative(volume, NOW)] == [20, 10, 7]


def test_turnover_and_hhi_use_covered_venue_and_quote_denominators():
    spot = observation("turnover", 100, contract=SPOT, unit="USDT")
    future = observation("turnover", 240, unit="USDT")
    assert turnover_ratio(spot, future, NOW) == D("2.4")
    with pytest.raises(ValueError):
        turnover_ratio(spot, replace(future, interval=H8), NOW)
    with pytest.raises(ValueError):
        turnover_ratio(spot, replace(future, unit="BTC"), NOW)
    venues = tuple(
        replace(future, instrument=replace(LINEAR, venue=name), value=D(x))
        for name, x in (("a", 50), ("b", 30), ("c", 20))
    )
    shares, hhi, effective, missing = concentration(
        venues, NOW, expected_venues={"a", "b", "c", "d"}
    )
    assert shares == {"a": D(".5"), "b": D(".3"), "c": D(".2")}
    assert hhi == D(".38") and effective == pytest.approx(D("2.631578947368421"))
    assert missing == {"d"}
    assert concentration(venues[:1], NOW, expected_venues={"a", "b"}) is None
    with pytest.raises(ValueError):
        concentration((*venues, venues[0]), NOW, expected_venues={"a", "b", "c"})


def test_publication_and_availability_cutoffs_do_not_replace_observation_times():
    base = NOW - DAY
    published = NOW - timedelta(hours=4)
    first = observation(
        "report", 1, at=base, source=replace(SOURCE, retrieved=NOW - timedelta(hours=3))
    )
    first = replace(first, clock=replace(first.clock, published=published))
    new = replace(first, value=D(2), clock=Clock(base, SOURCE, "revision-2", published))
    assert asof((new, first), NOW - timedelta(hours=1), max_age=DAY) == first
    assert asof((first, new), NOW, max_age=DAY) == new
    assert asof((first, new), NOW, max_age=timedelta(hours=4)) is None
    assert not first.clock.visible(published - timedelta(seconds=1), retrospective=True)
    assert first.clock.visible(published, retrospective=True)
    reported = observation("test", 2, at=NOW - DAY)
    past = tuple(observation("test", v, at=NOW - i * DAY) for i, v in ((2, 1), (3, 2), (4, 4)))
    assert percentile(reported, past, NOW, minimum=3) == D(".5")


def test_etf_flow_split_distributions_and_calendar_completeness():
    assert estimated_flow(100_000_000, 110_000_000, ".10") == 0
    assert estimated_flow(100_000_000, 115_000_000, ".10") == 5_000_000
    assert estimated_flow(100, 105, ".10", cash_distributions=5) == 0
    assert share_flow(100, 210, 20, split_factor=2) == 200
    with pytest.raises(ValueError):
        estimated_flow(100, 105, ".1", same_currency=False)
    product = PRODUCTS[0]
    d = date(2026, 12, 10)
    first = FundReport(product, Clock(NOW - DAY, SOURCE, "fund"), d, "reported", D(25))
    result, missing = fund_aggregation((first,), [product], [d, d - timedelta(days=1)], NOW)
    assert result is None and missing == {(product, d - timedelta(days=1))}
    second = replace(first, day=d - timedelta(days=1), kind="estimated AUM")
    with pytest.raises(ValueError):
        fund_aggregation((first, second), [product], [d, second.day], NOW)


def test_filing_amendment_cannot_rewrite_prior_cutoff():
    prior = NOW - 4 * DAY
    a = Filing(
        "issuer",
        "IBIT",
        "original",
        "13F",
        prior.date(),
        Clock(prior, replace(SOURCE, retrieved=prior + DAY), "filing", prior + DAY),
        D(40),
        D(300),
        "USD",
        "fund shares",
    )
    b = replace(
        a,
        accession="amended",
        supersedes=a.accession,
        quantity=D(20),
        clock=Clock(prior, SOURCE, "amendment", NOW - DAY),
    )
    assert filings_asof((b, a), NOW - 2 * DAY) == (a,)
    assert filings_asof((b, a), NOW) == (b,)
    with pytest.raises(ValueError):
        filings_asof((replace(b, supersedes="missing"), a), NOW)


def test_cot_known_multiplier_and_publication_lag():
    contract = Instrument(
        "BTC book", "CME", "BTC", "USD", "USD", "USD", Kind.FUTURES_BOOK, D(5), "contracts"
    )
    stamp = NOW - 4 * DAY
    row = Positioning(
        contract,
        Clock(stamp, SOURCE, "cot", NOW - DAY),
        "TFF futures only",
        "asset manager",
        D(1000),
        D(700),
        D(100),
        D(1200),
    )
    assert row.net == 300 and row.net_base == 1500 and row.relative_oi == D(".25")
    assert cot_asof((row,), NOW - timedelta(minutes=1)) == ()
    assert cot_asof((row,), NOW) == (row,)
    assert replace(row, report_type="TFF futures and options").net_base is None


def test_official_cot_import_checks_contract_and_does_not_invent_publication():
    fields = {key: "20" for group in COT_FIELDS.values() for key in group if key}
    fields.update(
        cftc_contract_market_code="133741",
        market_and_exchange_names="BITCOIN - CHICAGO MERCANTILE EXCHANGE",
        report_date_as_yyyy_mm_dd="2026-12-08T00:00:00.000",
        open_interest_all="180",
        futonly_or_combined="FutOnly",
        id="fixture-133741-20261208",
    )
    rows = cot_import(json.dumps([fields]).encode(), NOW, official_futures_only=True)
    assert len(rows) == 5 and all(r.net_base is None and r.clock.published is None for r in rows)
    assert not cot_asof(rows, NOW - timedelta(seconds=1))
    fields["futonly_or_combined"] = "Combined"
    with pytest.raises(ValueError):
        cot_import(json.dumps([fields]).encode(), NOW, official_futures_only=True)


def test_sample_trade_categories_and_forced_order_cumulative_updates():
    t1 = Trade(
        SPOT, Clock(NOW - timedelta(hours=1), SOURCE, "trade1"), "10", D(100), D(".1"), "buy"
    )
    t2 = replace(t1, event_id="11", price=D(500), quantity=D(1), side="sell")
    sample = small_trade_activity((t1, t2), NOW, NOW - DAY, NOW, 20)
    assert sample["small trades"] == 1 and sample["small quote turnover"] == 10
    assert sample["median quote size"] == 255 and sample["sample only"]
    with pytest.raises(ValueError):
        small_trade_activity((t1, t1), NOW, NOW - DAY, NOW, 20)
    old = ForcedOrder(LINEAR, Clock(NOW - 3 * DAY, SOURCE, "one"), "L", "sell", D(1), D(100), True)
    update = replace(
        old,
        clock=Clock(NOW - timedelta(hours=1), SOURCE, "two"),
        executed_quantity=D(3),
        average_price=D(120),
    )
    pending = replace(update, event_id="P", executed_quantity=D(0))
    tally, sampled = liquidation_activity((old, update, update, pending), NOW, NOW - DAY, NOW)
    assert sampled and tally["long"] == {
        "orders": 1,
        "native quantity": D(2),
        "quote notional": D(260),
    }
    assert tally["short"]["orders"] == 0
    with pytest.raises(ValueError):
        liquidation_activity((old, update, replace(update, order_side="buy")), NOW, NOW - DAY, NOW)


def test_mixed_or_missing_evidence_cannot_establish_crowding_or_a_squeeze():
    crowd = next(d for d in REGISTRY if d.name == "Crowded long")
    exposure_row = observation("OI quantity change", ".04")
    funding = observation("daily funding", "0")
    premium_row = observation("premium", ".02")
    assert evaluate(crowd, (exposure_row, funding, premium_row), NOW).state == "Mixed evidence"
    assert (
        evaluate(crowd, (exposure_row, replace(funding, interval=H8)), NOW).state
        == "Insufficient evidence"
    )
    squeeze = next(d for d in REGISTRY if d.name == "Observed squeeze candidate")
    assert (
        evaluate(squeeze, (observation("derivatives price return", "-.05"),), NOW).state
        == "Limited evidence"
    )
    assert "short liquidation execution notional" in evaluate(squeeze, (), NOW).missing


def _zip(name, text):
    dest = BytesIO()
    with ZipFile(dest, "w") as handle:
        handle.writestr(name, text)
    return dest.getvalue()


def test_archive_import_fixed_path_receipt_duplicate_and_wrong_unit():
    _, name = archive_url("BTC", "funding", "2026-11")
    header = "calc_time,funding_interval_hours,last_funding_rate\n"
    body = header + "2026-11-03 00:00:00,8,0.0001\n2026-11-03 08:00:00,8,-0.0002\n"
    sample = archive_sample(_zip(name, body), NOW, "BTC", "funding", "2026-11", origin="imported")
    assert sample.receipt.origin == "imported" and sample.receipt.retrieved == NOW
    assert [row.value for row in sample.metric("settled funding")] == [D(".0001"), D("-.0002")]
    assert all(r.clock.published is None for r in sample.rows)
    for bad in (
        _zip("../" + name, body),
        _zip(name, body + "2026-11-03 08:00:00,8,0.01\n"),
        _zip(name, body.replace(",8,", ",0,")),
        _zip(name, body.replace("11-03", "12-03")),
    ):
        with pytest.raises(ValueError):
            archive_sample(bad, NOW, "BTC", "funding", "2026-11", origin="imported")


def test_archive_positioning_keeps_witnesses_and_populations_separate():
    _, name = archive_url("ETH", "positioning", "2026-12-08")
    header = (
        "create_time,symbol,sum_open_interest,sum_open_interest_value,"
        "count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,"
        "count_long_short_ratio,sum_taker_long_short_vol_ratio"
    )
    payload = chr(10).join((header, "2026-12-08 00:05:00,ETHUSDT,100,500000,1.5,0.9,1.25,1.10"))
    sample = archive_sample(
        _zip(name, payload), NOW, "ETH", "positioning", "2026-12-08", origin="imported"
    )
    assert sample.expected == 288
    assert sample.metric("reported open interest quantity")[0].unit == "ETH"
    assert sample.metric("reported open interest notional")[0].unit == "USDT"
    assert sample.metric("top-trader account ratio")[0].value == D("1.5")
    assert sample.metric("top-trader position ratio")[0].population == "top-trader positions"
    with pytest.raises(ValueError):
        archive_sample(
            _zip(name, payload.replace("ETHUSDT", "BTCUSDT")),
            NOW,
            "ETH",
            "positioning",
            "2026-12-08",
            origin="imported",
        )


def test_daily_taker_conservation_and_unclosed_bar_rejection():
    def daily(opened, buy):
        stamp = int(opened.timestamp() * 1000)
        return [
            stamp,
            "100",
            "120",
            "90",
            "105",
            "1",
            stamp + 86400000 - 1,
            "100",
            2,
            "0.6",
            buy,
            "0",
        ]

    today = NOW.replace(hour=0)
    payload = json.dumps([daily(today - DAY, "60"), daily(today, "10")]).encode()
    sample = parse_spot(payload, NOW, "BTC", "spot daily")
    assert len(sample.metric("turnover")) == 1
    assert next(r for r in sample.metric("taker sell") if r.unit == "USDT").value == 40
    assert next(r for r in sample.metric("signed taker volume") if r.unit == "USDT").value == 20
    with pytest.raises(ValueError):
        parse_spot(json.dumps([daily(today - DAY, "101")]).encode(), NOW, "BTC", "spot daily")


def _trade_json():
    return [
        {
            "id": 1,
            "price": "100",
            "qty": "0.2",
            "quoteQty": "20",
            "isBuyerMaker": True,
            "time": int((NOW - timedelta(seconds=1)).timestamp() * 1000),
        }
    ]


def test_spot_trade_schema_attestation_and_provider_quota(tmp_path):
    calls = []

    def send(req):
        calls.append(req)
        return httpx.Response(200, json=_trade_json())

    svc = VisionResearch(tmp_path, clock=lambda: NOW, transport=httpx.MockTransport(send))
    assert svc.read("BTC", "spot trades") == (None, ErrorCode.UNAPPROVED)
    sample, error = svc.read("BTC", "spot trades", permitted=True)
    assert error is None and sample.trades[0].side == "sell"
    assert calls[0].url.host == "data-api.binance.vision"
    assert svc.read("BTC", "spot trades", permitted=True)[0] is sample
    assert svc.read("ETH", "spot trades", permitted=True) == (None, ErrorCode.COOLDOWN)
    assert len(calls) == 1
    values = _trade_json()
    for payload in (
        values + values,
        [dict(values[0], quoteQty="100")],
        [dict(values[0], time=int((NOW + DAY).timestamp() * 1000))],
    ):
        with pytest.raises(ValueError):
            parse_spot(json.dumps(payload).encode(), NOW, "BTC", "spot trades")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e309", "1e-300", True, "bad"])
def test_invalid_or_unsafe_values(value):
    with pytest.raises(ValueError):
        number(value)


def test_application_fixture_remains_explicit_and_local():
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "app.py", default_timeout=15
    ).run()
    next(widget for widget in app.radio if widget.label == "Data mode").set_value(
        "Market Participation Intelligence"
    ).run()
    assert not app.exception
    next(widget for widget in app.radio if widget.label == "Research data").set_value(
        "Synthetic demonstration"
    ).run()
    assert not app.exception
    assert any("Synthetic demonstration" in w.value for w in app.warning)
    assert any(m.value == "10.95%" for m in app.metric)
