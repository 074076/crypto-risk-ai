"""Authorization, registered fallbacks and evidence graph checks."""

from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from test_automatic_acquisition import NOW, WireBytes
from test_intelligence import ANCHOR, research, sample

from cryptorisk.intelligence.blockers import REGISTRY, missing_requirements
from cryptorisk.intelligence.dependencies import evidence_packet
from cryptorisk.intelligence.indices import METHODS
from cryptorisk.intelligence.universe import Basis, Cutoff
from cryptorisk.macro.sources import read_archive
from cryptorisk.onchain.contracts import PERMISSION
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.predictive import public_scope
from cryptorisk.predictive.acquisition import acquire, request
from cryptorisk.predictive.automatic import Receipt, refresh_public, routes


def test_revocation_filters_dataset_receipts_after_independent_collection_changes():
    btc = sample("btc")
    eth = sample("eth")
    req = request("coin-metrics", "BTC", "community", "snapshot")
    auto = Receipt(req, "cached", None, btc)
    allowed = frozenset({"coin-metrics", "fred"})
    fred = read_archive(b"observation_date,UNRATE\n2026-11-01,4.2\n", "UNRATE", NOW, permitted=True)
    macro = Receipt(request("fred", "UNRATE", "latest levels", "snapshot"), "cached", None, fred)
    ledger = public_scope.Admissions().admit(auto, allowed, NOW).admit(macro, allowed, NOW)
    separate_session = {}
    state = {
        public_scope.AUTO_ADMISSIONS: ledger,
        public_scope.AUTO_PERMISSIONS: allowed,
        "onchain-scope-granted": True,
    }
    assert public_scope.chain(state).archives == (btc,)
    state["onchain-collection"] = ResearchCollection().add(eth, permitted=True)
    assert public_scope.chain(state).archives == (eth, btc)
    assert public_scope.chain(separate_session).archives == ()
    assert public_scope.macro(state).snapshots == (fred,)
    with pytest.raises(ValueError, match="identity differs"):
        ledger.admit(replace(auto, data=eth), allowed, NOW)

    state[public_scope.AUTO_PERMISSIONS] = frozenset({"fred"})
    # Navigation and caches use the current permission projection, even before cleanup.
    assert public_scope.chain(state).archives == (eth,)
    assert public_scope.macro(state).snapshots == (fred,)
    with pytest.raises(ValueError, match="scope is inactive"):
        ledger.admit(auto, {"fred"}, NOW)
    state[public_scope.AUTO_ADMISSIONS] = ledger.retain({"fred"})
    state[public_scope.AUTO_PERMISSIONS] = allowed
    assert public_scope.chain(state).archives == (eth,)
    state[public_scope.AUTO_ADMISSIONS] = state[public_scope.AUTO_ADMISSIONS].admit(
        auto, allowed, NOW
    )
    assert public_scope.chain(state).archives == (eth, btc)


def test_fallback_is_same_market_and_ingests_original_alternate_receipt(tmp_path):
    item = request("binance-vision", "BTC", "spot daily REST", "2026-11")
    zip_request, rest = routes(item)
    assert zip_request.asset == rest.asset and zip_request.period == rest.period
    assert "/spot/" in zip_request.url and "BTCUSDT" in rest.url
    futures = request("binance-vision", "BTC", "funding", "2026-11")
    assert routes(futures) == (futures,)
    assert routes(replace(item, url="https://example.invalid/")) != (zip_request, rest)
    clock = NOW
    contacts = []
    blocked = False

    def pace(seconds):
        nonlocal clock
        clock += timedelta(seconds=seconds)

    def response(req):
        contacts.append(req.url.host)
        if req.url.host == "data.binance.vision":
            if blocked:
                return httpx.Response(403, stream=WireBytes(b""))
            raise httpx.ProxyError("CONNECT denied")
        import json
        from datetime import UTC, datetime

        start = datetime(2026, 11, 1, tzinfo=UTC)
        payload = []
        for n in range(30):
            opened = int((start + timedelta(days=n)).timestamp()) * 1000
            payload.append(
                [
                    opened,
                    "100",
                    "110",
                    "95",
                    "105",
                    "2",
                    opened + 86399999,
                    "200",
                    3,
                    "1",
                    "100",
                    "0",
                ]
            )
        return httpx.Response(200, stream=WireBytes(json.dumps(payload).encode()))

    def downloader(items, root, **kwargs):
        selected = tuple(r for r in items if r in (zip_request, rest))
        if not selected:
            return []
        return acquire(selected, root, transport=httpx.MockTransport(response), pace=pace, **kwargs)

    def result(root):
        return next(
            r
            for r in refresh_public(
                root, permissions={"binance-vision"}, clock=lambda: clock, downloader=downloader
            )
            if r.requested == item
        )

    observed = result(tmp_path / "network")
    assert observed.item == rest and observed.coverage["eligible_records"] == 30
    assert observed.coverage["instrument"] == "BTCUSDT Spot"
    assert (
        "Approved alternate" in observed.status and "before a publisher response" in observed.status
    )
    clock += timedelta(days=2)
    assert result(tmp_path / "network").item == rest
    assert contacts == ["data.binance.vision", "data-api.binance.vision"]

    contacts.clear()
    blocked = True
    rejected = result(tmp_path / "publisher")
    assert rejected.item == zip_request and rejected.coverage is None
    assert "HTTP 403" in rejected.status and contacts == ["data.binance.vision"]


def test_interrupted_automatic_lane_resumes_without_waiting_a_day(tmp_path):
    paused = False
    attempts = []

    def cancel():
        return paused

    def interrupt(items, root, **kwargs):
        nonlocal paused
        attempts.append(items[0])
        paused = True
        return []

    assert (
        refresh_public(
            tmp_path, permissions={"gpo"}, clock=lambda: NOW, cancel=cancel, downloader=interrupt
        )
        == ()
    )
    paused = False
    refresh_public(
        tmp_path, permissions={"gpo"}, clock=lambda: NOW, cancel=cancel, downloader=interrupt
    )
    assert len(attempts) == 2


def test_revoked_roots_invalidate_dependent_scores_without_manufacturing_evidence():
    scope = research(sample())
    snapshot = scope.snapshot("BTC", ANCHOR)
    packet = evidence_packet(snapshot)
    assert set(REGISTRY) == set(METHODS)
    roots = [node for node in packet.nodes if node.witness is not None]
    assert len(roots) == len({node.witness for node in roots})
    assert packet.denied(frozenset({PERMISSION}), snapshot.cutoff) == frozenset()
    impacted = packet.denied(frozenset(), snapshot.cutoff)
    assert {"feature:volatility", "feature:drawdown", "IDX-01"} <= impacted
    assert "IDX-05" not in impacted
    missing = {name for name, _, _ in missing_requirements(packet)}
    assert {"funding", "sentiment", "depth", "cftc"} <= missing
    strict = research(sample(), cutoff=Cutoff(ANCHOR, snapshot.cutoff.recorded, Basis.RECORDED))
    strict_packet = evidence_packet(strict.snapshot("BTC", ANCHOR))
    assert all(value is None for _, value, _, _ in strict_packet.scores)
    assert not any(node.witness for node in strict_packet.nodes)
    assert snapshot.identity == packet.snapshot


def test_automatic_software_release_obeys_independent_consent_and_information_clocks():
    from dataclasses import asdict
    from datetime import UTC, datetime
    from json import dumps

    from cryptorisk.predictive.acquisition import admit_payload, validate

    item = request("solana-releases", "agave", "releases", "snapshot")
    observed = datetime(2026, 11, 1, tzinfo=UTC)
    payload = dumps(
        [
            {
                "id": 12,
                "tag_name": "v2.3.7",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/anza-xyz/agave/releases/tag/v2.3.7",
                "published_at": observed.isoformat(),
                "body": "No executable content",
            }
        ]
    ).encode()
    assert validate(item, payload, NOW, None) == ("2026-11-01", "2026-11-01", 1, None)
    batch = admit_payload(item, payload, NOW, None)
    allowed = frozenset({"solana-releases"})
    ledger = public_scope.Admissions().admit(Receipt(item, "validated", None, batch), allowed, NOW)
    state = {public_scope.AUTO_ADMISSIONS: ledger, public_scope.AUTO_PERMISSIONS: allowed}
    public = Cutoff(observed, NOW, Basis.PUBLIC)
    recorded = Cutoff(observed, NOW, Basis.RECORDED)
    events = public_scope.releases(state, public)
    assert len(events) == 1 and events[0].family == "anza-xyz/agave:v2.3"
    assert events[0].category == "client software release" and events[0].received == NOW
    assert "No executable content" not in repr(asdict(events[0]))
    assert public_scope.releases(state, recorded) == ()
    state[public_scope.AUTO_PERMISSIONS] = frozenset()
    assert public_scope.releases(state, public) == ()
