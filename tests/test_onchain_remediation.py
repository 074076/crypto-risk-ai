"""Independent regression fixtures for reviewed Phase 06 archive and study semantics."""

from dataclasses import replace
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction

import pytest
from test_onchain import END, FIX, NOW, activity, row

from cryptorisk.live import reference_dataset
from cryptorisk.models import Candle, Origin
from cryptorisk.onchain.bitcoin import BTC
from cryptorisk.onchain.context import coinlore_technical
from cryptorisk.onchain.contracts import DAY, Metric, Withdrawal
from cryptorisk.onchain.evidence import (
    ACTIVITY_RULE,
    ResearchCollection,
    cohort_from_activity,
    construct,
    event_study,
    latest_rows,
)
from cryptorisk.onchain.sources import metric_window, read_archive
from cryptorisk.technical.inputs import Bar, Scope, Series


def archive(csv, receipt=NOW, *, partial=False):
    return read_archive(csv.encode(), "btc", receipt, permitted=True, partial=partial)


A = "time,TxCnt,AdrActCnt\n2009-01-03,10,1\n2009-01-04,20,2\n"
B = "time,TxCnt,AdrActCnt\n2009-01-03,90,1\n2009-01-04,20,2\n"


def collect(*archives):
    collection = ResearchCollection()
    for item in archives:
        collection = collection.add(item, permitted=True)
    return collection


def values(collection, cutoff):
    return tuple(
        r for r in collection.view("btc", cutoff, permitted=True) if r.metric == Metric.TRANSACTIONS
    )


def test_full_revision_round_trip_and_unchanged_receipt_keep_the_actual_transition():
    items = [archive(csv, NOW + i * DAY) for i, csv in enumerate((A, A, B, A, A))]
    pool = collect(*items)
    sequence = [values(pool, NOW + i * DAY)[0] for i in range(5)]
    assert [r.value for r in sequence] == [10, 10, 90, 10, 10]
    assert [r.available for r in sequence] == [
        NOW,
        NOW,
        NOW + 2 * DAY,
        NOW + 3 * DAY,
        NOW + 3 * DAY,
    ]
    assert len({r.revision for r in sequence}) == 3
    assert pool.view("btc", NOW + 4 * DAY, permitted=False) == ()
    assert pool.snapshot("btc", NOW + 4 * DAY, permitted=False).issues == ()


@pytest.mark.parametrize(
    "replacement",
    (
        "time,TxCnt,AdrActCnt\n2009-01-03,,1\n2009-01-04,20,2\n",
        "time,TxCnt,AdrActCnt\n2009-01-03,90,1\n",
        "time,AdrActCnt\n2009-01-03,1\n2009-01-04,2\n",
    ),
)
def test_uncertain_full_export_omission_is_quarantined_without_erasing_history(replacement):
    initial = archive(A)
    changed = archive(replacement, NOW + DAY)
    pool = collect(initial, changed)
    former = values(pool, NOW)
    assert [r.value for r in former] == [10, 20]
    current = pool.snapshot("btc", NOW + DAY, permitted=True)
    absent = [issue for issue in current.issues if issue.metric == Metric.TRANSACTIONS]
    assert absent and all(issue.reason.startswith("ambiguous") for issue in absent)
    assert all(issue.receipt == changed.receipt for issue in absent)
    assert all(issue.prior_revision in {r.revision for r in former} for issue in absent)
    assert {i.day for i in absent}.isdisjoint(
        r.start.date() for r in current.rows if r.metric == Metric.TRANSACTIONS
    )
    restored = pool.add(archive(A, NOW + 2 * DAY), permitted=True)
    assert [r.value for r in values(restored, NOW + 2 * DAY)] == [10, 20]
    assert restored.snapshot("btc", NOW + 2 * DAY, permitted=True).issues == ()


def test_partial_omission_is_sparse_but_an_explicit_blank_is_ambiguous():
    partial = archive("time,TxCnt\n2009-01-04,55\n", NOW + DAY, partial=True)
    blank = archive("time,TxCnt\n2009-01-03,\n", NOW + 2 * DAY, partial=True)
    pool = collect(archive(A), partial, blank)
    assert [r.value for r in values(pool, NOW + DAY)] == [10, 55]
    current = pool.snapshot("btc", NOW + 2 * DAY, permitted=True)
    assert [r.value for r in values(pool, NOW + 2 * DAY)] == [55]
    assert current.issues[0].reason == "ambiguous blank in archive"


def test_explicit_withdrawal_requires_latest_witness_and_has_a_distinct_status():
    initial = archive(A)
    old = next(r for r in initial.rows if r.metric == Metric.TRANSACTIONS)
    partial = archive("time,TxCnt\n2009-01-04,20\n", NOW + DAY, partial=True)
    cancellation = Withdrawal(old, partial.receipt, "Provider withdrawal fixture")
    pool = collect(initial, replace(partial, withdrawals=(cancellation,)))
    assert [r.value for r in values(pool, NOW + DAY)] == [20]
    assert pool.snapshot("btc", NOW + DAY, permitted=True).issues[0].reason == "explicit withdrawal"
    assert not latest_rows((old, cancellation), NOW + DAY)
    changed = values(collect(initial, archive(B, NOW + DAY)), NOW + DAY)[0]
    subsequent = archive("time,TxCnt\n2009-01-04,20\n", NOW + 2 * DAY, partial=True)
    with pytest.raises(ValueError, match="latest admitted"):
        latest_rows(
            (old, changed, Withdrawal(old, subsequent.receipt, "stale witness")), NOW + 2 * DAY
        )


def test_same_time_conflict_survives_unchanged_repeated_receipt():
    initial = archive(A)
    repeat = archive(A, NOW + DAY)
    mistaken = archive(B, NOW + DAY)
    with pytest.raises(ValueError, match="same-time"):
        values(collect(initial, repeat, mistaken), NOW + DAY)
    tx = tuple(
        next(r for r in a.rows if r.metric == Metric.TRANSACTIONS)
        for a in (initial, repeat, mistaken)
    )
    with pytest.raises(ValueError, match="same-time"):
        latest_rows(tx, NOW + DAY)


@pytest.mark.parametrize(
    "corrupt",
    (
        lambda f: replace(f, value=D("0.99")),
        lambda f: replace(f, revisions=f.revisions[:-1]),
        lambda f: replace(f, start=f.start - DAY),
        lambda f: replace(f, revision="x" * 64),
        lambda f: replace(f, available=f.available - DAY),
        lambda f: replace(f, rule=replace(f.rule, threshold=D("0.50"))),
        lambda f: replace(
            f, revisions=(replace(f.revisions[0], method="unapproved"), *f.revisions[1:])
        ),
    ),
)
def test_study_rejects_forged_features_even_when_paths_are_complete(corrupt):
    raw = activity()
    signal = construct(raw, BTC, ACTIVITY_RULE, END, NOW)
    marks = tuple(row(Metric.PRICE, i + 100, END + i * DAY) for i in range(1, 9))
    with pytest.raises(ValueError):
        event_study((corrupt(signal),), marks, BTC, NOW, horizon=7, observations=raw)


def test_observed_witnesses_alone_cannot_self_authenticate_an_event():
    direct = replace(FIX, origin="direct")
    raw = activity(receipt=direct)
    signal = construct(raw, BTC, ACTIVITY_RULE, END, NOW)
    marks = tuple(row(Metric.PRICE, i + 100, END + i * DAY, receipt=direct) for i in range(1, 9))
    with pytest.raises(ValueError, match="witnesses"):
        event_study((signal,), marks, BTC, NOW, horizon=7)
    assert len(event_study((signal,), marks, BTC, NOW, horizon=7, observations=raw).outcomes) == 1


def test_unconditional_benchmark_has_independently_reconciled_complete_paths():
    end = NOW - 1 * DAY
    base = end - 94 * DAY
    network = {i: (20 + i * 10 if i < 74 else 750) for i in range(95) if i != 25}
    # Price 52 is deliberately missing, creating both a missing entry and incomplete paths.
    marks = {i: 100 + 10 * (i % 7) for i in range(95) if i != 52}
    source = tuple(row(Metric.TRANSACTIONS, v, base + i * DAY) for i, v in network.items())
    prices = tuple(row(Metric.PRICE, v, base + i * DAY) for i, v in marks.items())
    cohort = cohort_from_activity(source, BTC, end, NOW, days=82)
    study = event_study(cohort, prices, BTC, NOW, horizon=7, observations=source)
    wants = []
    benchmark = []
    missing = nonqualifying = 0
    for i in range(13, 95):
        spans = range(i - 13, i + 1)
        if any(day not in network for day in spans):
            missing += 1
            continue
        leading = sum(network[k] for k in range(i - 13, i - 6))
        lagging = sum(network[k] for k in range(i - 6, i + 1))
        benchmark.append(i)
        if Fraction(lagging, leading) - 1 >= Fraction(1, 10):
            wants.append(i)
        else:
            nonqualifying += 1
    assert (
        study.candidate_dates,
        study.missing_feature_windows,
        study.nonqualifying,
        study.qualifying,
    ) == (82, missing, nonqualifying, len(wants))

    def assert_arm(arm, dates):
        complete = []
        excluded = [0, 0, 0]
        for d in dates:
            if d + 8 > 94:
                excluded[0] += 1
            elif d + 1 not in marks:
                excluded[1] += 1
            elif any(x not in marks for x in range(d + 1, d + 9)):
                excluded[2] += 1
            else:
                complete.append(d)
        assert len(dates) == len(arm.outcomes) + sum(excluded)
        assert [o.event.end for o in arm.outcomes] == [base + d * DAY for d in complete]
        assert (arm.censored, arm.missing_entry, arm.incomplete) == tuple(excluded)
        independent = []
        for d in complete:
            if not independent or d >= independent[-1] + 7:
                independent.append(d)
        assert arm.nonoverlapping == len(independent) and arm.incompatible == 0
        returns = [Fraction(marks[d + 8], marks[d + 1]) - 1 for d in complete]
        return sum(returns) / len(returns)

    bucket = assert_arm(study, wants)
    all_dates = assert_arm(study.benchmark, benchmark)
    expected = bucket - all_dates
    assert study.benchmark_relative_mean is not None
    with localcontext() as ctx:
        ctx.prec = 64
        assert abs(
            study.benchmark_relative_mean - D(expected.numerator) / D(expected.denominator)
        ) < D("1e-62")
    assert study.missing_feature_windows and study.nonqualifying
    changed = replace(cohort, windows=cohort.windows[:-1] + (None,))
    with pytest.raises(ValueError, match="witnesses"):
        event_study(changed, prices, BTC, NOW, horizon=7, observations=source)


def test_recorded_mode_does_not_fill_original_feature_window_with_late_receipts():
    source = activity()
    retrospective = cohort_from_activity(source, BTC, END, NOW, days=1)
    recorded = cohort_from_activity(source, BTC, END, NOW, days=1, recorded=True)
    assert retrospective.windows[0] is not None
    assert recorded.windows == (None,)
    outcome = event_study(recorded, (), BTC, NOW, horizon=7, observations=source)
    assert outcome.missing_feature_windows == 1 and outcome.qualifying == 0
    assert outcome.scope.startswith("Recorded feature eligibility")


def test_exact_calendar_period_preserves_sparse_and_trailing_gaps_per_metric():
    dates = tuple(END + i * DAY for i in range(8))
    source = tuple(row(Metric.TRANSACTIONS, d + 100, dates[d]) for d in (0, 1, 3, 4))
    source += tuple(row(Metric.PRICE, 10, dates[d]) for d in (5, 6, 7))
    first, last = dates[2].date(), dates[7].date()
    net = metric_window(source, Metric.TRANSACTIONS, first, last, NOW)
    prices = metric_window(source, Metric.PRICE, first, last, NOW)
    assert [o.value if o else None for _, o in net.points] == [103, 104, None, None, None, None]
    assert (net.coverage.eligible, net.coverage.expected) == (2, 6)
    assert net.latest.end == dates[4] and prices.latest.end == dates[7]
    current = row(Metric.PRICE, 11, NOW)
    assert metric_window((*source, current), Metric.PRICE, first, last, NOW).freshness.startswith(
        "Latest"
    )
    assert net.freshness.startswith("Historical")
    assert metric_window(source, Metric.ACTIVE, first, last, NOW).freshness == "Unavailable"


def test_bitcoin_documented_hash_rate_and_mvrv_only_use_correct_archive_units():
    text = "time,HashRate,CapMVRVCur\n2009-01-03,12.000000001,1.4145\n"
    sample = archive(text)
    by_metric = {r.metric: r for r in sample.rows}
    assert by_metric[Metric.HASHRATE].value == D("12000000001000")
    assert by_metric[Metric.HASHRATE].unit == "hash/s"
    assert by_metric[Metric.MVRV].value == D("1.4145") and by_metric[Metric.MVRV].unit == "ratio"
    eth = read_archive(
        text.replace("2009-01-03", "2015-07-30")
        .replace("time,", "time,TxCnt,")
        .replace("2015-07-30,", "2015-07-30,5,")
        .encode(),
        "eth",
        NOW,
        permitted=True,
    )
    assert [r.metric for r in eth.rows] == [Metric.TRANSACTIONS]


def test_cutoff_specific_rsi_checks_exact_approved_identity_and_visible_warmup():
    contract = reference_dataset("90")
    scope = Scope(
        contract.dataset_id,
        "BTC",
        contract.instrument.instrument_id,
        contract.provider,
        contract.instrument.venue,
        "USD",
        "USD reported volume",
        86400,
        Origin.OBSERVED,
        True,
        "fixture",
        "aggregate reference",
    )
    start = NOW - 365 * DAY
    bars = []
    for i in range(365):
        stamp = start + i * DAY
        value = D(100 + i)
        c = Candle(start=stamp, open=value, high=value, low=value, close=value, volume=D(1))
        bars.append(Bar(c, stamp + DAY, stamp + DAY, stamp + DAY, (str(i),)))
    prices = Series(scope, start, NOW, NOW + DAY, tuple(bars))
    end = start + 20 * DAY
    observed = coinlore_technical(prices, end, NOW)
    assert observed.value == D(100) and observed.revisions == tuple(str(i) for i in range(20))
    late = replace(prices, bars=(*bars[:5], replace(bars[5], retrieved=NOW + DAY), *bars[6:]))
    assert coinlore_technical(late, end, NOW) is None
    assert coinlore_technical(late, end, NOW + DAY).value == D(100)
    with pytest.raises(ValueError, match="approved"):
        coinlore_technical(replace(prices, scope=replace(scope, instrument="forged")), end, NOW)
    assert coinlore_technical(prices, end, NOW - DAY) is None
