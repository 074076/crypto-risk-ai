"""Independent synthetic fixtures for Phase 06. Ordinary CI is offline."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256

import httpx
import pytest

from cryptorisk.onchain.bitcoin import (
    BTC,
    Output,
    WorkPoint,
    estimated_hashrate,
    miner_revenue,
    realized_value,
    spent_value,
    subsidy,
    target_work,
    work_rate,
)
from cryptorisk.onchain.contracts import (
    DAY,
    NATIVE,
    PERMISSION,
    STABLES,
    Asset,
    Chain,
    Finality,
    Metric,
    Observation,
    Receipt,
    midnight,
    revision,
)
from cryptorisk.onchain.economics import (
    AddressLabel,
    Bridge,
    Deployment,
    LockedBalance,
    covered_tvl,
    economic_outstanding,
    exchange_flows,
    peg_deviation,
    peg_episodes,
    reconcile_supply,
    tvl_change,
)
from cryptorisk.onchain.evidence import (
    HYPOTHESES,
    ResearchCollection,
    assess,
    construct,
    event_study,
    latest_rows,
)
from cryptorisk.onchain.network import (
    Block,
    CanonicalLedger,
    Transfer,
    address_activity,
    balance_distribution,
    ethereum_fee,
    fee_summary,
    large_transfers,
    transfers_asof,
    utilization,
)
from cryptorisk.onchain.sources import (
    MAX_BYTES,
    PACE,
    SPECS,
    ArchiveService,
    coverage,
    read_archive,
)

NOW = datetime(2026, 6, 1, tzinfo=UTC)
END = NOW - 30 * DAY
ETH = NATIVE[Chain.ETH]
SOL = NATIVE[Chain.SOL]
FIX = Receipt("fixture", "demo", "0" * 64, NOW, "synthetic", "fixture")
USDC = STABLES["usdc_eth"].asset
RAW = b"time,TxCnt,AdrActCnt,FeeTotNtv,AssetEODCompletionTime,PriceUSD\n2009-01-04,8,5,0.04,,10\n2009-01-03,4,4,0.02,,0\n2009-01-06,9,6,0.05,,11\n"


def row(metric, value, end=END, *, asset=BTC, receipt=FIX, method="test v1", **kwargs):
    return Observation(
        asset,
        metric,
        D(value),
        end - DAY,
        end,
        receipt,
        revision(metric, value, end, receipt, method),
        method,
        Finality.PROVIDER_ARCHIVE,
        **kwargs,
    )


def activity(asset=BTC, receipt=FIX, first=END - 13 * DAY, old_count="100", new_count="125"):
    points = []
    for n in range(14):
        end = first + n * DAY
        points.append(
            row(
                Metric.TRANSACTIONS,
                old_count if n < 7 else new_count,
                end,
                asset=asset,
                receipt=receipt,
            )
        )
        points.append(
            row(Metric.ACTIVE, "100" if n < 7 else "106", end, asset=asset, receipt=receipt)
        )
    return tuple(points)


@pytest.mark.parametrize(("asset", "atomic"), ((BTC, 10**8), (ETH, 10**18), (SOL, 10**9)))
def test_exact_atomic_identity_and_conversion(asset, atomic):
    assert asset.from_atomic(atomic) == D(1)
    assert asset.from_atomic(atomic + 1) == D(f"1.{('0' * (asset.decimals - 1))}1")
    with pytest.raises(ValueError):
        asset.from_atomic(True)


def test_tokens_require_chain_address_and_correct_native_decimals():
    with pytest.raises(ValueError, match="decimals"):
        Asset(Chain.ETH, "ETH", 8)
    with pytest.raises(ValueError, match="identity"):
        Asset(Chain.SOL, "USDC", 6, "erc20", USDC.address)
    assert replace(USDC, address="0x" + "1" * 40) != USDC
    assert replace(USDC, decimals=18) != USDC


def block(chain, height, parent, name=None):
    return Block(
        chain,
        height,
        name or f"hash{height}",
        parent,
        END,
        END,
        (f"tx{height}{name or ''}",),
        slot=height + 100 if chain == Chain.SOL else None,
    )


def test_reorganization_replaces_transactions_and_preserves_earlier_canonical_view():
    history = CanonicalLedger(Chain.BTC, 0, "hash0")
    chain = tuple(block(Chain.BTC, i, f"hash{i - 1}" if i else None) for i in range(8))
    history.publish(chain, END)
    assert history.eligible_transactions(END) == {"tx0", "tx1", "tx2"}
    assert history.status("hash1", END) == Finality.CONFIRMED
    assert history.status("hash3", END) == Finality.INCLUDED
    alt = tuple(
        block(Chain.BTC, i, f"alt{i - 1}" if i > 1 else "hash0", f"alt{i}") for i in range(1, 9)
    )
    history.publish((chain[0], *alt), END + DAY)
    assert history.eligible_transactions(END + DAY) == {"tx0", "tx1alt1", "tx2alt2", "tx3alt3"}
    assert history.eligible_transactions(END) == {"tx0", "tx1", "tx2"}
    assert history.status("hash2", END + DAY) == Finality.REORGANIZED
    history.publish((chain[0], *alt), END + 2 * DAY)
    assert history.status("hash2", END + 2 * DAY) == Finality.ORPHANED


@pytest.mark.parametrize("chain", (Chain.ETH, Chain.SOL))
def test_account_finality_waits_for_explicit_root_and_blocks_regression(chain):
    ledger = CanonicalLedger(chain, 0, "hash0")
    one = block(chain, 0, None)
    two = block(chain, 1, one.block_hash)
    ledger.publish((one, two), END)
    assert ledger.eligible_transactions(END) == set()
    assert ledger.status(two.block_hash, END) == Finality.INCLUDED
    ledger.publish((one, two), END + DAY, finalized=one.block_hash, confirmed=two.block_hash)
    assert ledger.eligible_transactions(END + DAY) == {"tx0"}
    assert ledger.status(two.block_hash, END + DAY) == Finality.CONFIRMED
    with pytest.raises(ValueError, match="Finalized"):
        ledger.publish((one, two), END + 2 * DAY)
    with pytest.raises(ValueError, match="continuity"):
        ledger.publish(
            (one, replace(two, parent_hash="wrong")), END + 2 * DAY, finalized=one.block_hash
        )


def transfer(amount, tx, src="external", dst="known", **overrides):
    base = dict(
        asset=BTC,
        txid=tx,
        leg="0",
        sender=src,
        recipient=dst,
        quantity=D(amount),
        measured=END,
        available=END,
        finality=Finality.FINALIZED,
        category="bitcoin",
        successful=True,
        change=False,
    )
    return Transfer(**(base | overrides))


def test_active_address_union_deduplicates_legs_transactions_and_receipts():
    a = transfer("10", "one", "a", "b")
    b = transfer("5", "one", "b", "c", leg="1")
    c = transfer("1", "two", "c", "a")
    result = address_activity(
        (a, a, b, c),
        BTC,
        END,
        END + DAY,
        NOW,
        category="bitcoin",
        history=frozenset({"a", "b"}),
        economic=True,
    )
    assert (
        result.transactions,
        result.sending,
        result.receiving,
        result.active,
        result.newly_observed,
    ) == (2, 3, 3, 3, 1)
    assert result.economic_volume == D(16)
    assert result.transactions_per_second == D(
        "0.00002314814814814814814814814814814814814814814814814814814814814815"
    )
    with pytest.raises(ValueError, match="Conflicting"):
        transfers_asof((a, replace(a, quantity=D(12))), BTC, NOW)


def test_utxo_change_unavailable_and_never_economic_volume():
    a = transfer("10", "one", change=True)
    b = transfer("20", "two", change=None)
    assert not transfers_asof((a,), BTC, NOW, economic=True)
    with pytest.raises(ValueError, match="change-output"):
        transfers_asof((a, b), BTC, NOW, economic=True)


def test_solana_vote_and_failed_category_are_not_user_transfers():
    fields = dict(asset=SOL, change=None)
    vote = transfer("1", "vote", category="solana vote", **fields)
    fail = transfer("3", "fail", category="solana non-vote", successful=False, **fields)
    done = transfer("2", "done", category="solana non-vote", **fields)
    result = address_activity(
        (vote, fail, done),
        SOL,
        END,
        END + DAY,
        NOW,
        category="solana non-vote",
        successful=True,
        economic=True,
    )
    assert result.transactions == 1 and result.economic_volume == D(2)
    with pytest.raises(ValueError, match="category"):
        address_activity(
            (vote, fail, done), SOL, END, END + DAY, NOW, category="ethereum transaction"
        )


def test_fee_and_actual_gas_burn_and_priority_and_bitcoin_weight():
    assert ethereum_fee(21000, 30_000_000_000, base_wei=20_000_000_000) == (
        D("0.00063"),
        D("0.00042"),
        D("0.00021"),
    )
    assert ethereum_fee(21000, 30_000_000_000, base_wei=20_000_000_000, blob_fee_wei=1)[1] == D(
        "0.000420000000000001"
    )
    assert fee_summary((3, 1, 5)).median == D(3)
    assert fee_summary((3, 1, 5)).spread == D(4)
    assert utilization(Chain.BTC, 3_000_000, 4_000_000, basis="block weight") == D(".75")
    with pytest.raises(ValueError):
        utilization(Chain.ETH, 3_000_000, 4_000_000, basis="block weight")
    with pytest.raises(ValueError):
        ethereum_fee(21000, 30, base_wei=31)


def test_inclusive_large_transfers_use_only_eligible_historical_usd_mark():
    timely = replace(FIX, acquired=END)
    price = row(Metric.PRICE, "50000", END, receipt=timely)
    moves = tuple(transfer(q, str(q)) for q in ("1", "2", "5"))
    result, total = large_transfers(moves, BTC, NOW, "100000", prices={END.date(): price})
    assert [q for _, q in result] == [D(100000), D(250000)] and total == D(350000)
    with pytest.raises(ValueError, match="then-available"):
        large_transfers(moves, BTC, NOW, "100000", prices={END.date(): replace(price, receipt=FIX)})


def label(address, exchange, available=END):
    return AddressLabel(
        Chain.BTC,
        address,
        exchange,
        "audited fixture",
        "confirmed cluster",
        "v1",
        END,
        available,
        "covered fixture",
        "local scope",
        True,
    )


def test_exchange_internal_and_cross_exchange_flows_have_correct_perimeter():
    labels = (label("a", "A"), label("c", "A"), label("b", "B"))
    rows = (
        transfer(100, "in", "z", "a"),
        transfer(60, "out", "a", "z"),
        transfer(500, "internal", "a", "c"),
        transfer(25, "inter", "a", "b"),
    )
    args = dict(covered=frozenset({"A", "B"}), labels_complete=True, permission="local scope")
    whole = exchange_flows(rows, labels, BTC, END, END + DAY, NOW, **args)
    assert (whole.inflow, whole.outflow, whole.net, whole.internal) == (
        D(100),
        D(60),
        D(40),
        D(525),
    )
    individual = exchange_flows(rows, labels, BTC, END, END + DAY, NOW, exchange="A", **args)
    assert (individual.inflow, individual.outflow, individual.internal) == (D(100), D(85), D(500))


def test_later_label_and_incomplete_coverage_cannot_create_historical_exchange_flow():
    recent = label("a", "A", END + DAY)
    rows = (transfer(100, "in", "z", "a"),)
    args = dict(covered=frozenset({"A"}), permission="local scope")
    result = exchange_flows(rows, (recent,), BTC, END, END + DAY, NOW, labels_complete=True, **args)
    assert result.net == 0 and result.unclassified == 1
    with pytest.raises(ValueError, match="coverage"):
        exchange_flows(rows, (recent,), BTC, END, END + DAY, NOW, labels_complete=False, **args)


def test_balance_distribution_boundaries_and_supply_denominator():
    data = (("a", "0.5"), ("b", "1"), ("c", "10"))
    bins = balance_distribution(data, (0, 1, 10), covered_supply=23)
    assert [x.addresses for x in bins] == [1, 1, 1]
    assert sum(x.supply_share for x in bins) == D(".5")
    with pytest.raises(ValueError, match="unique"):
        balance_distribution((*data, data[0]), (0, 1))
    with pytest.raises(ValueError, match="denominator"):
        balance_distribution(data, (0, 1), covered_supply=10)


def test_supply_reconciliation_treasury_and_incompatible_bridge_methods():
    example = reconcile_supply(100_000_000, 20_000_000, 5_000_000, 115_000_000)
    assert example.unexplained == 0 and example.circulating is None
    assert reconcile_supply(100, 20, 5, 115, verified_noncirculating=15).circulating == D(100)
    assert reconcile_supply(100, 20, 5, 113).unexplained == D(-2)
    wrapped = Asset(Chain.SOL, "USDC", 6, "bridged", "a" * 32)
    bridge = Bridge(USDC, wrapped, "lock-and-mint", D(20_000_000), D(20_000_000), True)
    assert economic_outstanding(USDC, 100_000_000, (bridge,), complete=True) == D(100_000_000)
    assert economic_outstanding(
        USDC, 80_000_000, (replace(bridge, escrow=D(0), mechanism="burn-and-mint"),), complete=True
    ) == D(100_000_000)
    with pytest.raises(ValueError, match="escrow"):
        economic_outstanding(USDC, 100_000_000, (replace(bridge, escrow=D(0)),), complete=True)
    with pytest.raises(ValueError, match="nonoverlapping"):
        economic_outstanding(USDC, 100_000_000, (bridge, bridge), complete=True)


def test_depeg_duration_gap_recovery_and_censor_are_distinct():
    assert peg_deviation(".97") == D("-.03")
    rows = tuple(
        row(Metric.PRICE, v, END + i * DAY, asset=USDC)
        for i, v in ((0, ".97"), (1, ".98"), (3, "1"), (4, "1.02"), (5, ".999"), (6, ".98"))
    )
    one, two, three = peg_episodes(rows, USDC, NOW)
    assert (one.days, one.extreme, one.recovered_at) == (2, D("-.03"), None)
    assert "interrupted" in one.state
    assert two.recovered_at == END + 5 * DAY and "recovered" in two.state
    assert "right-censored" in three.state


def test_tvl_valuation_and_duplicated_receipt_token_and_scope():
    deposit = Deployment(Chain.ETH, "A", "one", "lending", "fixture", "original")
    secondary = replace(deposit, protocol="B", address="two")
    a = LockedBalance(deposit, ETH, "x", D(1000), D(100))
    b = replace(a, usd_price=D(120))
    result = tvl_change(a, b)
    assert (result.starting_value, result.ending_value, result.valuation, result.quantity) == (
        D(100000),
        D(120000),
        D(20000),
        D(0),
    )
    nxt = replace(b, quantity=D(1100))
    c = tvl_change(a, nxt)
    assert c.ending_value - c.starting_value == c.valuation + c.quantity == D(32000)
    wrapped = replace(a, deployment=secondary, receipt_token=True)
    assert covered_tvl((a, wrapped), exposure_verified=False)[0] == D(200000)
    assert covered_tvl((a, wrapped), exposure_verified=True, economic=True) == (
        D(100000),
        {"A": D(1)},
        None,
    )
    with pytest.raises(ValueError, match="methodology"):
        covered_tvl(
            (a, replace(wrapped, deployment=replace(secondary, methodology="revision 2"))),
            exposure_verified=True,
            economic=True,
        )
    with pytest.raises(ValueError, match="underlying"):
        covered_tvl((wrapped,), exposure_verified=True, economic=True)


def test_bitcoin_subsidy_fees_hash_work_exact_grid_and_irregular_time():
    assert [subsidy(x) for x in (0, 209999, 210000, 839999, 840000, 6_930_000)] == [
        D(50),
        D(50),
        D(25),
        D("6.25"),
        D("3.125"),
        D(0),
    ]
    assert miner_revenue(840000, 25_000_000)[0] == D("3.375")
    assert round(estimated_hashrate(1, 600)) == 7_158_279
    assert target_work(0x1D00FFFF) == 4_295_032_833
    start = WorkPoint(1, "a", "prior", END, 0x1D00FFFF, Finality.CONFIRMED)
    second = WorkPoint(2, "b", "a", END + timedelta(seconds=630), 0x1D00FFFF, Finality.CONFIRMED)
    third = WorkPoint(3, "c", "b", END + timedelta(seconds=1190), 0x1C7FFFFF, Finality.CONFIRMED)
    expected = (target_work(second.bits) + target_work(third.bits)) / 1190
    assert float(work_rate((start, second, third))) == pytest.approx(expected)
    with pytest.raises(ValueError, match="Missing block"):
        work_rate((start, third))
    with pytest.raises(ValueError, match="positive"):
        work_rate((start, replace(second, timestamp=END - DAY)))


def output(sats, price, age, id, *, asset=BTC):
    dt = END - age * DAY
    return Output(f"{id}:0", asset, sats, dt, D(price), dt, END)


def test_btc_holder_age_realized_value_and_market_denominator():
    group = (output(100_000_000, 20000, 154, "a"), output(50_000_000, 40000, 155, "b"))
    args = dict(
        universe="educational-btc-utxo",
        complete=True,
        expected_supply="1.5",
        market_universe="educational-btc-utxo",
        market_price=50000,
    )
    realized = realized_value(group, END, **args)
    assert realized.realized_cap == D(40000) and realized.mvrv == D("1.875")
    assert realized.realized_price.quantize(D(".01")) == D("26666.67")
    assert (realized.short_supply, realized.long_supply) == (D(1), D(".5"))
    with pytest.raises(ValueError, match="denominator"):
        realized_value(group, END, **(args | {"expected_supply": "2"}))
    with pytest.raises(ValueError, match="unique"):
        realized_value(group, END, **(args | {"complete": False}))
    with pytest.raises(ValueError, match="same supply"):
        realized_value(group, END, **(args | {"market_universe": "other"}))
    with pytest.raises(ValueError, match="BTC output"):
        output(10, 20000, 154, "other", asset=ETH)


def test_value_weighted_sopr_and_coin_days():
    rows = (output(100_000_000, 20000, 30, "a"), output(50_000_000, 40000, 60, "b"))
    spent = tuple(
        replace(r, spent=END, spent_price_usd=D(30000), spending_mark_available=END) for r in rows
    )
    sopr, coin_days = spent_value(spent, END, universe=rows[0].universe, complete=True)
    assert sopr == D("1.125") and coin_days == D(60)
    two = replace(spent[0], satoshis=200_000_000)
    assert spent_value((two,), END, universe=two.universe, complete=True)[1] == D(60)
    assert (
        spent_value((two,), END, universe=two.universe, complete=True, minimum_age_days=31) is None
    )


def test_import_checks_identity_coverage_sorting_provenance_and_permissions():
    digest = sha256(RAW).hexdigest()
    report = read_archive(
        RAW,
        "btc",
        NOW,
        permitted=True,
        filename="btc.csv",
        attested=True,
        checksum=f"{digest}  btc.csv".encode(),
    )
    rows = report.rows
    assert report.receipt.fingerprint == digest and report.receipt.companion_matched
    assert report.receipt.origin == "imported" and report.receipt.acquired == NOW
    assert [r.value for r in rows if r.metric == Metric.TRANSACTIONS] == [4, 8, 9]
    result = coverage(rows, Metric.ACTIVE, report.first_date, report.last_date)
    assert (result.eligible, result.expected) == (3, 4) and result.missing[0].day == 5
    with pytest.raises(ValueError, match="attestation"):
        read_archive(RAW, "btc", NOW, permitted=True, filename="btc.csv")
    with pytest.raises(ValueError, match="Permission|permission|local"):
        read_archive(RAW, "btc", NOW, permitted=False)
    with pytest.raises(ValueError, match="identity"):
        read_archive(RAW, "eth", NOW, permitted=True, filename="eth.csv", attested=True)
    with pytest.raises(ValueError, match="companion"):
        read_archive(
            RAW,
            "btc",
            NOW,
            permitted=True,
            filename="btc.csv",
            attested=True,
            checksum=f"{'0' * 64} btc.csv".encode(),
        )


@pytest.mark.parametrize(
    "raw",
    (
        b"time,TxCnt,TxCnt\n2009-01-03,1,2\n",
        b"time,TxCnt\n2009-01-03,1\n2009-01-03,2\n",
        b"time,TxCnt\n2009-01-03,NaN\n",
        b"time,TxCnt\n2009-01-03,1.5\n",
        b"time,TxCnt\n2009-01-03,-2\n",
        b"time,TxCnt\n2030-01-03,5\n",
        b"time,TxCnt\n2009-01-03,2,3\n",
    ),
)
def test_malformed_archive_rows_and_headers_are_rejected(raw):
    with pytest.raises(ValueError):
        read_archive(raw, "btc", NOW, permitted=True)


def test_limits_no_network_when_permission_denied_and_cooldown_is_shared(tmp_path):
    with pytest.raises(ValueError, match="byte budget"):
        read_archive(b"*" * (MAX_BYTES + 1), "btc", NOW, permitted=True)
    calls = []

    def limited(request):
        calls.append(str(request.url))
        return httpx.Response(429, headers={"Retry-After": "90"})

    elapsed = [NOW]
    adapter = ArchiveService(
        tmp_path, clock=lambda: elapsed[0], transport=httpx.MockTransport(limited)
    )
    assert adapter.get("btc", permitted=False)[0] is None and not calls
    assert "429" in adapter.get("btc", permitted=True)[1]
    elapsed[0] += 8 * PACE
    assert "cooldown" in adapter.get("eth", permitted=True)[1] and calls == [SPECS["btc"].url]


def test_archive_service_caches_fixed_official_route_and_revisions_do_not_escape_scope(tmp_path):
    endpoint = ArchiveService(
        tmp_path,
        clock=lambda: NOW,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, content=RAW)),
    )
    archive, error = endpoint.get("btc", permitted=True)
    assert error is None and archive.stale(NOW)
    assert endpoint.get("btc", permitted=True)[0] is archive
    assert endpoint.get("btc", permitted=False)[0] is None
    pool = ResearchCollection().add(archive, permitted=True)
    assert not pool.view("btc", NOW - DAY, permitted=True)
    assert not pool.view("eth", NOW, permitted=True)
    assert not pool.view("btc", NOW, permitted=False)


def test_connected_official_shaped_archive_reaches_evidence_with_exact_witnesses():
    start = midnight(SPECS["btc"].first)
    days = [
        f"{(start + i * DAY).date()},{100 if i < 7 else 125},{100 if i < 7 else 106}"
        for i in range(14)
    ]
    payload = ("time,TxCnt,AdrActCnt\n" + "\n".join(days)).encode()
    archive = read_archive(payload, "btc", NOW, permitted=True)
    pool = ResearchCollection().add(archive, permitted=True)
    points = pool.view("btc", NOW, permitted=True)
    end = start + 14 * DAY
    hypothesis = HYPOTHESES["Network activity expansion"]
    output = assess(hypothesis, points, BTC, end, NOW)
    assert output.state == "Supported" and output.confirmed == NOW
    assert [f.value for f in output.supports] == [D(".25"), D(".06")]
    assert all(
        len(f.revisions) == 14
        and all(r.receipt.dataset == SPECS["btc"].dataset for r in f.revisions)
        for f in output.supports
    )
    assert (
        assess(hypothesis, points, BTC, end, NOW, decision_at=end).state == "Insufficient evidence"
    )
    assert assess(hypothesis, points[:-1], BTC, end, NOW).state == "Insufficient evidence"


def test_late_revisions_prefix_stability_and_permission_compatibility():
    samples = activity()
    hypothesis = HYPOTHESES["Network activity expansion"]
    original = assess(hypothesis, samples, BTC, END, NOW)
    late = replace(FIX, acquired=NOW + DAY, fingerprint="1" * 64)
    correction = row(Metric.TRANSACTIONS, 1, END, receipt=late)
    assert (
        assess(hypothesis, (correction, *samples), BTC, END, NOW + DAY, decision_at=NOW) == original
    )
    assert assess(hypothesis, (*samples, correction), BTC, END, NOW + DAY).state == "Mixed"
    same_time = row(Metric.TRANSACTIONS, 5, END)
    with pytest.raises(ValueError, match="Conflicting"):
        latest_rows((*samples, same_time), NOW)
    with pytest.raises(ValueError, match="mix"):
        assess(hypothesis, (*samples, row(Metric.TRANSACTIONS, 2, asset=ETH)), BTC, END, NOW)
    direct = replace(FIX, origin="direct", permission=PERMISSION)
    with pytest.raises(ValueError, match="mix"):
        assess(hypothesis, (*samples, row(Metric.TRANSACTIONS, 2, receipt=direct)), BTC, END, NOW)
    different = replace(FIX, source="different")
    with pytest.raises(ValueError, match="mix"):
        assess(
            hypothesis, (*samples, row(Metric.TRANSACTIONS, 2, receipt=different)), BTC, END, NOW
        )


def test_complete_path_independent_forward_results_and_no_false_precision():
    rule = HYPOTHESES["Network activity expansion"].requirements[0]
    feature = construct(activity(), BTC, rule, END, NOW)
    path = tuple(
        row(Metric.PRICE, value, END + (i + 1) * DAY)
        for i, value in enumerate([100, 120, 90, 100, 100, 100, 105, 110])
    )
    result = event_study((feature,), path, BTC, NOW, horizon=7)
    (actual,) = result.outcomes
    assert actual.result == D(".1") and actual.drawdown == D(".25") and result.nonoverlapping == 1
    assert result.exploratory_mean is None
    assert event_study((feature,), (*path[:3], *path[4:]), BTC, NOW, horizon=7).incomplete == 1
    assert event_study((feature,), path[:-1], BTC, NOW, horizon=7).censored == 1


def test_derived_address_activity_is_rebuilt_from_the_current_canonical_branch():
    from cryptorisk.onchain.network import canonical_transfers

    ledger = CanonicalLedger(Chain.BTC, 0, "hash0")
    original = tuple(block(Chain.BTC, i, f"hash{i - 1}" if i else None) for i in range(7))
    ledger.publish(original, END)
    branch = tuple(
        block(Chain.BTC, i, f"alt{i - 1}" if i > 1 else "hash0", f"alt{i}") for i in range(1, 7)
    )
    ledger.publish((original[0], *branch), END + DAY)
    expired = transfer(1, "tx1", "a", "b", block_hash="hash1", finality=Finality.INCLUDED)
    replacement = transfer(
        2, "tx1alt1", "c", "d", block_hash="alt1", available=END + DAY, finality=Finality.INCLUDED
    )
    scope = (expired, replacement)
    original_rows = canonical_transfers(ledger, scope, BTC, END)
    current_rows = canonical_transfers(ledger, scope, BTC, END + DAY)
    assert [r.txid for r in original_rows] == ["tx1"]
    assert [r.txid for r in current_rows] == ["tx1alt1"]
    assert address_activity(
        current_rows, BTC, END, END + DAY, END + DAY, category="bitcoin", economic=True
    ).economic_volume == D(2)


def test_bitcoin_sentiment_context_checks_source_release_asset_and_actual_receipt():
    from cryptorisk.behaviour.sentiment import History, Reading
    from cryptorisk.onchain.context import sentiment_context

    item = Reading((END - DAY).date(), 25, "Extreme Fear", END - DAY, NOW, "r1")
    history = History((item,), NOW, "test", (), ())
    actual = sentiment_context(history, BTC, END, NOW)
    assert actual.value == D(25) and actual.revisions == ("r1",)
    assert sentiment_context(history, BTC, END, NOW - DAY) is None
    assert sentiment_context(history, ETH, END, NOW) is None
    assert sentiment_context(replace(history, permitted=False), BTC, END, NOW) is None
