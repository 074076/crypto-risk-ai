"""Restart replay, immutable source storage and downstream permission checks."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace

import pytest

from cryptorisk.behaviour.archive import SentimentArchive
from cryptorisk.onchain.archive_store import store
from cryptorisk.onchain.evidence import ResearchCollection
from cryptorisk.onchain.sources import read_archive
from cryptorisk.predictive.ablation import training_panel
from cryptorisk.predictive.acquisition import _retain_sentiment, request
from cryptorisk.predictive.automatic import Receipt
from cryptorisk.predictive.panels import Panel
from cryptorisk.predictive.public_scope import (
    AUTO_ADMISSIONS,
    AUTO_PERMISSIONS,
    Admissions,
    automatic_sentiment,
    chain,
)

STAMP = datetime(2025, 1, 5, tzinfo=UTC)
DAY = timedelta(days=1)


def retained(folder, item, stamp, values):
    body = json.dumps(
        {
            "name": "Fear and Greed Index",
            "data": [
                {
                    "timestamp": str(int((STAMP - (3 - i) * DAY).timestamp())),
                    "value": str(value),
                    "value_classification": "Fear",
                }
                for i, value in enumerate(values)
            ],
            "metadata": {"error": None},
        }
    ).encode()
    digest = sha256(body).hexdigest()
    _retain_sentiment(folder, body, dict(url=item.url, downloaded=stamp.isoformat(), sha256=digest))
    return SentimentArchive(folder / "receipts", stamp, digest)


def test_restart_replays_only_eligible_sentiment_before_change_and_preserves_receipts(tmp_path):
    item = request("alternative-me", "BTC", "sentiment", "snapshot")
    first = retained(tmp_path, item, STAMP, (22, 24))
    latest = retained(tmp_path, item, STAMP + DAY, (22, 26, 30))
    state = {
        AUTO_ADMISSIONS: Admissions().admit(
            Receipt(item, "latest", data=latest), {item.provider}, STAMP + DAY
        ),
        AUTO_PERMISSIONS: {item.provider},
    }
    previous = automatic_sentiment(state, STAMP)
    assert previous.latest.value == 24
    current = automatic_sentiment(state)
    assert [r.value for r in current.readings] == [22, 26, 30]
    assert current.readings[0].receipt_digest == first.digest
    assert current.readings[0].retrieved_at == STAMP
    assert current.revised_days == (previous.latest.day,)
    assert current.latest.retrieved_at == STAMP + DAY
    state[AUTO_ADMISSIONS] = state[AUTO_ADMISSIONS].retain(set())
    state[AUTO_PERMISSIONS] = {item.provider}
    assert automatic_sentiment(state) is None


def test_coin_storage_replays_prior_values_and_blanks_for_exact_asset_window(tmp_path):
    item = request("coin-metrics", "BTC", "community", "snapshot")
    first_bytes = b"time,PriceUSD\n2009-01-03,1\n2009-01-04,2\n"
    latest_bytes = b"time,PriceUSD\n2009-01-03,3\n2009-01-04,\n"
    first = store(tmp_path, read_archive(first_bytes, "btc", STAMP, permitted=True), first_bytes)
    latest = store(
        tmp_path, read_archive(latest_bytes, "btc", STAMP + DAY, permitted=True), latest_bytes
    )
    state = {
        AUTO_ADMISSIONS: Admissions().admit(
            Receipt(item, "latest", data=latest), {item.provider}, STAMP + DAY
        ),
        AUTO_PERMISSIONS: {item.provider},
    }
    collection = chain(state)
    assert collection.archives == (latest,)
    assert [r.value for r in collection.view("btc", STAMP, permitted=True)] == [1, 2]
    clipped = collection.snapshot(
        "btc", STAMP + DAY, permitted=True, window=(date(2009, 1, 4), date(2009, 1, 4))
    )
    assert not clipped.rows and len(clipped.issues) == 1
    assert collection.view("eth", STAMP + DAY, permitted=True) == ()
    state[AUTO_PERMISSIONS] = set()
    assert not chain(state).archives
    with closing(sqlite3.connect(first.path)) as db, db:
        db.execute(
            "UPDATE archive SET body=? WHERE acquired=?",
            (b"corrupt", STAMP.isoformat(timespec="microseconds")),
        )
    with pytest.raises(ValueError, match="fingerprint"):
        ResearchCollection((latest,)).view("btc", STAMP, permitted=True)


def test_fitting_gate_retains_legacy_technical_inputs_and_withholds_automated_research_inputs():
    technical = SimpleNamespace(family="technical", witnesses=())
    sentiment = SimpleNamespace(
        family="sentiment", witnesses=(SimpleNamespace(source="https://api.alternative.me/fng/"),)
    )
    derivative = SimpleNamespace(
        family="derivatives",
        witnesses=(SimpleNamespace(source="https://data.binance.vision/data/futures/um/"),),
    )
    result = training_panel(Panel(None, ((technical, sentiment, derivative),)))
    assert result.features == ((technical,),)
    assert result.training_blocked == ("derivatives", "sentiment")


def test_checksum_qualified_paired_depth_stays_separate_from_executable_index(tmp_path):
    from io import BytesIO
    from zipfile import ZipFile

    from cryptorisk.intelligence.briefing import build_report
    from cryptorisk.intelligence.integrations import DERIVATIVE_PERMISSION
    from cryptorisk.intelligence.research import Research
    from cryptorisk.intelligence.universe import Basis, Cutoff
    from cryptorisk.predictive.acquisition import admit_payload

    item = request("binance-vision", "BTC", "book depth", "2025-01-03")
    csv = (
        "timestamp,percentage,depth,notional\n"
        "2025-01-03 00:00:00,-1,2,200\n2025-01-03 00:00:00,1,3,300\n"
        "2025-01-03 00:00:01,-1,4,400\n2025-01-03 00:00:01,1,6,600\n"
        "2025-01-03 00:00:02,-1,9,900\n"
    )
    out = BytesIO()
    with ZipFile(out, "w") as zipped:
        zipped.writestr(item.filename.replace(".zip", ".csv"), csv)
    raw = out.getvalue()
    checksum = f"{sha256(raw).hexdigest()}  {item.filename}".encode()
    day = admit_payload(item, raw, STAMP, checksum)
    assert (day.bid_notional, day.ask_notional, day.pairs, day.sampled) == (300, 450, 2, 3)
    with pytest.raises(ValueError, match="checksum"):
        admit_payload(item, raw, STAMP, b"invalid")
    allowed = Research(
        ResearchCollection(),
        frozenset({DERIVATIVE_PERMISSION}),
        Cutoff(STAMP, STAMP, Basis.LATEST),
        depth=(day,),
    )
    report = build_report(allowed, "Show Bitcoin order-book depth", "BTC", STAMP)
    assert "Median bid notional 300 USDT" in report.export()
    assert "Missing eligible depth" in report.export()
    from dataclasses import replace

    denied = build_report(
        replace(allowed, permissions=frozenset()), "Show Bitcoin depth", "BTC", STAMP
    )
    assert not denied.evidence


def test_named_crisis_comparison_remains_scope_gated_and_uses_fixed_dates():
    from cryptorisk.intelligence.briefing import build_report
    from cryptorisk.intelligence.research import Research
    from cryptorisk.intelligence.universe import Basis, Cutoff

    scope = Research(ResearchCollection(), frozenset(), Cutoff(STAMP, STAMP, Basis.LATEST))
    q = "Compare BTC and ETH during FTX collapse"
    denied = build_report(scope, q, "BTC", STAMP)
    assert "requires authorized crisis scope" in denied.export()
    assert not denied.evidence
    permitted = build_report(scope, q, "BTC", STAMP, crisis=True)
    assert permitted.question.comparison == "crisis"
    assert "2022-11-02 to 2022-11-21 UTC" in permitted.export()
    assert "ETH" in permitted.export() and "complete" in permitted.export()


def test_private_allocation_alternatives_use_the_existing_optimizer_after_consent():
    from test_intelligence import research
    from test_phase11c import ANCHOR, _archive

    from cryptorisk.intelligence.assistant import Conversation
    from cryptorisk.intelligence.briefing import build_report
    from cryptorisk.quant.portfolio import Holding, Mark, MarkBook, value_portfolio

    assets = ("bitcoin", "ethereum")
    marks = MarkBook(
        {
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
    )
    frozen = value_portfolio(
        tuple(Holding(asset=asset, account="example", quantity=Decimal(1)) for asset in assets),
        {},
        "USD",
        ANCHOR,
        marks,
    )
    paths = ([Decimal(100)], [Decimal(100)])
    for i in range(80):
        for offset, path in enumerate(paths):
            change = Decimal((i * (3 + offset) % (9 + offset)) - 4) / 1000
            path.append(path[-1] * (1 + change))
    scope = research(_archive("btc", paths[0]), _archive("eth", paths[1]))
    prompt = "Compare minimum variance and risk parity for my portfolio over 60 days"
    denied = build_report(scope, prompt, "BTC", ANCHOR, valuation=frozen)
    assert "risky-sleeve weights" not in denied.export()
    admitted = build_report(
        scope,
        prompt,
        "BTC",
        ANCHOR,
        valuation=frozen,
        context=Conversation(private_authorized=True),
    )
    assert "Minimum Variance risky-sleeve weights" in admitted.export()
    assert "Risk Parity risky-sleeve weights" in admitted.export()
    assert "omit transaction costs and are in-sample" in admitted.export()
