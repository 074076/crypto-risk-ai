"""Independent macro and legislative regression fixtures."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal as D

import httpx
import pytest

from cryptorisk.macro.analytics import (
    RULES,
    FxFix,
    PolicyDecision,
    Release,
    annualize,
    basis_points,
    convert,
    credit_spread,
    derive,
    evaluate,
    fed_midpoint,
    fisher,
    liquidity_proxy,
    monetary_total,
    proportional,
    sahm_reference,
    spread,
    treasury_spread,
)
from cryptorisk.macro.contracts import Basis, Book, Dataset, Observation, Receipt, dated_boundary
from cryptorisk.macro.events import (
    BILLS,
    GPO_RIGHTS,
    Event,
    Status,
    event_view,
    events_from_service,
    read_bill,
)
from cryptorisk.macro.markets import (
    Instrument,
    Mark,
    aligned_returns,
    association,
    event_reaction,
    multivariate,
    performance_difference,
    session_close,
)
from cryptorisk.macro.registry import SERIES
from cryptorisk.macro.sources import MAX_BYTES, PublicService, read_archive
from cryptorisk.onchain.contracts import DAY

NOW = datetime(2026, 6, 1, tzinfo=UTC)
JAN = date(2024, 1, 1)
WED = date(2024, 1, 17)
KEY = "UNRATE"


def _row(
    key, value, day=JAN, *, clock=NOW, mint=None, expire=None, publication=None, origin="fixture"
):
    spec = SERIES[key]
    receipt = Receipt(clock, spec.source, "0" * 64, origin, spec.rights, origin == "imported")
    return Observation(
        spec,
        day,
        D(value) if value is not None else None,
        receipt,
        publication,
        mint,
        expire,
        withdrawn=value is None,
    )


def _collection(*parts):
    book = Book()
    for part in parts:
        book = book.add(part, permitted=True)
    return book


def _set(*rows, mode="snapshot", missing=()):
    first = rows[0]
    return Dataset(first.spec, first.receipt, tuple(rows), mode, frozenset(missing))


def instant(y, m, d, hour=0):
    return datetime(y, m, d, hour, tzinfo=UTC)


def test_vintage_asof_initial_revised_and_actual_acquisition_are_separate():
    first = _row(KEY, "3.2", mint=date(2024, 2, 13), expire=date(2024, 3, 14))
    next_ = _row(KEY, "3.0", mint=date(2024, 3, 15), expire=date.max)
    book = _collection(_set(first, next_, mode="vintages"))
    assert book.view(KEY, instant(2024, 2, 20), Basis.PUBLIC, permitted=True).observations == (
        first,
    )
    assert book.view(KEY, instant(2024, 3, 20), Basis.PUBLIC, permitted=True).observations == (
        next_,
    )
    assert book.view(KEY, instant(2024, 3, 15, 18), Basis.PUBLIC, permitted=True).observations == (
        first,
    )
    assert book.view(KEY, instant(2024, 3, 20), Basis.RECORDED, permitted=True).observations == ()
    assert book.view(KEY, NOW, Basis.RECORDED, permitted=True).observations == (next_,)


def test_delayed_exact_publication_cannot_appear_in_an_earlier_public_view():
    first = _row(KEY, "4.1", mint=date(2024, 2, 13), publication=instant(2024, 2, 14, 15))
    book = _collection(_set(first, mode="vintages"))
    assert book.view(KEY, instant(2024, 2, 14, 14), Basis.PUBLIC, permitted=True).observations == ()
    assert book.view(KEY, instant(2024, 2, 14, 15), Basis.PUBLIC, permitted=True).observations == (
        first,
    )
    assert dated_boundary(date(2024, 3, 9), "America/New_York") == instant(2024, 3, 10, 5)
    assert dated_boundary(date(2024, 3, 10), "America/New_York") == instant(2024, 3, 11, 4)

    initial = _row(KEY, "4.1", publication=instant(2024, 2, 14, 15), clock=NOW + DAY)
    correction = _row(KEY, "3.9", publication=instant(2024, 3, 14, 15))
    revisions = _collection(*(_set(row, mode="partial") for row in (initial, correction)))
    assert revisions.view(KEY, NOW, Basis.RECORDED, permitted=True).observations == (correction,)
    assert revisions.view(KEY, NOW + DAY, Basis.RECORDED, permitted=True).observations == (
        correction,
    )
    assert revisions.view(KEY, instant(2024, 2, 15), Basis.PUBLIC, permitted=True).observations == (
        initial,
    )


def test_full_snapshots_keep_a_b_a_revisions_and_withhold_missingness():
    first = _row(KEY, "3.2")
    revised = _row(KEY, "3.0", clock=NOW + DAY)
    restored = _row(KEY, "3.2", clock=NOW + 2 * DAY)
    book = _collection(*(_set(r) for r in (first, revised, restored)))
    for i, r in enumerate((first, revised, restored)):
        assert book.view(KEY, NOW + i * DAY, Basis.LATEST, permitted=True).observations == (r,)
    assert first.identity != restored.identity
    canceled = _row(KEY, None, clock=NOW + 3 * DAY)
    withdrew = book.add(_set(canceled, mode="partial"), permitted=True)
    assert withdrew.view(KEY, NOW + 3 * DAY, Basis.LATEST, permitted=True).observations == ()
    later = _row(KEY, "3.1", date(2024, 2, 1), clock=NOW + 3 * DAY)
    uncertain = book.add(_set(later), permitted=True)
    view = uncertain.view(KEY, NOW + 3 * DAY, Basis.LATEST, permitted=True)
    assert view.observations == (later,) and view.ambiguous == {JAN}
    assert uncertain.view(KEY, NOW + 3 * DAY, Basis.LATEST, permitted=False).observations == ()
    with pytest.raises(ValueError, match="permission"):
        uncertain.add(_set(canceled), permitted=False)


def test_same_time_conflict_and_synthetic_mixing_are_withheld():
    first = _row(KEY, "3.2")
    rival = _row(KEY, "3.0")
    with pytest.raises(ValueError, match="same-time"):
        _collection(_set(first, mode="partial"), _set(rival, mode="partial")).view(
            KEY, NOW, Basis.LATEST, permitted=True
        )
    with pytest.raises(ValueError, match="synthetic"):
        _collection(_set(first), _set(_row(KEY, "3.0", origin="direct"))).view(
            KEY, NOW, Basis.LATEST, permitted=True
        )


def test_public_vintage_withdrawal_then_restoration_keeps_initial_history():
    versions = (
        _row(KEY, "3.2", mint=date(2024, 2, 13), expire=date(2024, 3, 14)),
        _row(KEY, None, mint=date(2024, 3, 15), expire=date(2024, 4, 14)),
        _row(KEY, "3.2", mint=date(2024, 4, 15), expire=date.max),
    )
    book = _collection(_set(*versions, mode="vintages"))
    actual = [
        book.view(KEY, instant(2024, i, 20), Basis.PUBLIC, permitted=True).observations
        for i in (2, 3, 4)
    ]
    assert actual == [(versions[0],), (), (versions[2],)]


def test_fed_target_interval_midpoints_and_cut_are_exact():
    lower, upper = (_row(k, v) for k, v in (("DFEDTARL", "4.25"), ("DFEDTARU", "4.50")))
    assert fed_midpoint(lower, upper) == D("4.375")
    policy = PolicyDecision(
        "Federal Reserve",
        "target range",
        (D("4.25"), D("4.50")),
        (D("4"), D("4.25")),
        instant(2024, 9, 18, 18),
        instant(2024, 9, 19),
        NOW,
    )
    assert policy.action == "Cut" and policy.change_bp == D("-25")
    with pytest.raises(ValueError, match="framework"):
        replace(policy, institution="European Central Bank")
    with pytest.raises(ValueError, match="inverted"):
        fed_midpoint(replace(lower, value=D(5)), upper)


def test_wednesday_proxy_units_and_proportional_transformations():
    records = tuple(
        _row(k, v, WED)
        for k, v in (
            ("WALCL", "7000000000000"),
            ("WDTGAL", "800000000000"),
            ("RRPONTSYD", "200000000000"),
        )
    )
    assert liquidity_proxy(*records) == D("6000000000000")
    with pytest.raises(ValueError, match="dates"):
        liquidity_proxy(*records[:2], replace(records[-1], day=WED + DAY))
    assert proportional(103, 100) == D(".03")
    assert annualize(".003", 12).quantize(D(".0001")) == D(".0366")
    assert annualize(".01", 4) == D(".04060401")


def test_treasury_spread_and_fisher_real_rate_units_are_distinct():
    exact, approx = fisher(5, 3)
    assert exact.quantize(D(".000001")) == D(".019417") and approx == D(".02")
    assert spread("4.0", "4.5") == (D("-.5"), D("-50"))
    assert treasury_spread(_row("DGS10", "4", WED), _row("DGS2", "4.5", WED)) == (
        D("-.5"),
        D("-50"),
    )
    assert basis_points("-.25") == D("-25")
    with pytest.raises(ValueError):
        treasury_spread(_row("DGS10", "4", WED), _row("DFII10", "2", WED))
    assert credit_spread(
        "5.25",
        "4.00",
        credit_tenor="10Y",
        government_tenor="10Y",
        credit_currency="USD",
        government_currency="USD",
    ) == (D("1.25"), D("125"))
    with pytest.raises(ValueError):
        credit_spread(
            5,
            4,
            credit_tenor="10Y",
            government_tenor="2Y",
            credit_currency="USD",
            government_currency="USD",
        )


def test_dated_fx_and_incompatible_monetary_definitions():
    when = instant(2024, 1, 17)
    fix = FxFix("EUR", "USD", D("1.10"), when, when, "fixture", "test")
    assert convert(10, "EUR", "USD", fix, when, when) == D(11)
    with pytest.raises(ValueError, match="stale"):
        convert(10, "EUR", "USD", fix, when + 2 * DAY, when + 2 * DAY)
    with pytest.raises(ValueError, match="definitions"):
        monetary_total((_row("M1SL", 1000), _row("M2SL", 2000)), "USD", {}, NOW, NOW)


def test_consensus_requires_pre_release_witness_and_original_actual():
    stamp = instant(2024, 2, 13, 14)
    actual = _row(KEY, "3.2", publication=stamp)
    old = _row(KEY, "3.1", date(2023, 12, 1))
    assert Release(actual, None, previous=old).previous_change == D(".1")
    assert Release(actual, None, previous=old).surprise is None
    assert Release(
        actual,
        stamp,
        consensus=D("3.0"),
        consensus_receipt=stamp - DAY,
        consensus_source="fixture survey",
        first_release_verified=True,
    ).surprise == D(".2")
    with pytest.raises(ValueError, match="pre-release"):
        Release(
            actual,
            stamp,
            consensus=D("3.0"),
            consensus_receipt=stamp + DAY,
            consensus_source="fixture survey",
            first_release_verified=True,
        )
    with pytest.raises(ValueError, match="original"):
        Release(
            actual,
            stamp,
            consensus=D("3.0"),
            consensus_receipt=stamp - DAY,
            consensus_source="fixture survey",
        )


def test_sahm_reference_needs_full_public_vintage_window():
    observations = tuple(
        _row(
            KEY,
            "4.0" if i < 12 else "4.6",
            day=date(2024 + i // 12, i % 12 + 1, 1),
            mint=date(2025, 5, 1),
        )
        for i in range(15)
    )
    assert sahm_reference(observations, NOW) == D(".6")
    with pytest.raises(ValueError):
        sahm_reference(observations, NOW - 500 * DAY)
    with pytest.raises(ValueError):
        sahm_reference(observations[:-1], NOW)


def _mark(instrument, close, value, *, synthetic=True):
    return Mark(instrument, close, D(value), max(close, NOW), "revision-" + str(close), synthetic)


BTC = Instrument(
    "fix-btc", "BTC", "USD", "continuous UTC", "crypto reference", "price", "source", "fixture"
)
ETH = replace(BTC, identity="fix-eth", asset="ETH")


def test_calendars_handle_dst_weekend_holiday_and_absolute_alignment():
    dates = frozenset(
        {
            date(2024, 3, 8),
            date(2024, 3, 11),
            date(2024, 3, 12),
            date(2024, 3, 28),
            date(2024, 4, 1),
        }
    )
    with pytest.raises(ValueError, match="session"):
        session_close(date(2024, 3, 9), dates)
    with pytest.raises(ValueError, match="session"):
        session_close(date(2024, 3, 29), dates)
    pre = session_close(date(2024, 3, 8), dates)
    post = session_close(date(2024, 3, 11), dates)
    assert (pre.hour, post.hour) == (21, 20)
    equity = replace(ETH, kind="index", market="US cash session")
    a = (_mark(equity, pre, 100), _mark(equity, post, 103))
    misaligned = (_mark(BTC, pre.replace(hour=0), 100), _mark(BTC, post.replace(hour=0), 105))
    outcome = aligned_returns(a, misaligned, (pre, post), NOW)
    assert outcome.missing == 1 and not outcome.pairs
    b = (_mark(BTC, pre, 100), _mark(BTC, post, 105))
    assert aligned_returns(a, b, (pre, post), NOW).pairs == ((D(".03"), D(".05")),)


def test_cross_asset_alignment_excludes_mixed_returns_and_nonpositive_commodity():
    days = (NOW - 2 * DAY, NOW - DAY)
    a = tuple(_mark(BTC, d, 100) for d in days)
    b = tuple(_mark(replace(ETH, return_basis="total return"), d, 100) for d in days)
    with pytest.raises(ValueError, match="bases"):
        aligned_returns(a, b, days, NOW)
    oil = replace(ETH, kind="spot commodity")
    b = (_mark(oil, days[0], 100), _mark(oil, days[1], -37))
    assert aligned_returns(a, b, days, NOW).missing == 1
    b = (_mark(ETH, days[0], 100, synthetic=False), _mark(ETH, days[1], 115, synthetic=False))
    with pytest.raises(ValueError, match="provenance"):
        aligned_returns(a, b, days, NOW)


def test_independent_regression_correlation_and_singular_failures():
    result = association(tuple((D(x), D(y)) for x, y in ((1, 2), (2, 4), (3, 6))), reference=True)
    assert (result.pearson, result.spearman, result.intercept, result.slope) == (1, 1, 0, 2)
    with pytest.raises(ValueError, match="adequate"):
        association(tuple((D(x), D(y)) for x, y in ((1, 2), (2, 4), (3, 6))))
    with pytest.raises(ValueError, match="Constant"):
        association(((D(1), D(2)),) * 30)
    predictors = tuple((D(i), D(i % 3)) for i in range(30))
    outcomes = tuple(D(2) + 3 * x - 2 * y for x, y in predictors)
    fitted = multivariate(predictors, outcomes)
    assert abs(fitted.intercept - D(2)) < D("1e-40")
    assert abs(fitted.slopes[0] - D(3)) < D("1e-40")
    assert abs(fitted.slopes[1] + D(2)) < D("1e-40")
    with pytest.raises(ValueError, match="collinear"):
        multivariate(tuple((x, 2 * x) for x, _ in predictors), outcomes)


def _event(stamp=None, *, root="tax-bill", day=date(2024, 4, 1), status=Status.ENACTMENT):
    rc = Receipt(NOW, BILLS["117-hr-5376"].url, "9" * 64, "fixture", GPO_RIGHTS)
    return Event(
        root,
        status,
        "Synthetic tax proposal",
        "Independent reference",
        "United States",
        "Congress",
        "Fiscal policy",
        day,
        stamp,
        None,
        rc,
        True,
        ("Taxes",),
        "Synthetic",
    )


def test_action_lifecycle_and_deduplication_have_distinct_status_clocks():
    proposal = _event(status=Status.PROPOSAL, day=date(2024, 1, 10))
    law = _event(day=date(2024, 3, 1))
    implementation = replace(_event(status=Status.IMPLEMENTATION), effective=date(2024, 4, 1))
    timeline = event_view((proposal, law, law, implementation), NOW, permitted=True)
    assert [e.status for e in timeline] == [
        Status.PROPOSAL,
        Status.ENACTMENT,
        Status.IMPLEMENTATION,
    ]
    assert [e.action_day for e in timeline] == [
        date(2024, 1, 10),
        date(2024, 3, 1),
        date(2024, 4, 1),
    ]
    assert event_view(timeline, NOW, permitted=False) == ()
    with pytest.raises(ValueError, match="same-time"):
        event_view((law, replace(law, summary="Different")), NOW, permitted=True)


def test_after_hours_event_reactions_count_paths_and_confounds_without_causal_claims():
    stamp = instant(2024, 4, 1, 22)
    event = _event(stamp)
    entry = instant(2024, 4, 2)
    price = tuple(_mark(BTC, entry + i * DAY, 105 if i == 1 else 100) for i in range(-370, 8))
    earlier = _event(instant(2024, 3, 12), root="another", day=date(2024, 3, 12))
    report = event_reaction(event, price, NOW, horizon=1, confounds=(earlier,))
    assert report.outcome.start == entry and report.outcome.result == D(".05")
    assert report.eligible_mean == D(0) and report.excess == D(".05")
    assert report.candidates == len(report.benchmark) + sum(v for _, v in report.excluded) == 52
    assert dict(report.excluded)["confounded date"] == 1
    lost = tuple(p for p in price if p.close != entry + DAY)
    assert event_reaction(event, lost, NOW, horizon=1).outcome is None
    assert event_reaction(event, price, NOW, horizon=1, recorded=True).outcome is None
    exact, relative = performance_difference(D(".05"), D(".03"))
    assert exact == D(".02") and relative.quantize(D(".000001")) == D(".019417")


def test_date_only_action_does_not_use_same_day_or_immediately_next_utc_mark():
    event = _event()
    entry = instant(2024, 4, 3)
    path = tuple(_mark(BTC, entry + i * DAY, 100 + i) for i in range(-30, 8))
    report = event_reaction(event, path, NOW, horizon=1)
    assert report.outcome.start == entry
    assert any("date only" in warning for warning in report.warnings)


def test_bounded_fred_csv_admission_and_path_allowlisting(tmp_path):
    good = b"observation_date,CPIAUCSL\n2024-01-01,100.1\n2024-02-01,.\n2024-03-01,103.1\n"
    rows = read_archive(
        good, "CPIAUCSL", NOW, permitted=True, filename="CPIAUCSL.csv", attested=True
    )
    assert (
        rows.receipt.origin == "imported"
        and len(rows.rows) == 2
        and rows.missing == {date(2024, 2, 1)}
    )
    for bad in (good + b"2024-01-01,99\n", good.replace(b"103.1", b"NaN"), b"x" * (MAX_BYTES + 1)):
        with pytest.raises(ValueError):
            read_archive(bad, "CPIAUCSL", NOW, permitted=True)
    with pytest.raises(ValueError):
        read_archive(good, "PCEPI", NOW, permitted=True)
    called = []

    def sender(req):
        called.append(str(req.url))
        return httpx.Response(200, content=good)

    service = PublicService(tmp_path, clock=lambda: NOW, transport=httpx.MockTransport(sender))
    assert service.series("CPIAUCSL", permitted=False)[0] is None
    assert (
        service.fetch("FRED", "CPIAUCSL", "https://example.org", read_archive, permitted=True)[0]
        is None
    )
    assert not called
    assert service.series("CPIAUCSL", permitted=True)[0].receipt.origin == "direct"
    assert called == [SERIES["CPIAUCSL"].source]


def test_alfred_requires_complete_original_levels_and_rejects_overlap():
    records = [
        {
            "date": "2024-01-01",
            "value": "3.2",
            "realtime_start": "2024-02-13",
            "realtime_end": "2024-03-14",
        },
        {
            "date": "2024-01-01",
            "value": "3.0",
            "realtime_start": "2024-03-15",
            "realtime_end": "9999-12-31",
        },
    ]
    payload = {
        "realtime_start": "1776-07-04",
        "realtime_end": "9999-12-31",
        "output_type": 1,
        "units": "lin",
        "offset": 0,
        "count": 2,
        "observations": records,
    }

    def parse(body):
        return read_archive(
            json.dumps(body).encode(),
            KEY,
            NOW,
            permitted=True,
            filename="UNRATE-vintages.json",
            attested=True,
            vintages=True,
        )

    assert len(parse(payload).rows) == 2
    for bad in (
        payload | {"count": 3},
        payload | {"offset": 1},
        payload | {"realtime_start": "2024-03-15"},
        payload | {"observations": [records[0] | {"realtime_end": "2024-03-18"}, records[1]]},
    ):
        with pytest.raises(ValueError):
            parse(bad)


def test_wdi_and_compound_gdp_features_preserve_units_and_observed_permissions():
    text = (
        b"Year,Country.Name,Country.Code,Indicator.Code,Indicator.Value\n"
        b"2022,Japan,JPN,NY.GDP.MKTP.CN.AD,1000\n"
        b"2023,Japan,JPN,NY.GDP.MKTP.CN.AD,1100\n2024,Japan,JPN,NY.GDP.MKTP.CN.AD,NA\n"
    )
    archive = read_archive(text, "WDI_GDP_JPN", NOW, permitted=True)
    facts = derive({archive.spec.key: archive.rows})
    assert facts[0].value == D(".1") and archive.rows[0].spec.currency == "JPY"
    scope = (_row("GDPC1", 100), _row("GDPC1", 101, date(2024, 4, 1)))
    facts = derive({"GDPC1": scope})
    assert facts[1].value == D(".04060401")
    rule = next(one for one in RULES if one.name == "Real GDP expansion")
    signal = evaluate(rule, facts)
    assert signal.state == "Supported" and signal.witness.witnesses == scope
    weak = replace(facts[0], value=D("0.001"))
    assert evaluate(replace(rule, threshold=D("0.002")), (weak,)).state == "Mixed evidence"
    assert evaluate(rule, (replace(weak, value=D("-0.001")),)).state == "Contradicted"


def test_legislative_xml_admits_only_allowlisted_matching_official_records(tmp_path):
    def xml(number=5376):
        return (
            f"<billStatus><bill><number>{number}</number><type>HR</type><congress>117</congress>"
            "<title>Fixture</title><introducedDate>2021-01-01</introducedDate><actions>"
            "<item><text>Introduced in House</text><actionDate>2021-01-01</actionDate></item>"
            "<item><text>Became Public Law No: 117-169.</text><actionDate>2022-08-16</actionDate></item>"
            "<item><text>Became Public Law No: 117-169.</text><actionDate>2022-08-16</actionDate></item>"
            "</actions></bill></billStatus>"
        ).encode()

    def sender(request):
        assert str(request.url) == BILLS["117-hr-5376"].url
        return httpx.Response(200, content=xml())

    service = PublicService(tmp_path, clock=lambda: NOW, transport=httpx.MockTransport(sender))
    assert events_from_service(service, "117-hr-5376", permitted=False)[0] is None
    events, issue = events_from_service(service, "117-hr-5376", permitted=True)
    assert issue is None
    assert [event.status for event in events] == [Status.PROPOSAL, Status.ENACTMENT]
    assert all(event.receipt.acquired == NOW for event in events)
    for raw in (xml(89), b'<!DOCTYPE a [<!ENTITY x "example">]>' + xml(), xml()[:-5]):
        with pytest.raises(ValueError):
            read_bill(raw, "117-hr-5376", NOW, permitted=True)
