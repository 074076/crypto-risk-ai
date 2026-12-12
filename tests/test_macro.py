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
    derive_book,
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
    read_bill_snapshot,
    snapshot_view,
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
from cryptorisk.macro.sources import MAX_BYTES, PublicService, read_archive, read_batch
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
    assert evaluate(replace(rule, threshold=D("0.02")), facts).state == "Mixed evidence"
    assert evaluate(replace(rule, direction=-1), facts).state == "Contradicted"
    with pytest.raises(ValueError, match="reconstructed"):
        evaluate(rule, (replace(facts[0], value=D("0.001")),))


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


def test_fed_cut_does_not_persist_over_unchanged_days_or_missing_bounds():
    keys = ("DFEDTARL", "DFEDTARU")
    cut = date(2024, 1, 3)
    history = {
        key: tuple(
            _row(key, high if offset < 0 else low, cut + offset * DAY) for offset in range(-1, 20)
        )
        for key, high, low in zip(keys, ("4.25", "4.50"), ("4.00", "4.25"), strict=True)
    }

    def both(n):
        return {key: rows[:n] for key, rows in history.items()}

    easing = next(rule for rule in RULES if rule.name == "Fed easing")
    cut_facts = derive(both(2))
    assert evaluate(easing, cut_facts).witness.value == D("-0.25")
    plateau = derive(history)
    assert next(f for f in plateau if f.name == "Last observed Fed midpoint change").day == cut
    unchanged = evaluate(easing, plateau)
    assert unchanged.witness.value == D(0) and unchanged.state == "Mixed evidence"
    assert evaluate(easing, plateau, cutoff=NOW).state == "Historical evidence · stale at cutoff"
    assert evaluate(easing, derive({keys[0]: history[keys[0]]})).missing == ("Fed midpoint change",)
    misaligned = both(2)
    misaligned[keys[0]] = history[keys[0]][:3]
    assert evaluate(easing, derive(misaligned)).witness is None


def test_fed_uses_only_bounds_public_at_the_decision_cutoff():
    dates = (date(2024, 1, 3), date(2024, 1, 4))
    public = instant(2024, 1, 4, 15)
    rows = (
        _row("DFEDTARL", "4.25", dates[0], publication=public - DAY),
        _row("DFEDTARU", "4.50", dates[0], publication=public - DAY),
        _row("DFEDTARL", "4.00", dates[1], publication=public),
        _row("DFEDTARU", "4.25", dates[1], publication=public + DAY),
    )
    book = _collection(*(_set(row, mode="partial") for row in rows))
    rule = next(rule for rule in RULES if rule.name == "Fed easing")
    assert evaluate(rule, derive_book(book, public, Basis.PUBLIC, permitted=True)).witness is None
    both = derive_book(book, public + DAY, Basis.PUBLIC, permitted=True)
    assert (
        evaluate(rule, both, book=book, cutoff=public + DAY, basis=Basis.PUBLIC).state
        == "Supported"
    )
    assert not derive_book(book, public + DAY, Basis.RECORDED, permitted=True)


def test_observed_feature_is_rebuilt_with_cutoff_identity_and_revision_checks():
    good = b"observation_date,UNRATE\n2024-01-01,3.2\n2024-02-01,3.5\n"
    first = read_archive(good, KEY, NOW, permitted=True)
    correction = read_archive(good.replace(b"3.5", b"3.1"), KEY, NOW + DAY, permitted=True)
    book = _collection(first, correction)
    rule = next(rule for rule in RULES if rule.name == "Labor market weakening")
    (fact,) = derive_book(book, NOW, Basis.LATEST, permitted=True)
    assert fact.value == D(".3")
    assert (
        evaluate(rule, (fact,), book=book, cutoff=NOW).state
        == "Historical evidence · stale at cutoff"
    )
    for forged in (
        replace(fact, value=D("1.2")),
        replace(fact, unit="fraction"),
        replace(fact, available=NOW - DAY),
        replace(fact, witnesses=fact.witnesses[1:]),
    ):
        with pytest.raises(ValueError, match="reconstructed"):
            evaluate(rule, (forged,), book=book, cutoff=NOW)
    with pytest.raises(ValueError, match="reconstructed"):
        evaluate(rule, (fact,), book=book, cutoff=NOW + DAY)
    with pytest.raises(ValueError, match="admitted book"):
        evaluate(rule, (fact,))
    assert evaluate(rule, (fact,), permitted=False).state == "Permission required"
    with pytest.raises(ValueError, match="witnesses"):
        derive({KEY: (replace(first.rows[0], spec=replace(SERIES[KEY], unit="fraction")),)})


def test_economic_release_rejects_lookahead_and_premature_reference_timestamps():
    with pytest.raises(ValueError, match="reference period"):
        _row(KEY, "3.2", publication=instant(2024, 1, 31, 15))
    with pytest.raises(ValueError, match="reference period"):
        _row("GDPC1", 100, mint=date(2024, 3, 31))
    actual = _row(KEY, "3.2", publication=instant(2024, 2, 13, 14))
    revised_later = _row(KEY, "3.8", date(2023, 12, 1), publication=instant(2024, 3, 15))
    with pytest.raises(ValueError, match="before this release"):
        Release(actual, None, previous=revised_later)
    with pytest.raises(ValueError, match="at this release"):
        Release(actual, None, revised_previous=revised_later)


def test_alfred_identity_missing_intervals_and_batch_receipts():
    observations = [
        dict(
            date="2024-01-01", value="3.2", realtime_start="2024-02-13", realtime_end="2024-02-28"
        ),
        dict(date="2024-01-01", value=".", realtime_start="2024-03-15", realtime_end="2024-04-14"),
        dict(
            date="2024-01-01", value="3.0", realtime_start="2024-04-15", realtime_end="9999-12-31"
        ),
    ]
    response = dict(
        realtime_start="1776-07-04",
        realtime_end="9999-12-31",
        output_type=1,
        units="lin",
        offset=0,
        count=3,
        observations=observations,
    )
    files = (
        ("UNRATE-vintages.json", json.dumps({"series_id": KEY, "response": response}).encode()),
        ("CPIAUCSL.csv", b"observation_date,CPIAUCSL\n2024-01-01,100\n"),
        ("PAYEMS.csv", b"observation_date,UNRATE\n2024-01-01,3.2\n"),
    )
    clocks = iter(NOW + i * DAY for i in range(3))
    data, bad = read_batch(files, lambda: next(clocks), permitted=True)
    assert [item.receipt.acquired for item in data] == [NOW, NOW + DAY]
    assert bad[0][0] == "PAYEMS"
    book = _collection(data[0])
    for stamp, value in (
        (instant(2024, 2, 18), D("3.2")),
        (instant(2024, 3, 8), None),
        (instant(2024, 3, 20), None),
        (instant(2024, 4, 20), D("3.0")),
    ):
        rows = book.view(KEY, stamp, Basis.PUBLIC, permitted=True).observations
        assert (rows[0].value if rows else None) == value
    assert not book.view(KEY, instant(2024, 4, 20), Basis.RECORDED, permitted=True).observations
    plain, errors = read_batch(
        (("UNRATE-vintages.json", json.dumps(response).encode()),), lambda: NOW, permitted=True
    )
    assert plain and not errors
    assert _collection(*plain).view(KEY, NOW, Basis.PUBLIC, permitted=True).observations == ()
    wrong = (
        "UNRATE-vintages.json",
        json.dumps({"series_id": "CPIAUCSL", "response": response}).encode(),
    )
    assert read_batch((wrong,), lambda: NOW, permitted=True)[0] == ()
    with pytest.raises(ValueError, match="Duplicate"):
        read_batch((files[0], files[0]), lambda: NOW, permitted=True)


def test_corrected_legislative_snapshots_replace_dates_and_withdraw_actions():
    def snapshot(receipt, intro, approval=True, signed="2022-08-16"):
        action = (
            f"<item><text>Signed by President.</text><actionDate>{signed}</actionDate></item>"
            if approval
            else ""
        )
        raw = (
            "<billStatus><bill><number>5376</number><congress>117</congress><type>HR</type>"
            "<title>Amended later title</title>"
            f"<introducedDate>{intro}</introducedDate><actions>"
            f"<item><text>Introduced in House</text><actionDate>{intro}</actionDate></item>"
            f"{action}</actions></bill></billStatus>"
        ).encode()
        return read_bill_snapshot(raw, "117-hr-5376", receipt, permitted=True)

    first = snapshot(NOW, "2021-09-27")
    corrected = snapshot(NOW + DAY, "2021-09-28", signed="2022-08-17")
    withdrawn = snapshot(NOW + 2 * DAY, "2021-09-28", approval=False)
    all_versions = first, corrected, withdrawn
    initial, *other = snapshot_view(all_versions, NOW, permitted=True)
    amended, approval = snapshot_view(all_versions, NOW + DAY, permitted=True)
    assert approval.action_day == date(2022, 8, 17) and len(other) == 1
    assert initial.identity == amended.identity and initial.version != amended.version
    assert initial.action_day == date(2021, 9, 27) and amended.action_day == date(2021, 9, 28)
    assert snapshot_view(all_versions, NOW + 2 * DAY, permitted=True) == withdrawn.events
    assert snapshot_view(all_versions, NOW + 2 * DAY, permitted=False) == ()
    assert (
        amended.category == "Legislative procedure" and "Amended later title" not in amended.title
    )
    assert (
        event_reaction(amended, (), NOW + DAY, horizon=7, snapshots=all_versions).event == amended
    )
    for event in (initial, replace(amended, action_day=date(2021, 9, 29))):
        with pytest.raises(ValueError, match="eligible primary-source"):
            event_reaction(event, (), NOW + DAY, horizon=7, snapshots=all_versions)
    with pytest.raises(ValueError, match="same-time legislative"):
        snapshot_view((first, snapshot(NOW, "2021-09-29")), NOW, permitted=True)
    forged = replace(corrected, events=(replace(amended, verified=False),))
    with pytest.raises(ValueError, match="primary-source witness"):
        snapshot_view((forged,), NOW + DAY, permitted=True)


def test_latest_full_alfred_import_does_not_preserve_omitted_vintage_rows():
    jan = _row(KEY, "3.2", mint=date(2024, 2, 13), expire=date.max)
    feb = _row(KEY, "3.3", date(2024, 2, 1), mint=date(2024, 3, 15), expire=date.max)
    replacement = _row(
        KEY,
        "3.3",
        date(2024, 2, 1),
        mint=date(2024, 3, 15),
        expire=date.max,
        clock=NOW + DAY,
    )
    book = _collection(_set(jan, feb, mode="vintages"), _set(replacement, mode="vintages"))
    assert book.view(KEY, NOW, Basis.RECORDED, permitted=True).observations == (jan, feb)
    assert book.view(KEY, NOW + DAY, Basis.RECORDED, permitted=True).observations == (replacement,)
    assert book.view(KEY, instant(2024, 2, 20), Basis.PUBLIC, permitted=True).observations == ()


def test_ecb_generic_export_requires_identity_and_rate_units_on_each_change_date():
    csv_data = (
        b"KEY,FREQ,REF_AREA,CURRENCY,PROVIDER_FM,INSTRUMENT_FM,PROVIDER_FM_ID,DATA_TYPE_FM,"
        b"TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT,UNIT_MULT\n"
        b"FM.B.U2.EUR.4F.KR.DFR.LEV,B,U2,EUR,4F,KR,DFR,LEV,2024-06-12,3.75,A,PCPA,0\n"
        b"FM.B.U2.EUR.4F.KR.DFR.LEV,B,U2,EUR,4F,KR,DFR,LEV,2024-09-18,3.50,A,PCPA,0\n"
    )
    (series,), failures = read_batch((("data.csv", csv_data),), lambda: NOW, permitted=True)
    assert not failures and not series.missing
    assert series.spec.key == "ECB_DFR"
    assert [r.value for r in series.rows] == [D("3.75"), D("3.50")]
    assert not _collection(series).view("ECB_DFR", NOW, Basis.RECORDED, permitted=True).observations
    for bad in (
        csv_data.replace(b",PCPA,0", b",PCPA,2", 1),
        csv_data.replace(b",PCPA,0", b",EUR,0", 1),
        csv_data.replace(b"FM.B.U2.EUR.4F.KR.DFR.LEV", b"FM.B.U2.EUR.4F.KR.XYZ.LEV", 1),
        b"observation_date,DGS10\n2024-01-02,4.00\n",
    ):
        admitted, errors = read_batch((("data.csv", bad),), lambda: NOW, permitted=True)
        assert not admitted and errors


def test_genuine_scope_feature_math_does_not_substitute_missing_wednesday_or_rate_dates():
    late = date(2024, 2, 14)
    last_week = late - 7 * DAY
    four_weeks_back = late - 28 * DAY
    panel = {
        "WALCL": tuple(
            _row("WALCL", value, d)
            for d, value in (
                (four_weeks_back, 6_900_000_000_000),
                (last_week, 7_000_000_000_000),
                (late, 7_100_000_000_000),
            )
        ),
        "WDTGAL": tuple(
            _row("WDTGAL", 800_000_000_000, d) for d in (four_weeks_back, last_week, late)
        ),
        "RRPONTSYD": tuple(
            _row("RRPONTSYD", value, d)
            for d, value in (
                (four_weeks_back + DAY, 190_000_000_000),
                (last_week, 200_000_000_000),
                (late, 180_000_000_000),
            )
        ),
        "DFII10": (_row("DFII10", "2.16", last_week), _row("DFII10", "2.22", late)),
        "DGS10": (_row("DGS10", "4.01", last_week), _row("DGS10", "4.11", late)),
        "DGS2": (_row("DGS2", "4.22", last_week), _row("DGS2", "4.12", late)),
        "DFEDTARL": (_row("DFEDTARL", "4.00", last_week), _row("DFEDTARL", "4.25", late)),
        "DFEDTARU": (_row("DFEDTARU", "4.25", last_week), _row("DFEDTARU", "4.50", late)),
        "EFFR": (_row("EFFR", "4.10", last_week), _row("EFFR", "4.24", late - DAY)),
        "ECB_DFR": (_row("ECB_DFR", "3.50", last_week),),
    }
    facts = {f.name: f for f in derive(panel)}
    assert facts["Simplified US liquidity research proxy"].value == D("6120000000000")
    assert facts["US liquidity proxy change"].value == D(120)
    assert "US liquidity proxy 4-week change" not in facts
    assert facts["US 10Y real yield 7-day change"].value == D(".06")
    assert facts["US 10Y nominal minus real yield"].value == D("1.89")
    assert facts["US 10Y–2Y 7-day spread change"].value == D(".20")
    assert facts["Fed midpoint minus effective rate"].day == last_week
    assert facts["Fed midpoint minus effective rate"].value == D(".025")
    ecb = facts["Fed midpoint minus ECB deposit rate on shared change date"]
    assert ecb.day == last_week and ecb.value == D(".625")
    assert "Fed midpoint change" not in facts


def test_retrospective_macro_study_preserves_path_witnesses_and_modes():
    from cryptorisk.macro.research import retrospective_macro_study

    months = (date(2024, 1, 1), date(2024, 2, 1), date(2024, 3, 1))
    series = _set(
        *(
            _row("UNRATE", value, day)
            for value, day in zip(("4.0", "4.2", "3.9"), months, strict=True)
        )
    )
    book = _collection(series)
    window = instant(2024, 3, 1)
    marks = tuple(_mark(BTC, window + i * DAY, 100 + i) for i in range(39) if i != 34)
    result = retrospective_macro_study(
        book, marks, "Unemployment changes", NOW, permitted=True, basis=Basis.LATEST
    )
    assert len(result.outcomes) == 1
    assert result.outcomes[0].macro == D(".2")
    assert result.outcomes[0].result == D(".07")
    assert len(result.outcomes[0].economic_revisions) == 2
    assert len(result.outcomes[0].price_revisions) == 8
    assert result.exclusions["Incomplete daily path"] == 1
    assert result.exclusions["Missing measure or lag"] == 1
    assert result.statistics is result.benchmark is None
    for mode in (Basis.PUBLIC, Basis.RECORDED):
        with pytest.raises(ValueError, match="latest-revised"):
            retrospective_macro_study(
                book, marks, "Unemployment changes", NOW, permitted=True, basis=mode
            )
