"""Keyless acquisition and admission without contacting providers in ordinary CI."""

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from cryptorisk.macro.contracts import Basis, Book
from cryptorisk.predictive.acquisition import acquire, request
from cryptorisk.predictive.automatic import discovery, refresh_public

NOW = datetime(2026, 12, 13, 14, tzinfo=UTC)


class WireBytes(httpx.SyncByteStream):
    def __init__(self, value):
        self.value = value

    def __iter__(self):
        yield self.value


def test_public_discovery_uses_closed_periods_and_strict_provider_identities():
    spot, derivatives = discovery(date(2027, 1, 17))[1:3]
    assert sorted({r.period for r in spot if r.asset == "BTC" and len(r.period) == 7}) == [
        "2026-10",
        "2026-11",
        "2026-12",
    ]
    assert "2020-08-12/2021-01-01" in {r.period for r in spot if r.asset == "SOL"}
    assert {(r.asset, r.period) for r in derivatives if r.feed == "positioning"} == {
        ("BTC", "2026-12-31"),
        ("ETH", "2026-12-31"),
    }
    assert all("api_key" not in row.url for lane in discovery(NOW.date()) for row in lane)
    with pytest.raises(ValueError):
        request("fred", "NOT_APPROVED", "latest levels", "snapshot")


def test_automatic_data_gate_precedes_network_and_local_storage(tmp_path):
    target = tmp_path / "private"

    def fail(*args, **kwargs):
        pytest.fail("Permissionless source made a request")

    assert refresh_public(target, permissions=set(), downloader=fail) == ()
    with pytest.raises(ValueError):
        refresh_public(target, permissions={"alfred"}, downloader=fail)
    assert not target.exists()


def test_refresh_keeps_actual_receipt_and_previous_verified_data(tmp_path):
    current = NOW
    status = 200
    value = b"observation_date,UNRATE\n2026-10-01,4.2\n2026-11-01,.\n"
    calls = []
    item = request("fred", "UNRATE", "latest levels", "snapshot")

    def transport(req):
        calls.append(str(req.url))
        return httpx.Response(status, stream=WireBytes(value))

    def clock():
        return current

    def pace(seconds):
        nonlocal current
        current += timedelta(seconds=seconds)

    def download(items, root, **kwargs):
        return acquire(
            tuple(r for r in items if r == item),
            root,
            pace=pace,
            transport=httpx.MockTransport(transport),
            **kwargs,
        )

    def refresh():
        return next(
            r
            for r in refresh_public(
                tmp_path, permissions={"fred"}, clock=clock, downloader=download
            )
            if r.item == item
        )

    first = refresh()
    assert first.status == "Downloaded and validated"
    assert first.coverage["eligible_records"] == 1
    assert first.coverage["missing_periods"] == ["2026-11-01"]
    assert first.data.receipt.origin == "direct"
    assert first.data.rows[0].published is None
    book = Book().add(first.data, permitted=True)
    assert not book.view("UNRATE", current, Basis.PUBLIC, permitted=True).observations
    assert refresh().status == "Verified cache"
    assert calls == [item.url]

    current += timedelta(days=1)
    repeated = refresh()
    assert repeated.coverage["downloaded"] == first.coverage["downloaded"]
    assert len(calls) == 2

    current += timedelta(days=1)
    status = 404
    failed = refresh()
    assert "HTTP 404" in failed.status
    assert failed.data.receipt == first.data.receipt

    current += timedelta(days=1)
    status = 200
    value = b"observation_date,UNRATE\n2026-10-01,4.3\n2026-11-01,4.5\n"
    changed = refresh()
    assert changed.coverage["eligible_records"] == 2
    assert changed.data.receipt.acquired > first.data.receipt.acquired
    manifest_path = next(tmp_path.rglob("UNRATE.csv.manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["sha256"] == changed.data.receipt.fingerprint
    assert manifest["public_redistribution"] is False
