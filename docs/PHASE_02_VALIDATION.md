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
