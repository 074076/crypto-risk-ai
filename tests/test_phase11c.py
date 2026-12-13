"""Matched research and source-scope checks for the Phase 11C assistant."""

from dataclasses import replace
from decimal import Decimal

import pytest
from test_intelligence import ANCHOR, MASK, NOW, research
from test_phase11_briefing import _revision

from cryptorisk.intelligence.assistant import Conversation
from cryptorisk.intelligence.briefing import SECTIONS, build_report, comparison_followup, interpret
from cryptorisk.intelligence.event_review import EventLedger, select_event
from cryptorisk.intelligence.portfolio_history import exposure_history
from cryptorisk.intelligence.research import market_features
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.onchain.contracts import DAY, NATIVE, Chain, Metric
from cryptorisk.onchain.network import address_activity
from cryptorisk.onchain.sources import SPECS, read_archive
from cryptorisk.predictive import public_scope
from cryptorisk.predictive.automatic import Receipt, discovery
from cryptorisk.quant.portfolio import Holding, Mark, MarkBook, value_portfolio


def _archive(code, prices, *, missing=None):
    field = "ReferenceRateUSD" if code == "sol" else "PriceUSD"
    start = ANCHOR.date() - len(prices) * DAY
    lines = [
        f"{start + i * DAY},{value},{(i + 1) * 10}"
        for i, value in enumerate(prices)
        if i != missing
    ]
    payload = (f"time,{field},TxCnt\n" + "\n".join(lines) + "\n").encode()
    return read_archive(payload, code, NOW, permitted=True, partial=True)


def _marks(multiplier):
    values = [Decimal(100)]
    for i in range(60):
        change = Decimal(".01") if i % 2 == 0 else Decimal("-.02")
        values.append(values[-1] * (1 + change * multiplier))
    return values


def test_comparison_retains_requested_assets_shared_window_and_exact_price_witnesses():
    scope = research(_archive("btc", _marks(1)), _archive("eth", _marks(2)))
    report = build_report(scope, "Compare Bitcoin, Ethereum and SOL over 60 days", "LTC", ANCHOR)
    assert report.question.assets == ("BTC", "ETH", "SOL")
    assert tuple(dict(report.sections)) == SECTIONS
    out = report.export()
    btc_return = (Decimal("1.01") * Decimal(".98")) ** 30 - 1
    eth_return = (Decimal("1.02") * Decimal(".96")) ** 30 - 1
    assert f"Return {btc_return:+.2%}" in out and f"Return {eth_return:+.2%}" in out
    assert "SOL has 0/61 eligible USD reference closes" in out
    assert "daily return correlation" not in out
    assert len(report.evidence) == 122
    assert all(w.visible(scope.cutoff, MASK) for w in report.evidence)
    assert min(w.measured for w in report.evidence) == ANCHOR - 60 * DAY
    assert max(w.measured for w in report.evidence) == ANCHOR


def test_complete_cohort_gets_aligned_beta_and_a_gap_blocks_grouped_statistics():
    btc = _archive("btc", _marks(1))
    text = "Compare BTC and ETH over the past 60 days"
    valid = build_report(research(btc, _archive("eth", _marks(2))), text, "BTC", ANCHOR)
    assert "ETH–BTC daily return correlation +1.000 over 60 matched days" in valid.export()
    assert "ETH sample beta to BTC +2.000" in valid.export()
    missing = build_report(
        research(btc, _archive("eth", _marks(2), missing=16)), text, "BTC", ANCHOR
    )
    assert "ETH has 60/61" in missing.export() and "sample beta" not in missing.export()


@pytest.mark.parametrize("basis", (Basis.PUBLIC, Basis.RECORDED))
def test_comparison_cannot_backdate_recently_received_reference_histories(basis):
    scope = research(
        _archive("btc", _marks(1)),
        _archive("eth", _marks(2)),
        cutoff=Cutoff(ANCHOR, NOW, basis),
    )
    result = build_report(scope, "Compare BTC and ETH over 60 days", "BTC", ANCHOR)
    assert not result.evidence and "ETH has 0/61" in result.export()


def test_network_comparison_followup_preserves_entities_and_observation_type():
    scope = research(_archive("ltc", _marks(1)), _archive("btc", _marks(2)))
    question = "Compare Litecoin and Bitcoin network activity over 10 days"
    result = build_report(scope, question, "ETH", ANCHOR)
    assert result.question.assets == ("LTC", "BTC")
    assert "LTC averaged 565 reported transactions per day" in result.export()
    assert "BTC averaged 565 reported transactions per day" in result.export()
    followup = comparison_followup("And over 2 weeks?", result.question)
    current = interpret(followup, "ETH", Conversation())
    assert (current.assets, current.comparison, current.horizon) == (("LTC", "BTC"), "network", 14)
    no_reuse = build_report(replace(scope, permissions=frozenset()), followup, "BTC", ANCHOR)
    assert "LTC has 0/14" in no_reuse.export() and not no_reuse.evidence


def test_asset_aliases_preserve_order_and_conditional_request_cannot_fall_back_to_returns():
    query = "Compare Bitcoin Cash, Bitcoin SV, XRP and Cardano during bearish regimes"
    scope = research(_archive("bch", _marks(1)), _archive("bsv", _marks(2)))
    r = build_report(scope, query, "BTC", ANCHOR)
    assert r.question.assets == ("BCH", "BSV", "XRP", "ADA")
    assert "during bearish regimes is unavailable" in r.export() and not r.evidence
    ambiguous = build_report(scope, "Compare XRP and ADA over 3 months", "BTC", ANCHOR)
    assert "3 months is unavailable" in ambiguous.export()


def test_recent_regulatory_and_protocol_records_require_verified_asset_relevance():
    original = _revision("original", -1)
    for category, topic in (
        ("regulatory decision", "regulatory decision"),
        ("protocol intervention", "protocol intervention"),
    ):
        record = replace(
            original,
            assets=frozenset({"ETH"}),
            event=replace(original.event, category=category),
        )
        ledger = EventLedger().append(record)
        grants = frozenset({record.permission})
        cut = Cutoff(ANCHOR, NOW, Basis.LATEST)
        assert select_event(ledger, cut, grants, "ETH", f"Latest ETH {topic}") == record
        assert select_event(ledger, cut, grants, "SOL", f"Latest SOL {topic}") is None
        assert (
            select_event(
                ledger, cut, grants, "ETH", f"Latest ETH and SOL {topic}", assets=("ETH", "SOL")
            )
            is None
        )
        explicit = build_report(
            research(),
            "Assess event case-1 for SOL",
            "BTC",
            ANCHOR,
            events=ledger,
            event_permissions=grants,
        )
        assert "Verified asset relevance to SOL is unknown." in explicit.export()
        assert "Separate SOL" not in explicit.export()
        assert explicit.evidence == (record.witness(),)


def test_early_fork_quotes_and_empty_network_columns_cannot_promote_breadth():
    raw = (
        b"time,PriceUSD,TxCnt,AdrActCnt\n2018-11-14,300,4,2\n"
        b"2018-11-15,100,7,\n2018-11-16,150,9,1\n"
    )
    data = read_archive(raw, "bsv", NOW, permitted=True, partial=True)
    assert data.spec == SPECS["bsv"]
    assert all(row.start.date() >= data.spec.first for row in data.rows)
    assert [row.value for row in data.rows if row.metric == Metric.PRICE] == [100, 150]
    assert [row.value for row in data.rows if row.metric == Metric.ACTIVE] == [1]
    item = next(item for item in discovery(NOW.date())[7] if item.asset == "BSV")
    receipt = Receipt(item, "verified fixture", data=data)
    state = {
        public_scope.AUTO_ADMISSIONS: public_scope.Admissions().admit(
            receipt, {"coin-metrics"}, NOW
        ),
        public_scope.AUTO_PERMISSIONS: {"coin-metrics"},
    }
    scope = replace(research(), archives=public_scope.chain(state))
    rows = scope.snapshot_market(ANCHOR)
    assert rows[0].listing.listed is None and rows[0].listing.sector is None
    assert market_features(rows, ANCHOR) == ()
    state[public_scope.AUTO_PERMISSIONS] = set()
    assert not replace(scope, archives=public_scope.chain(state)).closes("BSV")


def test_reference_network_registration_does_not_authorize_direct_transaction_accounting():
    with pytest.raises(ValueError, match="one documented category"):
        address_activity((), NATIVE[Chain.XMR], ANCHOR - DAY, ANCHOR, NOW, category="payment")


def test_portfolio_drawdown_uses_opening_equity_and_rejects_gaps():
    marks = MarkBook(
        {
            "bitcoin": Mark(
                asset="bitcoin",
                currency="USD",
                price=Decimal(100),
                timestamp=ANCHOR,
                source="fixture",
                basis="user mark",
                origin="user-entered",
            )
        }
    )
    value = value_portfolio(
        (Holding(asset="bitcoin", account="example", quantity=Decimal(1)),),
        {},
        "USD",
        ANCHOR,
        marks,
    )
    prices = [100, 120, 60, 90] + [120] * 57
    history = exposure_history(research(_archive("btc", prices)), value, ANCHOR, window=60)
    assert "Maximum constant-weight drawdown 50.00%" in "\n".join(history.lines)
    assert "BTC contribution to replay volatility +100.00%." in history.lines
    gap = exposure_history(research(_archive("btc", prices, missing=25)), value, ANCHOR, window=60)
    assert "Maximum drawdown requires an uninterrupted daily equity path." in gap.lines


def test_binance_spot_comparison_keeps_quote_receipt_and_conflict_gates():
    from cryptorisk.intelligence.venue import SPOT_SCOPE, SpotPartition
    from cryptorisk.models import Candle
    from cryptorisk.technical.inputs import Bar

    def period(asset, values, digest):
        bars = []
        for i, value in enumerate(values):
            close = ANCHOR - (len(values) - 1 - i) * DAY
            candle = Candle(
                start=close - DAY,
                open=Decimal(value),
                high=Decimal(value),
                low=Decimal(value),
                close=Decimal(value),
                volume=Decimal(10),
            )
            bars.append(Bar(candle, close, NOW, NOW, (digest,)))
        return SpotPartition(asset, "https://data-api.binance.vision/", digest, tuple(bars))

    scope = research(_archive("btc", [100, 150, 200]), _archive("eth", [100, 50, 25]))
    btc = period("BTC", [100, 60, 150], "b" * 64)
    eth = period("ETH", [100, 70, 110], "e" * 64)
    question = "Compare BTC and ETH over 2 days in USDT"
    report = build_report(scope, question, "BTC", ANCHOR, venue=(btc, eth))
    assert "Return +50.00%, maximum drawdown 40.00%" in report.export()
    assert "Return +10.00%, maximum drawdown 30.00%" in report.export()
    assert {w.permission for w in report.evidence} == {SPOT_SCOPE}
    assert "in Binance Spot USDT" in comparison_followup("And over 14 days?", report.question)
    changed = period("BTC", [100, 60, 140], "c" * 64)
    conflict = build_report(scope, question, "BTC", ANCHOR, venue=(btc, eth, changed))
    assert "BTC has 2/3 eligible Binance Spot USDT closes" in conflict.export()
    assert "BTC/USDT from" not in conflict.export()
    revoked = build_report(scope, question, "BTC", ANCHOR)
    assert (
        not revoked.evidence and "ETH has 0/3 eligible Binance Spot USDT closes" in revoked.export()
    )
    mixed = build_report(scope, "Compare BTC/USD and ETH/USDT", "BTC", ANCHOR, venue=(btc, eth))
    assert not mixed.evidence and "requested venue or denomination is unavailable" in mixed.export()


def test_downside_portfolio_correlation_and_risk_contributions_use_frozen_weights():
    assets = ("bitcoin", "ethereum")
    quotes = {
        asset: Mark(
            asset=asset,
            currency="USD",
            price=Decimal(100),
            timestamp=ANCHOR,
            source="fixture",
            basis="user mark",
            origin="user-entered",
        )
        for asset in assets
    }
    value = value_portfolio(
        tuple(Holding(asset=asset, account="example", quantity=Decimal(1)) for asset in assets),
        {},
        "USD",
        ANCHOR,
        MarkBook(quotes),
    )
    paths = ([Decimal(100)], [Decimal(100)])
    for i in range(200):
        change = Decimal((i % 11) - 6) / 1000
        for multiplier, path in enumerate(paths, 1):
            path.append(path[-1] * (1 + multiplier * change))
    scope = research(_archive("btc", paths[0]), _archive("eth", paths[1]))
    risk = exposure_history(scope, value, ANCHOR, window=200)
    assert "BTC contribution to replay volatility +33.33%." in risk.lines
    assert "ETH contribution to replay volatility +66.67%." in risk.lines
    assert any("weakest 40/200 replay days: 1.000." in line for line in risk.lines)
