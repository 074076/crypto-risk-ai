from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from cryptorisk.live import (
    KNOWN_ASSETS,
    OHLCV,
    TICKER,
    CoinLoreEvaluation,
    parse_history,
    parse_quotes,
)
from cryptorisk.models import ErrorCode
from cryptorisk.providers import ProviderError
from cryptorisk.quota import ProviderQuota

NOW = datetime(2025, 6, 10, 12, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def ticker(stamp=NOW):
    return {
        "data": [
            {
                "id": key,
                "symbol": symbol,
                "price_usd": "1.123456789123456789",
                "volume_24h_usd": "0",
                "market_cap_usd": "5.01",
                "percent_change_24h": "-0.25",
            }
            for key, (symbol, _) in KNOWN_ASSETS.items()
        ],
        "meta": {"currency": "USD", "synced_at": stamp.isoformat()},
    }


def history(asset="90", now=NOW):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "meta": {"coin_id": asset, "interval": "1d"},
        "data": [
            {
                "time": (midnight - timedelta(days=offset)).isoformat(),
                "open": "10",
                "high": "16",
                "low": "9",
                "close": "12",
                "volume": "20",
            }
            for offset in range(8)
        ],
    }


def test_multi_asset_usd_quotes_preserve_decimal_and_provider_stamp():
    quotes = parse_quotes(ticker(NOW - timedelta(seconds=42)), "digest", NOW)
    assert {item.symbol for item in quotes.rows} == {"BTC", "ETH", "SOL", "BNB", "XRP"}
    assert quotes.rows[0].price == Decimal("1.123456789123456789")
    assert quotes.rows[0].volume_usd_24h == 0 and quotes.rows[0].change_24h == Decimal("-0.25")
    assert quotes.sourced_at == NOW - timedelta(seconds=42)
    assert quotes.retrieved_at == NOW


@pytest.mark.parametrize(
    "field,value",
    [
        ("symbol", "ETH"),
        ("id", "999"),
        ("price_usd", "NaN"),
        ("price_usd", "0"),
        ("volume_24h_usd", "-1"),
        ("price_usd", True),
    ],
)
def test_quote_identity_and_value_rejections(field, value):
    payload = ticker()
    payload["data"][0][field] = value
    with pytest.raises(ProviderError, match="schema_error"):
        parse_quotes(payload, "digest", NOW)


@pytest.mark.parametrize(
    "meta",
    [
        {"currency": "USDT"},
        {"synced_at": "2025-06-10T12:12:00Z"},
        {"synced_at": "2025-06-10T12:00:00"},
    ],
)
def test_quote_currency_and_times_rejected(meta):
    payload = ticker()
    payload["meta"].update(meta)
    with pytest.raises(ProviderError, match="schema_error"):
        parse_quotes(payload, "digest", NOW)


def test_history_preserves_closed_bars_and_quarantines_invalid_ohlc():
    payload = history()
    payload["data"][1]["open"] = "80"
    batch = parse_history(payload, "90", "digest", NOW)
    assert len(batch.candles) == 6 and len(batch.quarantined) == 1
    assert all(candle.start.date() < NOW.date() for candle in batch.candles)
    with pytest.raises(ProviderError, match="schema_error"):
        parse_history(payload, "80", "digest", NOW)


def test_quote_schedule_coalesces_sessions_and_provider_lanes(tmp_path):
    now = [NOW]
    requested = []

    def respond(request):
        requested.append(request.url.path)
        result = ticker(now[0]) if request.url.path.endswith("ticker/") else history(now=now[0])
        return httpx.Response(200, json=result)

    service = CoinLoreEvaluation(
        tmp_path, clock=lambda: now[0], transport=httpx.MockTransport(respond)
    )
    first = service.current_quotes()
    assert first.batch is not None and service.current_quotes().batch == first.batch
    assert len(requested) == 1
    denied, reason = service.history_snapshot("90", 7)
    assert denied is None and reason == ErrorCode.COOLDOWN
    now[0] += timedelta(seconds=3)
    snapshot, error = service.history_snapshot("90", 7)
    assert error is None and snapshot.eligible_count == 7
    assert service.history_snapshot("90", 30)[0].eligible_count == 7
    assert len(requested) == 2
    now[0] += timedelta(minutes=3)
    assert service.current_quotes().batch.sourced_at == now[0]
    assert len(requested) == 3 and not list(tmp_path.glob("*.duckdb"))


def test_provider_retry_after_blocks_quote_and_history_lanes(tmp_path):
    quota = ProviderQuota(tmp_path)
    assert quota.reserve_endpoint("coinlore", "quote", NOW, timedelta(minutes=3)) is None
    end = NOW + timedelta(hours=1)
    quota.extend("coinlore", end)
    for lane in ["quote", "history"]:
        assert (
            quota.reserve_endpoint(
                "coinlore", lane, NOW + timedelta(minutes=5), timedelta(minutes=3)
            )
            == end
        )
    assert quota.reserve_endpoint("kraken", "quote", NOW, timedelta(minutes=3)) is None


def test_stale_outage_and_out_of_order_quote_preserve_last_batch(tmp_path):
    now = [NOW]
    replies = iter(
        [
            httpx.Response(200, json=ticker()),
            httpx.Response(503),
            httpx.Response(200, json=ticker(NOW - timedelta(minutes=1))),
        ]
    )
    service = CoinLoreEvaluation(
        tmp_path, clock=lambda: now[0], transport=httpx.MockTransport(lambda _: next(replies))
    )
    first = service.current_quotes().batch
    now[0] += timedelta(minutes=11)
    failed = service.current_quotes()
    assert failed.error == ErrorCode.OUTAGE and failed.batch == first and failed.batch.stale(now[0])
    now[0] += timedelta(minutes=3)
    older = service.current_quotes()
    assert older.error == ErrorCode.SCHEMA and older.batch == first


def test_local_ui_source_labels(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTORISK_COINLORE_LOCAL", "1")
    monkeypatch.setenv("CRYPTORISK_DATA_DIR", str(tmp_path))
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json=(
                ticker(datetime.now(UTC))
                if str(request.url).startswith(TICKER)
                else history(now=datetime.now(UTC))
            ),
        )
    )

    def fake_client(self, endpoint, params, asset_id="90"):
        from cryptorisk.live import CandleProvider, Provider, reference_dataset

        assert endpoint in (TICKER, OHLCV)
        return CandleProvider(
            Provider(reference_dataset(asset_id), endpoint, "CoinLore"),
            transport=transport,
            sleep=lambda _: None,
        ).fetch_payload(params, lambda _: None)

    monkeypatch.setattr(CoinLoreEvaluation, "_fetch", fake_client)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    assert not app.exception
    assert any(item.value == "Live Market Overview" for item in app.title)
    assert any("Near-real-time" in item.value for item in app.caption)
    assert app.table[0].value.shape[0] == len(KNOWN_ASSETS)


def test_history_restart_distinguishes_legacy_schedule_from_retry_after(tmp_path):
    now = [NOW]
    quota = ProviderQuota(tmp_path)
    quota.reserve_endpoint("coinlore", "daily-90", NOW, timedelta(days=1))
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json=history(now=now[0]))

    def restart():
        return CoinLoreEvaluation(
            tmp_path, clock=lambda: now[0], transport=httpx.MockTransport(respond)
        )

    assert restart().history_snapshot("90", 7) == (None, ErrorCode.COOLDOWN)
    quota.extend("coinlore", NOW + timedelta(minutes=12))
    now[0] += timedelta(minutes=6)
    assert restart().history_snapshot("90", 7) == (None, ErrorCode.COOLDOWN)
    now[0] += timedelta(minutes=6)
    service = restart()
    snapshot, error = service.history_snapshot("90", 7)
    assert error is None and snapshot.eligible_count == 7 and len(calls) == 1
    assert restart().history_snapshot("90", 7) == (None, ErrorCode.COOLDOWN)
    now[0] += timedelta(minutes=5)
    assert service.history_snapshot("90", 7)[0].eligible_count == 7 and len(calls) == 1
    assert restart().history_snapshot("90", 7)[0].eligible_count == 7 and len(calls) == 2


def test_live_smoke_rejects_seven_candles_for_annual_window(tmp_path, monkeypatch, capsys):
    from cryptorisk import live_check

    now = [NOW]

    def respond(request):
        payload = ticker(now[0]) if request.url.path.endswith("ticker/") else history(now=now[0])
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(
        live_check.time,
        "sleep",
        lambda seconds: now.__setitem__(0, now[0] + timedelta(seconds=seconds)),
    )
    service = CoinLoreEvaluation(
        tmp_path, clock=lambda: now[0], transport=httpx.MockTransport(respond)
    )
    assert live_check.run(service, 1, 365) == 1
    assert "PARTIAL, 7/365" in capsys.readouterr().out


def test_phase02_uses_validated_quotes_and_only_eligible_adjacent_history(tmp_path):
    from cryptorisk.quant.market_inputs import current_marks, historical_inputs

    now = [NOW]
    service = CoinLoreEvaluation(
        tmp_path,
        clock=lambda: now[0],
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json=ticker(now[0])
                if request.url.path.endswith("ticker/")
                else history(now=now[0]),
            )
        ),
    )
    batch = service.current_quotes().batch
    assert current_marks(batch, NOW).marks["bitcoin"].provenance == batch.digest
    assert not current_marks(batch, NOW - timedelta(seconds=1)).marks
    assert not current_marks(batch, NOW + timedelta(minutes=30)).marks
    now[0] += timedelta(seconds=3)
    snapshot, _ = service.history_snapshot("90", 7)
    start = NOW.date() - timedelta(days=6)
    returns, books, evidence = historical_inputs({"bitcoin": snapshot}, start, NOW.date(), now[0])
    assert len(books) == 7
    assert len(returns["bitcoin"].values) == 6
    assert evidence.permitted and evidence.origin == "observed"
    assert all(book.marks["bitcoin"].provenance for book in books.values())


def test_phase02_retrospective_book_retains_and_enforces_availability(tmp_path):
    from dataclasses import replace
    from datetime import time

    from cryptorisk.quant.market_inputs import historical_inputs
    from cryptorisk.quant.portfolio import MarkBook

    service = CoinLoreEvaluation(
        tmp_path,
        clock=lambda: NOW,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=history(now=NOW))),
    )
    snapshot, error = service.history_snapshot("90", 7)
    assert error is None
    series, replay, evidence = historical_inputs({"bitcoin": snapshot}, NOW.date(), NOW.date(), NOW)
    assert evidence.retrospective and series["bitcoin"].evidence.retrospective
    day = NOW.date()
    historical = replay[day].marks["bitcoin"]
    anchor = datetime.combine(day, time.min, UTC)
    assert historical.available_at > anchor
    assert historical.retrieved_at == NOW
    assert historical.instrument == snapshot.dataset.instrument.instrument_id
    assert historical.dataset == snapshot.dataset.dataset_id
    assert replay[day].valid(historical, anchor)
    assert not MarkBook(replay[day].marks).valid(historical, anchor)

    dataset_payload = snapshot.dataset.model_dump(mode="json")
    # A new validated class may coexist with a provider cache after Streamlit reload.
    from pydantic import create_model

    reloaded = create_model("ReloadedDataset", __base__=type(snapshot.dataset))
    equivalent = replace(snapshot, dataset=reloaded.model_validate(dataset_payload))
    rebuilt, _, _ = historical_inputs({"bitcoin": equivalent}, day, day, NOW)
    assert rebuilt["bitcoin"].values == series["bitcoin"].values
    changed = replace(
        snapshot, dataset=reloaded.model_validate(dataset_payload | {"provider": "other"})
    )
    from cryptorisk.quant.portfolio import FinanceError

    with pytest.raises(FinanceError, match="Ineligible research"):
        historical_inputs({"bitcoin": changed}, day, day, NOW)

    retracted = replace(
        snapshot,
        candles=tuple(c for c in snapshot.candles if c.start.date() != day - timedelta(days=1)),
    )
    result, _, _ = historical_inputs({"bitcoin": retracted}, day, day, NOW)
    assert not result["bitcoin"].values
