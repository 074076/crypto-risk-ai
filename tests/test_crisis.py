"""Independent crisis, stress, chronology and cross-phase data safeguards."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest

from cryptorisk.crisis.catalogue import (
    CASES,
    MILESTONES,
    PUBLISHER,
    Milestone,
    Revision,
    Witness,
    admit_terra_release,
    chronology,
)
from cryptorisk.crisis.contagion import CreditEdge, propagate
from cryptorisk.crisis.evidence import assess, comparisons, reconstruct
from cryptorisk.crisis.history import gain_required, recover, replay, study
from cryptorisk.crisis.stress import (
    Custody,
    Shock,
    duration_loss,
    linear_equity,
    stress,
    stressed_volatility,
)
from cryptorisk.macro.contracts import Basis, Book
from cryptorisk.macro.markets import Instrument
from cryptorisk.macro.markets import Mark as HistoricalMark
from cryptorisk.macro.sources import read_archive
from cryptorisk.onchain.contracts import DAY, PERMISSION, midnight
from cryptorisk.onchain.sources import SPECS
from cryptorisk.quant.portfolio import Holding, Mark, MarkBook, value_portfolio

NOW = datetime(2026, 12, 12, 6, tzinfo=UTC)
ASSET = "bitcoin"


def fixtures(prices=None, *, cash=None, currency="USD"):
    prices = prices or [
        (ASSET, "own", D(1), D(40000)),
        ("ethereum", "own", D(1), D(30000)),
        ("solana", "own", D(1), D(20000)),
    ]
    holdings, marks = [], {}
    for asset, account, quantity, level in prices:
        holdings.append(Holding(asset=asset, account=account, quantity=quantity))
        if level is not None:
            marks[asset] = Mark(
                asset=asset,
                currency="USD",
                price=level,
                timestamp=NOW,
                source="fixture",
                origin="synthetic",
                basis="scenario",
            )
    if cash is None:
        cash = {("own", "USD"): D(10000)}
    return value_portfolio(tuple(holdings), cash, currency, NOW, MarkBook(marks))


def test_shocks_reconcile_exact_cash_included_and_require_explicit_account_scope():
    output = stress(
        fixtures(),
        (Shock(ASSET, (D("-.2"),)), Shock("ethereum", (D("-.3"),)), Shock("solana", (D("-.4"),))),
    )
    assert output.initial == D(100000)
    assert output.final == D(75000) and output.loss == D(25000)
    assert output.loss_fraction == D(".25")
    assert [p.market_loss for p in output.rows] == [D(8000), D(9000), D(8000), D(0)]
    with pytest.raises(ValueError, match="unmapped"):
        stress(fixtures(), (Shock("BTC", (D("-.2"),)),))


def test_depeg_and_custody_independent_losses_compound_only_on_post_price_exposure():
    value = fixtures([("usdc", "exchange", D(20000), D(1))], cash={})
    (depeg,) = stress(value, (Shock("usdc", target_price=D(".85")),)).rows
    assert (depeg.final, depeg.market_loss) == (D(17000), D(3000))
    custody = {"exchange": Custody(D(1), D(".3"), 60, True)}
    (custody_row,) = stress(value, (), custody).rows
    assert (custody_row.final, custody_row.custody_loss, custody_row.delayed_recovery) == (
        D(6000),
        D(14000),
        D(6000),
    )
    (sequential,) = stress(value, (Shock("usdc", (D("-.1"), D("-.2")), D(".1")),), custody).rows
    assert sequential.final == D(4320)
    assert sequential.custody_loss == D(10080)
    assert sequential.execution_loss == 0
    assert sequential.market_loss == D(5600)
    outside = fixtures(
        [("usdc", "exchange", D(20000), D(1)), ("usdc", "own", D(5000), D(1))], cash={}
    )
    assert stress(outside, (), custody).final == D(11000)


def test_missing_fx_and_unmapped_replay_never_publish_full_portfolio_loss():
    idx = fixtures(cash={("self", "EUR"): D(500)})
    output = stress(idx, ())
    assert output.loss is None and output.final is None and output.missing_marks == 1
    missing_mark = fixtures([(ASSET, "own", D(1), None)])
    assert stress(missing_mark, ()).initial is None
    output = replay(fixtures(), CASES["terra"], {}, NOW, permitted=True)
    assert output.unmapped_value == D(90000) and output.covered_value == D(10000)
    assert output.loss is None and output.final is None
    assert output.mode == "Current holdings under historical shocks"


def test_duration_margin_and_correlation_reference_values():
    assert duration_loss(D(100000), D(5), D(100)) == D(5000)
    assert linear_equity(
        D(3000), D(2), D(50000), D(".1"), D("-.2"), D(50), D(".1"), verified_linear=True
    ) == (D(10000), D(650))
    assert linear_equity(
        D(3000), D(-2), D(50000), D(".1"), D("-.2"), D(50), D(0), verified_linear=True
    ) == (D(-10000), D(4950))
    with pytest.raises(ValueError, match="Verified"):
        linear_equity(
            D(3000), D(2), D(50000), D(".1"), D("-.2"), D(50), D(0), verified_linear=False
        )
    assert stressed_volatility((0.5, 0.5), (0.2, 0.2), ((1, 0), (0, 1))) == pytest.approx(
        0.141421356237
    )
    assert stressed_volatility((0.5, 0.5), (0.2, 0.2), ((1, 1), (1, 1))) == pytest.approx(0.2)
    with pytest.raises(ValueError, match="semidefinite"):
        stressed_volatility(
            (0.2, 0.4, 0.4), (0.2, 0.2, 0.2), ((1, 0.9, 0.9), (0.9, 1, -0.9), (0.9, -0.9, 1))
        )
    with pytest.raises(ValueError, match="coefficients"):
        stressed_volatility((0.5, 0.5), (0.2, 0.2), ((1, 0), (1, 1)))


def test_contagion_iterates_cyclic_graph_once_and_disallows_duplicate_net_claims():
    edges = (CreditEdge("A", "B", D(20000)), CreditEdge("B", "A", D(6000)))
    outcome = propagate(
        {"A": D(10), "B": D(12000)}, {"A": D(".3"), "B": D(".5")}, frozenset("A"), edges
    )
    assert outcome.defaults == (("A",), ("B",))
    assert outcome.impairment == {"A": D(3000), "B": D(14000)}
    assert outcome.priced_edges == 2
    with pytest.raises(ValueError, match="unique"):
        propagate(
            {"A": D(10), "B": D(12000)}, {"A": D(".3"), "B": D(".5")}, frozenset("A"), edges + edges
        )


def test_drawdown_recovery_censoring_and_terminal_evidence():
    stamps = tuple(NOW + i * DAY for i in range(5))
    amounts = (D(100), D(120), D(60), D(90), D(120))
    points = tuple(zip(stamps, amounts, strict=True))
    depth, record = recover(points)
    assert depth == D(".5") and record.recovery == stamps[4]
    assert (record.to_trough_days, record.from_trough_days, record.underwater_days) == (1, 2, 3)
    assert record.gain_required == 1 and gain_required(D(".9")) == 9
    assert recover(points[:-1])[1].censored
    assert gain_required(D(1)) is None
    failed = (*points[:2], (stamps[2], D(0)))
    with pytest.raises(ValueError, match="terminal"):
        recover(failed)
    witness = Witness("https://example.com/fixture", "1" * 64, stamps[-1], "fixture")
    terminal = Milestone(
        "terminal-fixture",
        "terra",
        stamps[2].date(),
        "terminal",
        "Fixture terminal status",
        None,
        witness,
    )
    assert recover(failed, terminal=terminal)[0] == 1
    with pytest.raises(ValueError, match="continuous"):
        recover((points[0], points[2]))


def mark(day, value, *, source=None):
    scope = SPECS["btc"]
    instrument = Instrument(
        scope.dataset,
        "BTC",
        "USD",
        "continuous UTC",
        "crypto reference",
        "price",
        source or scope.url,
        PERMISSION,
    )
    return HistoricalMark(instrument, midnight(day), D(value), NOW, str(day))


def test_eligible_complete_historical_replay_benchmark_asset_existence_and_cutoff():
    case = replace(CASES["terra"], start=date(2022, 5, 6), end=date(2022, 5, 8))
    prices = tuple(
        mark(case.start + i * DAY, v)
        for i, v in zip(range(-3, 5), (90, 95, 100, 100, 80, 90, 100, 120), strict=True)
    )
    report = study(case, "BTC", prices, NOW, permitted=True)
    assert report.event_return == D("-.1") and report.maximum_drawdown == D(".2")
    assert report.benchmark == D(100) / D(90) - 1 or abs(
        report.benchmark - (D(100) / D(90) - 1)
    ) < D("1e-26")
    assert report.recovery.recovery == midnight(date(2022, 5, 9))
    assert report.pre_price_recovery == report.recovery.recovery
    assert study(case, "BTC", prices, NOW, permitted=True, recorded=True).window_missing == 3
    assert study(case, "BTC", prices, NOW - DAY, permitted=True).event_return is None
    assert study(case, "BTC", prices, NOW, permitted=False).event_return is None
    assert study(case, "BTC", prices[:4] + prices[5:], NOW, permitted=True).window_missing == 1
    assert study(CASES["depression"], "BTC", prices, NOW, permitted=True).reason.startswith("Asset")
    with pytest.raises(ValueError, match="previously approved"):
        study(
            case,
            "BTC",
            tuple(mark(p.close.date(), p.value, source="https://example.com") for p in prices),
            NOW,
            permitted=True,
        )
    valuation = fixtures([(ASSET, "self", D(1), D(40000))], cash={})
    assert replay(valuation, case, {"BTC": prices}, NOW, permitted=True).loss == D(4000)
    assert replay(valuation, case, {"BTC": prices}, NOW, permitted=True).final == D(36000)


def test_token_migrations_and_missing_delisted_assets_are_not_substituted():
    case = CASES["terra"]
    values = fixtures(
        [
            ("luna-original", "own", D(1), D(10)),
            ("lunc", "own", D(1), D(5)),
            ("terra-v2", "own", D(1), D(12)),
        ],
        cash={},
    )
    result = replay(values, case, {}, NOW, permitted=True)
    assert result.unmapped_value == D(27) and result.final is None
    assert [row.asset for row in result.rows] == ["luna-original", "lunc", "terra-v2"]


def test_source_admission_clocks_revisions_and_withdrawals_are_distinct():
    assert len(CASES) == 16
    payload = json.dumps(
        {
            "published_at": "2022-05-13T07:05:59Z",
            "html_url": PUBLISHER + "v0.5.20",
            "tag_name": "v0.5.20",
            "draft": False,
            "body": "make min spread to 100% to disable swap",
        }
    ).encode()
    item = admit_terra_release(payload, "v0.5.20", NOW, permitted=True)
    with pytest.raises(ValueError, match="identity"):
        admit_terra_release(payload, "v0.5.19", NOW, permitted=True)
    with pytest.raises(ValueError, match="approved"):
        admit_terra_release(payload, "v0.5.20", NOW, permitted=False)
    historic = datetime(2022, 5, 13, 8, tzinfo=UTC)
    assert chronology((item,), historic, recorded=False, permitted=True) == (item.milestone,)
    assert chronology((item,), historic, recorded=True, permitted=True) == ()
    assert chronology((item,), historic, recorded=False, permitted=False) == ()
    later = replace(item.receipt, acquired=NOW + DAY)
    corrected = Revision(
        item.key, later, replace(item.milestone, description="Fixture corrected", witness=later)
    )
    withdrawn = Revision(item.key, replace(later, acquired=NOW + 2 * DAY), None)
    assert chronology((item, corrected, withdrawn), NOW + DAY, recorded=True, permitted=True) == (
        corrected.milestone,
    )
    assert (
        chronology((item, corrected, withdrawn), NOW + 2 * DAY, recorded=True, permitted=True) == ()
    )
    with pytest.raises(ValueError, match="Conflicting"):
        chronology(
            (
                item,
                replace(
                    corrected,
                    receipt=item.receipt,
                    milestone=replace(corrected.milestone, witness=item.receipt),
                ),
            ),
            NOW,
            recorded=True,
            permitted=True,
        )
    # A 2022 fiscal enactment must not become an event within the 2020 COVID window.
    assert all(
        m.case != "covid"
        for m in chronology(MILESTONES, historic.replace(year=2020), recorded=False, permitted=True)
    )


def test_evidence_rebuilds_source_rows_rejects_forged_features_and_missing_vintages():
    series = read_archive(
        b"observation_date,UNRATE\n2026-10-01,4.2\n2026-11-01,4.1\n", "UNRATE", NOW, permitted=True
    )
    book = Book().add(series, permitted=True)
    evidence = assess(book, NOW, basis=Basis.LATEST, permitted=True)
    macro = next(x for x in evidence if x.rule.name == "Macroeconomic deterioration")
    assert macro.state == "Contradicted"
    assert macro.observation.value == D("-.1") and len(macro.observation.inputs) == 2
    original = reconstruct(book, NOW, basis=Basis.LATEST, permitted=True)
    with pytest.raises(ValueError, match="reconstructed"):
        assess(
            book,
            NOW,
            basis=Basis.LATEST,
            permitted=True,
            claims=(replace(original[0], value=D(99)),),
        )
    historical = assess(book, NOW, basis=Basis.RECORDED, permitted=True)
    assert all(x.state == "Insufficient evidence" for x in historical)
    assert all(state == "Unavailable" for _, state in comparisons(historical, evidence))
    assert all(
        x.state == "Insufficient evidence"
        for x in assess(book, NOW, basis=Basis.LATEST, permitted=False)
    )


def test_private_frozen_valuation_survives_initial_opt_in_and_clears_on_later_revocation(
    monkeypatch,
):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    from cryptorisk.crisis import FROZEN_KEY

    original_option = st.get_option
    monkeypatch.setattr(
        st,
        "get_option",
        lambda name: "127.0.0.1" if name == "server.address" else original_option(name),
    )
    script = """
import streamlit as st
from cryptorisk.crisis import FROZEN_KEY
from cryptorisk.crisis.dashboard import _scope_granted

if st.button("Freeze fixture"):
    st.session_state[FROZEN_KEY] = "private frozen snapshot"
if _scope_granted():
    st.text(st.session_state.get(FROZEN_KEY, "No frozen snapshot"))
"""
    app = AppTest.from_string(script).run()
    app.button[0].click().run()
    assert FROZEN_KEY in app.session_state
    assert not app.text
    app.checkbox(key="crisis-permitted").set_value(True).run()
    assert app.text[0].value == "private frozen snapshot"
    other = AppTest.from_string(script).run()
    other.checkbox(key="crisis-permitted").set_value(True).run()
    assert other.text[0].value == "No frozen snapshot"
    app.checkbox(key="crisis-permitted").set_value(False).run()
    assert FROZEN_KEY not in app.session_state
    app.checkbox(key="crisis-permitted").set_value(True).run()
    assert app.text[0].value == "No frozen snapshot"
