"""Phase 11B observations stay within their source, market and interpretation scope."""

from dataclasses import replace
from decimal import Decimal

import pytest
from test_intelligence import ANCHOR, NOW, item, research, sample, w
from test_phase11_briefing import _revision, sections

from cryptorisk.intelligence.assistant import Conversation
from cryptorisk.intelligence.briefing import build_report
from cryptorisk.intelligence.event_review import EventLedger, select_event
from cryptorisk.intelligence.research import market_features
from cryptorisk.intelligence.universe import Basis, Cutoff, MarketRow
from cryptorisk.onchain.contracts import Metric
from cryptorisk.onchain.sources import read_archive
from cryptorisk.predictive.acquisition import request
from cryptorisk.predictive.variables import identify
from cryptorisk.quant.portfolio import Holding, Mark, MarkBook, value_portfolio


@pytest.mark.parametrize(
    "query",
    [
        "What did the latest Solana outage reveal?",
        "Investigate the latest SOL hack",
        "Which regulatory decision affected Solana?",
        "Was case-1 a network outage?",
        "Explain the latest Solana incident",
        "What happened in event case-100?",
    ],
)
def test_unrelated_client_publication_cannot_answer_other_event_categories(query):
    release = _revision("r1", -1)
    ledger = EventLedger().append(release)
    permissions = frozenset({release.permission})
    cut = Cutoff(ANCHOR, NOW, Basis.LATEST)
    assert select_event(ledger, cut, permissions, "SOL", query) is None
    assert select_event(ledger, cut, permissions, "SOL", "Latest SOL client release?") == release
    assert select_event(ledger, cut, permissions, "SOL", "Assess event case-1") == release
    report = build_report(
        research(), query, "SOL", ANCHOR, events=ledger, event_permissions=permissions
    )
    assert not report.evidence and "No eligible publisher record" in report.export()


def test_registered_measurements_prevent_reference_archives_becoming_venue_fallbacks():
    spot = identify(request("binance-vision", "BTC", "spot daily REST", "2026-11"))
    chain = identify(request("coin-metrics", "LTC", "community", "snapshot"))
    assert spot.quote == "USDT" and len(spot.routes) == 2
    assert chain.quote == "USD" and len(chain.routes) == 1
    assert all(r.provider == "binance-vision" for r in spot.routes)
    with pytest.raises(ValueError, match="Noncanonical"):
        identify(replace(spot.routes[0], url=chain.routes[0].url))


def test_dash_unsupported_fee_does_not_become_a_fee_or_discard_approved_observations():
    content = b"time,TxCnt,AdrActCnt,FeeTotNtv,SplyCur,PriceUSD\n2014-01-19,4,7,-10,100,0.5\n"
    archive = read_archive(content, "dash", NOW, permitted=True)
    assert not any(row.metric == Metric.FEES for row in archive.rows)
    assert {row.metric for row in archive.rows} == {
        Metric.ACTIVE,
        Metric.PRICE,
        Metric.SUPPLY,
        Metric.TRANSACTIONS,
    }
    assert archive.rows[0].asset.symbol == "DASH"


def test_expanding_the_reference_cohort_cannot_activate_market_breadth():
    cohort = tuple(
        MarketRow(
            replace(
                item(f"asset{i}"),
                existence_basis="reference archive bound; exchange membership unverified",
            ),
            Decimal(100),
            Decimal(90),
            Decimal(".1"),
            above_average=True,
            witnesses=(w(),),
        )
        for i in range(22)
    )
    assert market_features(cohort, ANCHOR) == ()


def test_consented_exposure_replay_uses_old_tail_floor_and_keeps_all_input_witnesses():
    mark = Mark(
        asset="bitcoin",
        currency="USD",
        price=Decimal(100),
        timestamp=ANCHOR,
        source="private fixture",
        basis="user mark",
        origin="user-entered",
    )
    valuation = value_portfolio(
        (Holding(asset="bitcoin", account="fixture", quantity=Decimal(1)),),
        {("fixture", "USD"): Decimal(100)},
        "USD",
        ANCHOR,
        MarkBook({"bitcoin": mark}),
    )
    scope = research(sample(count=500))
    user = Conversation(private_authorized=True)
    report = build_report(
        scope, "My portfolio VaR over 420 days", "BTC", ANCHOR, context=user, valuation=valuation
    )
    evidence = sections(report)["Portfolio risk implications"]
    assert "420/420 aligned daily returns" in evidence[0].text
    assert any("Historical VaR (95% empirical one-day tail)" in row.text for row in evidence)
    assert any("Expected shortfall amount" in row.text for row in evidence)
    assert len(report.evidence) == 421 and report.private_anchor == valuation.anchor
    insufficient = build_report(
        scope, "My portfolio VaR over 390 days", "BTC", ANCHOR, context=user, valuation=valuation
    )
    assert "Insufficient tail sample" in insufficient.export()
    without_consent = build_report(scope, "My portfolio VaR", "BTC", ANCHOR, valuation=valuation)
    assert without_consent.private_anchor is None and not without_consent.evidence


def test_terra_metadata_is_automatic_and_revocable_without_becoming_an_outage():
    import json

    from cryptorisk.crisis.catalogue import PUBLISHER, RELEASES
    from cryptorisk.intelligence.event_review import admitted_events
    from cryptorisk.predictive.acquisition import admit_payload
    from cryptorisk.predictive.automatic import Receipt
    from cryptorisk.predictive.public_scope import (
        AUTO_ADMISSIONS,
        AUTO_PERMISSIONS,
        Admissions,
        releases,
    )
    from cryptorisk.predictive.terra_events import TerraPublication

    key = "v0.5.19"
    _, _, required = RELEASES[key]
    source = request("terra-releases", key, "protocol interventions", "snapshot")
    raw = json.dumps(
        {
            "published_at": "2022-05-12T02:00:00+00:00",
            "html_url": PUBLISHER + key,
            "tag_name": key,
            "draft": False,
            "body": required,
        }
    ).encode()
    record = admit_payload(source, raw, NOW, None)
    active = frozenset({source.provider})
    ledger = Admissions().admit(Receipt(source, "fixture", None, record), active, NOW)
    state = {AUTO_ADMISSIONS: ledger, AUTO_PERMISSIONS: active}
    scope = research()
    events, grants = admitted_events(
        scope,
        (),
        (),
        crisis=True,
        interventions=releases(state, scope.cutoff, kind=TerraPublication),
    )
    row = next(
        row
        for row in events.visible(scope.cutoff, grants)
        if row.event.identity == record.events[0].identity
    )
    assert row.event.category == "protocol intervention" and row.event.received == NOW
    report = build_report(
        scope, "Assess event terra-staking", "BTC", ANCHOR, events=events, event_permissions=grants
    )
    assert (
        report.question.route == "event"
        and "protocol intervention · terra-staking" in report.export()
    )
    assert select_event(events, scope.cutoff, grants, "SOL", "latest SOL outage") is None
    state[AUTO_PERMISSIONS] = frozenset()
    assert releases(state, scope.cutoff, kind=TerraPublication) == ()
