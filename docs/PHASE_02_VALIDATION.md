# Phase 02 validation record

Methodology `phase-02-v1`. Deterministic tests use synthetic transactions and synthetic daily Decimal returns. The tests compare outputs against closed-form calculations and handwritten cash and lot reconciliations. They use exact Decimal equality except where an analytic floating-point tolerance is specified.

| Independent fixture | Expected | Observed |
| --- | --- | --- |
| Buy one at 100 + 2; buy one at 110; sell one at 130 − 3 | USD 25 realized, 110 remaining basis, 915 cash after starting with 1,000 | 25, 110, 915 exactly |
| Sell 4 × 10⁻¹⁸ units against two acquisition lots and transfer the residual | USD 11 × 10⁻¹⁸ realized, 3 × 10⁻¹⁸ basis retained | Exact |
| USD 100 opening NAV, BTC +10%, USD 50 funding, BTC −10%, USD 5 fee | NAV 100, 160, 144; −1% TWR; BTC contribution 2.4375%; fees −3.4375% | Exact |
| Link +10% then −10%, with A contributions +6%, −4% and B +4%, −6% | A +1.6%, B −2.6%, total −1% | Exact |
| Annual flows −100, +110; then separate case −100, +230, −132 | +10%; roots at 10% and 20% in separate multiple-root case | +10% within pytest relative tolerance of 10⁻⁶; second estimate suppressed |
| Wealth 100, 120, 90, 120, 110; 1.21 growth over two years | Peak index 1, trough 2, recovery 3, maximum drawdown 25%; CAGR 10% | Drawdown exact; CAGR within 10⁻⁶ relative tolerance |
| Thirty daily returns alternating −1%, +3% | Annual vol `0.02 × sqrt(365 × 30/29)`, downside `0.01 × sqrt(365/2)`, Sharpe `0.01 × sqrt(365)/daily_sigma`, Sortino `sqrt(730)` | Each within 10⁻⁶ relative tolerance |
| Portfolio returns exactly twice benchmark returns | Beta 2, Pearson 1, tracking error half portfolio vol, IR equal to portfolio Sharpe at zero risk-free rate | Within 10⁻⁶ relative tolerance |
| Tail of 20 losses at 25%, remaining observations gains at 10% | At exact floor VaR −10%, ES +25%; below floor both unavailable | Exact at 400/2,000; both suppressed at 399/1,999 |
| Four daily returns −30%, −20%, −10%, +20%; confidence 62.5% | VaR 20%, ES 0.4/1.5 | Exact to Decimal context |
| Forty orthogonal returns ±1% and ±2% | Diagonal covariance `(40/39) × (0.0001, 0.0004)`, covariance 0, equal capital shares contribute 20% and 80% of volatility | Agreement within fixture tolerance, contributions reconcile |
| Same orthogonal covariance | Minimum-variance weights 80%/20%, equal-risk weights 66.6667%/33.3333% | Agreement within 10⁻⁵ absolute weight tolerance |
| Two independent +20% asset moves on consecutive days | Wealth 1.20 fixed initial weights and 1.21 daily rebalanced | Agreement within 10⁻⁶ relative tolerance |
| Joint bootstrap with a fixed seed | Same terminal values across repeated calls in the locked environment | Exact repeat |

Additional checks cover unknown assets, exhausted holdings, duplicates, unmatched transfers, invalid data, precision, stale and missing marks, explicit stablecoin depegs, FX, covariance conditioning, infeasible bounds, missing flow anchors, zero-volatility ratios, insolvency, CSV controls, browser-session isolation and provider snapshot eligibility.

## Observed app verification

On 2026-12-10 UTC, Chromium exercised the actual loopback Streamlit app. CoinLore's live market dashboard displayed a validated USD quote batch with source attribution and time. An illustrative CSV deposited USD 10,000, acquired 0.1 BTC at USD 55,000 and acquired 1 ETH at USD 2,500. The reported current NAV was USD 8,285.10 against genuine CoinLore marks. An independent browser context had empty portfolio state. The app reported 90/90 eligible aligned returns, −29.44% flow-adjusted historical TWR and 43.22% maximum drawdown. Benchmark wealth and active returns were available. The risk view showed both historical tail levels as unavailable. The optimizer produced feasible allocations and the seeded 500-path, 30-day joint scenario reported USD 8,808.13 median terminal wealth and 79.60% conditional loss frequency. The case uses hypothetical holdings and execution assumptions. Observed prices and returns remain attributed to CoinLore.

## Reproduce

```text
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv run --locked pytest -q
uv export --locked --no-emit-project --output-file requirements-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r requirements-audit.txt
```

The local Linux Python 3.12 suite passed all 113 tests, including 97 inherited tests and 16 new cases. Ruff, format verification and the locked dependency audit passed locally. The audit reported no known vulnerabilities.

The Phase 01 closure evidence remains in the [Phase 01 validation record](PHASE_01_VALIDATION.md#phase-01-final-closure). Independent review should focus on partial-lot conservatism, the daily flow-anchor valuation convention, IRR root search limits, VaR discontinuities, weighting constraints and source eligibility.

## Independent review remediation

The v1 results above describe the baseline. Phase 02 v2 targets the findings in the [remediation record](PHASE_02_REMEDIATION.md). In a separate Chromium run on December 10, 2026, genuine CoinLore reference data valued an illustrative ledger with a historical BTC network fee and USD cash. NAV was USD 18,204.96 at the initial batch and refreshed automatically to USD 18,208.66 when the provider source time advanced from 15:32:02 to 15:35:01 UTC. The remaining cash represented 65.92% of initial capital. The 90/90 matched USD risk and optimization views ran successfully. The full-year view showed 364/365 eligible returns per asset and both historical tail levels remained unavailable. The seeded scenario ran with both drawdown definitions displayed. A separate context started empty, and clearing removed the sample ledger and pending upload.

| Independent v2 fixture | Expected | Corrected outcome |
| --- | --- | --- |
| ACT/365 flows −100, +300, −225 | Genuine tangential IRR +50% | Resolved +50% within 1e−11 relative tolerance |
| ACT/365 flows −100, +200, −100.000000000001 | No real IRR | Unavailable because there is no resolved root |
| Same-instant +220 and −110 against −100 ÷ one year | +10% | +10% after exact netting |
| Repeated disposals of 21 units after redenomination of a lot with basis 0.999999999999999999 | Cash 22.000000000000000001 and realized gain 20.000000000000000001 | Exact at the final disposal |
| BTC acquisition paid partly through ETH disposal, transfer, ETH network fee, and subsequent settlement-currency sale fee | USD 94 NAV, +2 realized, −8 unrealized against 100 cash funding | Exact, including the ETH fee-asset disposal gains |
| Deposit and trade at USD/INR 80, revalue remaining currency and BTC at 85 | INR 8,840 NAV, INR 440 asset unrealized P&L | Exact, with current FX excluded from transaction reconciliation |
| Fund at NAV 100, hold through +10%, sell and withdraw all proceeds | End NAV zero and investment index 1.10 | Exact and labeled full withdrawal |
| Independent assets with equal negative means and volatility | One corner maximizes sample Sharpe when unconstrained | Chosen corner dominates every tested interior allocation |
| Strong positive or negative correlation and volatility ratio 1:2 | ERC weights 2/3 and 1/3 | Analytical weights with risk-budget residual below 1e−4 |
| Losses −3%, 0%, 2%, 7% at 62.5% confidence | VaR 2%, ES 5.333333…% | Exact under the stated Decimal convention |
| 800 cash and 200 risky assets | Cash 80%, risky sleeve 20%, modeled capital volatility one fifth of sleeve volatility | Independent covariance case agrees |
| Initial 100, two −10% days, 1,000 contribution after each return | Terminal 1,981, account-value drawdown 0%, investment drawdown 19% | All agree within numerical tolerance, in both rebalancing modes |

Coin Metrics results are separately labeled structural evidence in the [coverage report](PHASE_02_DATA_COVERAGE.md). Selected archive values were excluded from the app. Cases with unmatched timestamps, unsupported quotes, failed provider acquisitions, ambiguous roots or ineligible metric windows render unavailable rather than borrowing other data.

The final local Linux Python 3.12 run passed 149 tests, including all 113 cases from the reviewed revision and all 97 inherited Phase 01 cases. Ruff and formatting checks passed. The locked dependency audit reported no known vulnerabilities. A final-head browser valuation separately reconciled USD −761.54 economic P&L to USD −761.54 unrealized asset P&L, with zero realized P&L and zero residual. The [pull request](https://github.com/074076/crypto-risk-ai/pull/3) records the final commit and CI matrix results.

A subsequent full Chromium rerun from the corrected dashboard reused the approved in-memory market cache after a Streamlit module reload. The original strict model-object comparison rejected an equivalent cached instrument across the reload. The bridge now compares the complete validated dataset fields. A regression accepts equivalent payloads and rejects a changed provider. The rerun valued the illustrative BTC/ETH ledger at USD 18,190.20, recorded USD −5.50 in realized network-fee accounting, and reported 65.97% cash. It reproduced 90 matched returns, the 364/365 C2 suppression, the efficient frontier, both scenario drawdowns and session isolation.
