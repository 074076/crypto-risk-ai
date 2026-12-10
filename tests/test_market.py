import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from cryptorisk import market
from cryptorisk.market import DEMO_CLOCK, DEMO_DATASET, daily_window, freshness, refresh, seed_demo
from cryptorisk.models import ErrorCode, Origin
from cryptorisk.providers import REGISTRY, CandleProvider
from cryptorisk.settings import Settings
from cryptorisk.store import MarketStore

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2025, 1, 4, 12, tzinfo=UTC)


def approve(tmp_path, **overrides):
    approval = {
        "scope": "local_smoke",
        "review_id": "automated-fixture",
        "provider": "coinbase",
        "endpoint": REGISTRY["coinbase"].endpoint,
        "region": "synthetic-tests",
        "reviewer": "test operator",
        "terms_reference": "fixture-only",
        "reviewed_on": "2025-01-01",
        "expires_on": "2030-01-01",
        "attribution": "Mock market data",
        "reachable": False,
        "schema_verified": False,
        "terms_reviewed": True,
        "storage_permitted": True,
        "display_permitted": True,
        "derived_analytics_permitted": True,
        "redistribution_permitted": False,
        "production_approved": False,
        "requests_per_second": 2,
    }
    approval.update(overrides)
    path = tmp_path / "approval.json"
    path.write_text(json.dumps(approval), encoding="utf-8")
    return Settings(data_dir=tmp_path, approval_file=path)


@pytest.mark.parametrize(
    "change",
    [
        {"endpoint": "https://invalid.example/candles"},
        {"provider": "kraken"},
        {"expires_on": "2025-01-03"},
        {"storage_permitted": False},
        {"display_permitted": False},
        {"derived_analytics_permitted": False},
        {"scope": "production", "production_approved": True},
        {"requests_per_second": 0},
    ],
)
def test_approval_does_not_enable_unapproved_scope(tmp_path, change):
    settings = approve(tmp_path, **change)
    assert settings.approval(NOW) is None


def test_no_approval_prevents_request(tmp_path):
    settings = Settings(data_dir=tmp_path)

    class ForbiddenAdapter:
        @property
        def source(self):
            pytest.fail("Unapproved adapter was accessed")

    with MarketStore(settings.database(Origin.OBSERVED), Origin.OBSERVED) as store:
        result = refresh(
            settings, store, daily_window(NOW, 3), adapter=ForbiddenAdapter(), clock=lambda: NOW
        )
    assert result.error == ErrorCode.UNAPPROVED


def test_live_path_offline_preserves_good_data_after_failure(tmp_path, provider_cases):
    settings = approve(tmp_path)
    approval = settings.approval(NOW)
    assert approval and settings.database(Origin.OBSERVED, approval).name.startswith("local-smoke-")
    body = provider_cases["closed_gapped_with_open_bar"]["body"]
    window = daily_window(NOW, 3)
    times = [NOW]
    replies = iter([httpx.Response(200, json=body), httpx.Response(200, json={"unexpected": True})])
    adapter = CandleProvider(
        "coinbase",
        transport=httpx.MockTransport(lambda _: next(replies)),
        clock=lambda: times[0],
        sleep=lambda _: None,
    )
    dataset = REGISTRY["coinbase"].dataset
    with MarketStore(
        settings.database(Origin.OBSERVED, approval), Origin.OBSERVED, clock=lambda: times[0]
    ) as store:
        result = refresh(settings, store, window, adapter=adapter, clock=lambda: times[0])
        assert result.error is None and not result.cached
        current = store.snapshot(dataset, window, NOW, NOW)
        assert freshness(current, NOW) == "Current" and len(current.candles) == 2
        assert len(current.missing) == 1
        assert current.events[0].revision.available_at == NOW
        assert current.last_success.raw_hashes
        reused = refresh(settings, store, window, adapter=adapter, clock=lambda: times[0])
        assert reused.cached and not reused.error
        times[0] += timedelta(hours=1)
        failed = refresh(settings, store, window, adapter=adapter, clock=lambda: times[0])
        assert failed.error == ErrorCode.SCHEMA
        cached = store.snapshot(dataset, window, times[0], times[0])
        assert cached.candles == current.candles
        assert cached.last_success == current.last_success
        assert cached.latest_attempt.error == ErrorCode.SCHEMA
        assert freshness(cached, NOW + timedelta(days=2)) == "Stale"


def test_seeded_demo_is_deterministic_and_identified(tmp_path):
    window = daily_window(DEMO_CLOCK, 30)
    settings = Settings(data_dir=tmp_path)
    with MarketStore(settings.database(Origin.SYNTHETIC), Origin.SYNTHETIC) as store:
        seed_demo(store)
        original = store.snapshot(DEMO_DATASET, window, DEMO_CLOCK)
        seed_demo(store)
        assert store.snapshot(DEMO_DATASET, window, DEMO_CLOCK) == original
    assert original.candles and original.missing
    assert not settings.database(Origin.OBSERVED).exists()


def test_dashboard_default_and_offline_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTORISK_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CRYPTORISK_APPROVAL_FILE", raising=False)
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert not app.exception and not app.get("plotly_chart")
    assert "Live data unavailable" in app.warning[0].value
    app.radio[0].set_value("Offline demo").run()
    assert not app.exception
    assert "Synthetic" in app.info[0].value
    assert len(app.get("plotly_chart")) == 2
    assert {metric.label for metric in app.metric} == {
        "Synthetic close",
        "Data freshness",
        "Eligible daily candles",
        "Missing intervals",
    }
    app.selectbox[0].set_value(7).run()
    assert app.metric[2].value.endswith("/ 7")
    assert not (tmp_path / "market.duckdb").exists()


def test_dashboard_with_authorized_mock_transport(tmp_path, monkeypatch):
    settings = approve(tmp_path)
    monkeypatch.setenv("CRYPTORISK_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CRYPTORISK_APPROVAL_FILE", str(settings.approval_file))
    anchor = datetime.now(UTC)
    start = daily_window(anchor, 1).start
    adapter = CandleProvider(
        "coinbase",
        sleep=lambda _: None,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json=[[int(start.timestamp()), 90, 120, 100, 110, 15]])
        ),
    )
    monkeypatch.setattr(market, "CandleProvider", lambda *_, **__: adapter)
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert app.button[0].label == "Refresh market data"
    app.button[0].click().run()
    assert not app.exception
    assert app.metric[0].value == "$110.00"
    assert app.metric[1].value == "Current"
    assert app.metric[2].value == "1 / 30"
    assert len(app.get("plotly_chart")) == 2


def test_provider_cooldown_across_windows_preserves_long_http_date_and_isolation(tmp_path):
    from email.utils import format_datetime

    from cryptorisk.quota import ProviderQuota

    settings = approve(tmp_path)
    ticks = [NOW]
    attempts = []
    limit_until = NOW + timedelta(hours=2)
    candlestick = [int(daily_window(NOW, 1).start.timestamp()), 90, 120, 100, 110, 15]

    def respond(request):
        attempts.append(request)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": format_datetime(limit_until)})
        return httpx.Response(200, json=[candlestick])

    source = CandleProvider(
        "coinbase",
        clock=lambda: ticks[0],
        sleep=lambda _: None,
        transport=httpx.MockTransport(respond),
    )
    path = tmp_path / "market.duckdb"
    with MarketStore(path, Origin.OBSERVED, clock=lambda: ticks[0]) as store:
        failed = refresh(
            settings, store, daily_window(NOW, 7), adapter=source, clock=lambda: ticks[0]
        )
        assert failed.error == ErrorCode.RATE_LIMIT
    ticks[0] += timedelta(minutes=30)
    with MarketStore(path, Origin.OBSERVED, clock=lambda: ticks[0]) as other_session:
        denied = refresh(
            settings, other_session, daily_window(NOW, 30), adapter=source, clock=lambda: ticks[0]
        )
        assert denied.error == ErrorCode.COOLDOWN and denied.next_request_at == limit_until
        assert len(attempts) == 1
        assert ProviderQuota(tmp_path).reserve("kraken", ticks[0], timedelta(minutes=15)) is None
        ticks[0] = limit_until
        recovery = refresh(
            settings, other_session, daily_window(NOW, 30), adapter=source, clock=lambda: ticks[0]
        )
        assert recovery.error is None and not recovery.cached
        assert len(attempts) == 2


def test_atomic_provider_reservation_across_sessions(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from cryptorisk.quota import ProviderQuota

    def acquire(_):
        return ProviderQuota(tmp_path).reserve("coinbase", NOW, timedelta(minutes=15))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(acquire, range(2)))
    assert results.count(None) == 1
    assert NOW + timedelta(minutes=15) in results


def test_dashboard_displays_quarantine_and_distinguishes_coverage(tmp_path, monkeypatch):
    settings = approve(tmp_path)
    monkeypatch.setenv("CRYPTORISK_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CRYPTORISK_APPROVAL_FILE", str(settings.approval_file))
    start = daily_window(datetime.now(UTC), 2).start
    suspect = int((start + timedelta(days=1)).timestamp())
    adapter = CandleProvider(
        "coinbase",
        sleep=lambda _: None,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json=[
                    [int(start.timestamp()), 90, 120, 100, 105, 15],
                    [suspect, 90, 120, 100, 110, 15],
                    [suspect, 90, 120, 100, 115, 15],
                ],
            )
        ),
    )
    monkeypatch.setattr(market, "CandleProvider", lambda *_, **__: adapter)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    app.button[0].click().run()
    assert not app.exception
    assert any(
        "1 quarantined intervals, including 1 conflicts" in item.value for item in app.warning
    )
    assert app.metric[0].value == "$105.00" and app.metric[2].value == "1 / 30"
    assert any("Coverage: 3.3% (Partial) · Quality: Degraded" in item.value for item in app.caption)


def test_proxy_failure_then_new_window_recovers_after_cooldown(tmp_path):
    settings = approve(tmp_path)
    ticks = [NOW]
    calls = []
    start = daily_window(NOW, 1).start

    def respond(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ProxyError("restricted test proxy")
        return httpx.Response(200, json=[[int(start.timestamp()), 90, 120, 100, 110, 15]])

    adapter = CandleProvider(
        "coinbase",
        clock=lambda: ticks[0],
        sleep=lambda _: None,
        transport=httpx.MockTransport(respond),
    )
    with MarketStore(tmp_path / "market.duckdb", Origin.OBSERVED, clock=lambda: ticks[0]) as store:
        failed = refresh(
            settings, store, daily_window(NOW, 7), adapter=adapter, clock=lambda: ticks[0]
        )
        assert failed.error == ErrorCode.NETWORK
        denied = refresh(
            settings, store, daily_window(NOW, 30), adapter=adapter, clock=lambda: ticks[0]
        )
        assert denied.error == ErrorCode.COOLDOWN and len(calls) == 1
        ticks[0] = denied.next_request_at
        window = daily_window(NOW, 30)
        result = refresh(settings, store, window, adapter=adapter, clock=lambda: ticks[0])
        assert result.error is None and len(calls) == 2
        assert store.snapshot(REGISTRY["coinbase"].dataset, window, ticks[0]).eligible_count == 1
