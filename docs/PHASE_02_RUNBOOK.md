# Phase 02 local runbook

Use a local machine and keep the server on loopback. No API key, subscription, exchange credentials or external AI service is required.

## Windows setup

1. Install [Git for Windows](https://git-scm.com/install/windows) and [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Open PowerShell. Run the commands below one line at a time. If you already cloned the project, open its folder instead.

```powershell
git clone https://github.com/074076/crypto-risk-ai.git
cd crypto-risk-ai
git switch --track origin/phase-02/quantitative-finance-engine
uv python install 3.12
uv sync --locked --python 3.12
$env:CRYPTORISK_COINLORE_LOCAL = "1"
uv run --locked streamlit run app.py
```

3. Open `http://127.0.0.1:8501` in your browser. Choose **CoinLore live evaluation** for market monitoring or **Portfolio** for local accounting.
4. In **Manual holdings**, enter the account, canonical asset ID such as `bitcoin`, quantity and optional basis or acquisition price and date. Use `USD`, `INR`, `EUR` or `GBP` for fiat. Use **Set holding** to add or replace an entry for that currency, account and asset.
5. In **Transaction ledger**, fund the account before adding a buy. Use unique sortable IDs for events on the same UTC date. Manual trades are dated at 00:00 UTC. For an example, download the synthetic template, upload it, review the preview, and confirm the import. Use a separate session or clear the ledger before entering real transactions.
6. Use **Enable descriptive historical research** and choose a 90-day window. Allow the shared request cooldown, then change tabs or settings to retry a pending history. View **Performance** for historical ledger analytics, **Risk** for estimates and unavailable reasons, and **Optimization** and **Monte Carlo** for hypothetical research.
7. Export the ledger if you want to preserve your entries. An export contains user transaction inputs. Store it privately. Session balances, uploaded portfolio contents and user marks have no built-in persistent store. Use **Clear portfolio session** to reset the session, and press Ctrl+C in PowerShell to stop the server.

## CSV format

Use UTF-8. Required fields are `id,timestamp,kind,account,asset,quantity`. Use an ISO 8601 timestamp with timezone, such as `2026-01-05T00:00:00Z`, and a decimal quantity without currency symbols. Include only supported named columns.

| Kind | Additional columns |
| --- | --- |
| `deposit`, `withdrawal` | None. The asset identifies the fiat currency. |
| `buy`, `sell` | `currency,price` and optional paired `fee_asset,fee`. |
| `transfer` | `destination` for the paired wallet entry. |
| `fee` | None. The asset and quantity identify the separately recorded trading or network cost. |
| `migration` | `target_asset,ratio`. |

Blank optional fields are ignored. Bounded preview checks structure and individual rows. Confirmation reconciles the whole ledger before replacing session data. Downloads protect spreadsheet formulas and never bundle provider data. User-supplied historical FX and marks must be eligible at their accounting anchors. The dashboard accepts current or separately entered exact-timestamp assumptions. There is no observed historical FX provider or bulk historical mark import.

Run the deterministic financial examples with `uv run --locked pytest -q tests/test_quant_finance.py`. See the [methodology](PHASE_02_METHODOLOGY.md) and [data coverage](PHASE_02_DATA_COVERAGE.md) for formulas and reasons a result may be unavailable.

## Remediation workflow

- Use **Enable descriptive historical research** to resolve eligible BTC and ETH transaction-date closes. A USD deposit and an explicitly priced USD trade can be replayed before the market-history window when their fees and settlement require no missing mark.
- Use **Optional dated transaction marks and FX** for an explicitly assumed, exact transaction-time input. Supply one line per quote as `timestamp,asset,currency,price`, such as `2026-01-05T00:00:00Z,USD,INR,85.20`. Keep observed closes and user inputs distinct. Intraday transactions can be accounted for with supplied eligible inputs, while exact intraday portfolio performance remains unavailable on daily closes.
- The current valuation refreshes automatically at the Phase 01 polling interval. Check provider time, data age and any partial-valuation message. Current marks and FX do not authorize historical accounting.
- The risk panel separates current full-capital exposure from a normalized risky sleeve. The optimizer and Monte Carlo views label the weights and assumptions used. Review both scenario drawdown measures if the scenario includes contributions.
- **Clear portfolio session** removes holdings, ledger, current and dated assumptions, and the upload preview. Portfolio exports contain user transactions only.
