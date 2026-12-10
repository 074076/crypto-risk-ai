from datetime import UTC, datetime, timedelta

import httpx
import pytest

from cryptorisk.models import ErrorCode, MarketWindow
from cryptorisk.providers import REGISTRY, CandleProvider, ProviderError

NOW = datetime(2025, 1, 4, 12, tzinfo=UTC)
WINDOW = MarketWindow(start=datetime(2025, 1, 1, tzinfo=UTC), end=datetime(2025, 1, 5, tzinfo=UTC))


def make_source(handler, *, name="coinbase", sleeps=None):
    return CandleProvider(
        name,
        transport=httpx.MockTransport(handler),
        clock=lambda: NOW,
        sleep=(sleeps if sleeps is not None else []).append,
    )


def test_valid_gap_and_unclosed(provider_cases):
    case = provider_cases["closed_gapped_with_open_bar"]
    result = make_source(lambda _: httpx.Response(200, json=case["body"])).fetch(WINDOW)
    actual = [int(row.start.timestamp()) for row in result.candles]
    assert actual == case["expected"]["closed_starts"]
    assert result.candles[0].close == 101 and result.candles[0].volume == 5
    assert len(result.raw_hashes) == 1 and len(result.raw_hashes[0]) == 64
    expected_starts = {
        int(x.timestamp()) for x in WINDOW.starts(86_400) if x < NOW - timedelta(days=1)
    }
    assert sorted(expected_starts - set(actual)) == case["expected"]["missing_starts"]


def test_conflicting_duplicate_and_invalid_bounds(provider_cases):
    case = provider_cases["conflicting_duplicate_and_invalid_bounds"]
    result = make_source(lambda _: httpx.Response(200, json=case["body"])).fetch(WINDOW)
    assert not result.candles
    assert [int(ts.timestamp()) for ts in result.quarantined] == case["expected"][
        "quarantine_starts"
    ]


def test_exact_duplicates_are_idempotent(provider_cases):
    rows = provider_cases["closed_gapped_with_open_bar"]["body"]
    result = make_source(lambda _: httpx.Response(200, json=rows * 2)).fetch(WINDOW)
    assert len(result.candles) == 2 and not result.quarantined


@pytest.mark.parametrize("invalid", [0, -1, "NaN", True, "Infinity", "9" * 39])
def test_invalid_price_quarantines_observation(invalid):
    result = make_source(
        lambda _: httpx.Response(200, json=[[1735689600, 95, 106, invalid, 101, 5]])
    ).fetch(WINDOW)
    assert not result.candles and len(result.quarantined) == 1


@pytest.mark.parametrize("timestamp", ["1735689600", 1735689601, -86400, 1735689600000])
def test_unsupported_timestamps_return_schema_error(timestamp):
    with pytest.raises(ProviderError) as exc:
        make_source(lambda _: httpx.Response(200, json=[[timestamp, 95, 106, 100, 101, 5]])).fetch(
            WINDOW
        )
    assert exc.value.code == ErrorCode.SCHEMA


def test_schema_drift(provider_cases):
    with pytest.raises(ProviderError) as exc:
        make_source(
            lambda _: httpx.Response(200, json=provider_cases["schema_drift"]["body"])
        ).fetch(WINDOW)
    assert exc.value.code == ErrorCode.SCHEMA


def test_coinbase_pagination():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=[])

    window = MarketWindow(start=WINDOW.end - timedelta(days=365), end=WINDOW.end)
    make_source(respond).fetch(window)
    urls = [request.url for request in requests]
    assert len(urls) == 2
    assert urls[0].params["end"] == urls[1].params["start"]
    assert urls[1].params["end"] == window.end.isoformat()
    assert all(str(url).split("?")[0] == REGISTRY["coinbase"].endpoint for url in urls)


def test_kraken_quote_and_provisional_tail():
    rows = [
        [1735689600, "100.0", "106", "95", "101", "100", "5.5", 3],
        [1735862400, "101", "104", "100", "103", "102", "4", 2],
    ]
    result = make_source(
        lambda _: httpx.Response(200, json={"error": [], "result": {"XXBTZUSD": rows, "last": 1}}),
        name="kraken",
    ).fetch(WINDOW)
    assert len(result.candles) == 1
    assert str(result.candles[0].volume) == "5.5"


def test_kraken_wrong_currency_rejected():
    with pytest.raises(ProviderError) as exc:
        make_source(
            lambda _: httpx.Response(200, json={"error": [], "result": {"XXBTZEUR": []}}),
            name="kraken",
        ).fetch(WINDOW)
    assert exc.value.code == ErrorCode.SCHEMA


def test_rate_limit_waits_and_recovers(provider_cases):
    case = provider_cases["rate_limit"]
    sleeps = []
    responses = iter([httpx.Response(429, headers=case["headers"]), httpx.Response(200, json=[])])
    result = make_source(lambda _: next(responses), sleeps=sleeps).fetch(WINDOW)
    assert case["expected"]["backoff_seconds"] in sleeps
    assert not result.candles and len(sleeps) == 3


def test_excess_rate_limit_wait_does_not_retry():
    sleeps = []
    with pytest.raises(ProviderError) as exc:
        make_source(
            lambda _: httpx.Response(429, headers={"Retry-After": "600"}), sleeps=sleeps
        ).fetch(WINDOW)
    assert len(sleeps) == 1 and exc.value.code == ErrorCode.RATE_LIMIT


@pytest.mark.parametrize("status,expected", [(503, ErrorCode.OUTAGE), (451, ErrorCode.RESPONSE)])
def test_outage_and_rejected_requests(status, expected):
    sleeps = []
    with pytest.raises(ProviderError) as exc:
        make_source(lambda _: httpx.Response(status), sleeps=sleeps).fetch(WINDOW)
    assert exc.value.code == expected
    assert len(sleeps) == (5 if status == 503 else 1)


def test_timeout_exhaustion_and_no_leaked_request_details(caplog, provider_cases):
    assert provider_cases["read_timeout"]["error"] == "read_timeout"
    requests = []

    def respond(request):
        requests.append(request)
        raise httpx.ReadTimeout("sensitive upstream debug details", request=request)

    with pytest.raises(ProviderError) as exc:
        make_source(respond).fetch(WINDOW)
    assert exc.value.code == ErrorCode.TIMEOUT
    assert len(requests) == 3
    assert "upstream debug details" not in caplog.text and "timeout" in caplog.text


def test_proxy_denial_is_terminal_and_redacted(caplog):
    calls = []

    def denied(request):
        calls.append(request)
        raise httpx.ProxyError("untrusted proxy detail")

    with pytest.raises(ProviderError) as exc:
        make_source(denied).fetch(WINDOW)
    assert len(calls) == 1 and exc.value.code == ErrorCode.NETWORK
    assert "untrusted proxy detail" not in str(exc.value) + caplog.text


def test_redirect_never_followed():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/"})

    with pytest.raises(ProviderError) as exc:
        make_source(respond).fetch(WINDOW)
    assert len(calls) == 1 and exc.value.code == ErrorCode.RESPONSE


@pytest.mark.parametrize(
    "body,content_type,code",
    [
        (b"<html>blocked</html>", "text/html", ErrorCode.SCHEMA),
        (b"{", "application/json", ErrorCode.SCHEMA),
        (b" " * 2_000_001, "application/json", ErrorCode.RESPONSE),
    ],
)
def test_unsafe_or_invalid_payloads(body, content_type, code):
    with pytest.raises(ProviderError) as exc:
        make_source(
            lambda _: httpx.Response(200, content=body, headers={"Content-Type": content_type})
        ).fetch(WINDOW)
    assert exc.value.code == code


def test_long_retry_after_is_published_without_sleeping():
    sleeps, deadlines = [], []
    adapter = make_source(
        lambda _: httpx.Response(429, headers={"Retry-After": "7200"}), sleeps=sleeps
    )
    with pytest.raises(ProviderError) as exc:
        adapter.fetch(WINDOW, on_retry_after=deadlines.append)
    assert exc.value.code == ErrorCode.RATE_LIMIT
    assert deadlines == [NOW + timedelta(hours=2)] and len(sleeps) == 1


def test_network_budget_stops_before_new_request():
    fake_time = [0.0]
    requests = []

    def advance(_):
        fake_time[0] += 60

    source = CandleProvider(
        "coinbase",
        clock=lambda: NOW,
        monotonic=lambda: fake_time[0],
        sleep=advance,
        transport=httpx.MockTransport(requests.append),
    )
    with pytest.raises(ProviderError) as exc:
        source.fetch(WINDOW)
    assert exc.value.code == ErrorCode.TIMEOUT and not requests


def test_response_row_budget_rejects_even_small_payload():
    rows = [[1735689600, 95, 106, 100, 101, 5]] * 751
    with pytest.raises(ProviderError) as exc:
        make_source(lambda _: httpx.Response(200, json=rows)).fetch(WINDOW)
    assert exc.value.code == ErrorCode.SCHEMA
