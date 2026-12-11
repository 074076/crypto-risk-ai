# Phase 05 validation

The repository owner merged PR #5 at `9ba2ca3f5a74f73324de1e930d6610611590d0b5`. Its tree matches reviewed revision `406f1700bba35d9a397f4ba8182456a401990385`. The inherited 239-case suite passed before implementation. PRODUCT_VISION.md and dependency files match the approved baseline. [Phase 04 merge](https://github.com/074076/crypto-risk-ai/pull/5)

## Independent calculations

| Fixture | Expected and observed result |
| --- | --- |
| Eight-hour rate 0.01% | Daily 0.03%, simple annual 10.95%. |
| Fixed linear notional 10,000, rate 0.01% | Long −1, short +1 in settlement units. |
| Long variable exposures at 10,000 and 24,000, rates +0.01% and −0.02% | −1 + 4.8 = +3.8 settlement units. |
| 100 inverse contracts, USD 100 face, mark USD 50,000 | 10,000 USD quote face, 0.2 BTC base equivalent. A +0.01% long payment is −0.00002 BTC. |
| 100 BTC OI with price rising from 50,000 to 55,000 | Quote exposure increases from 5.0m to 5.5m, solely from valuation. Adding 10 BTC at the final price increases the quantity component by 550,000. |
| Spot 100, dated future 102, 30 days | 2% premium and approximately 24.3333% simple annualized basis. |
| 60% long accounts and 40% short | 1.5 account ratio. |
| 60 taker buy, 40 taker sell | 0.20 signed imbalance and 20 signed volume units. |
| Covered shares 50/30/20 | HHI 0.38 and effective count approximately 2.6316. |
| Beginning AUM 100m, return 10%, ending 110m or 115m | Estimated net flow zero or 5m respectively. |
| Beginning 100 shares, split 2:1, ending 210 shares, NAV 20 | 10 adjusted new shares and 200 units estimated flow. |
| COT longs 1,000, shorts 700, fixture multiplier 5 BTC | +300 contracts, +1,500 BTC. |
| Duplicate cumulative forced-order execution update | One observed order with incremental execution after the anchor. Pending quantity contributes zero. |

Regression cases additionally cover release and receipt clocks, future timestamps, conflicting amendments, funding gaps, stale basis, expiry, unit separation, sample scope, unsafe archive contents and malformed data. [Fixture tests](../tests/test_participation.py)

## Genuine source smoke

On 2026-12-11, direct Spot daily acquisitions completed at 12:49:14 UTC for BTC/USDT and 12:49:21 UTC for ETH/USDT. Each had 30/30 eligible closed days. At the December 11 UTC close, the respective total quote turnovers were 1,549,117,347.83313430 and 481,955,964.66485800 USDT. Reported taker-buy quote totals were 715,487,031.16335880 and 235,413,245.51384700 USDT.

BTC recent trade receipt at 12:49:18 UTC contained 100 executions from 12:49:17.546 through 12:49:17.802 UTC, and ETH's receipt at 12:49:24 UTC contained 100 executions from 12:49:12.159 through 12:49:24.540 UTC. Fingerprints start `b34c21280c65fed4` and `e5c7c6d2b8fd982c`. These are bounded samples. The derivatives and institutional probes produced no usable genuine payload. [Coverage](PHASE_05_DATA_COVERAGE.md)

## Engineering and browser verification

The completed local suite passed 269 tests, including all 239 inherited cases. Ruff and formatting checks passed. The locked dependency audit reported no known vulnerabilities. Git diff checks passed.

Chromium at desktop width confirmed the Cloud-denied futures request and explicit liquidation availability limits. The BTC Spot chart displayed 30/30 observations, latest close turnover 1,549,117,348 USDT as rounded in the dashboard, and signed quote taker imbalance −7.63%. The separate desktop recent-trade request returned 90 of 100 executions at or below the 100 USDT threshold in that bounded sample. Chromium at 390 CSS pixels verified the Retail, Institutional and Participation comparison controls and a 358-pixel Spot chart. Earlier CoinLore, Portfolio, Technical Analysis and Investor Psychology workspaces passed smoke checks. Captures are available in the shared Cloud workspace.

The Binance Vision validation examples are attributed research evidence under the dataset terms and [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Raw market payloads are excluded from the repository. Final Windows and Ubuntu checks are recorded on the Phase 05 PR.

## Independent review remediation

On December 11, 2026, Binance Vision Spot daily reads returned 30/30 closed UTC observations for BTC/USDT and ETH/USDT. The receipts were 13:59:47 UTC and 13:59:51 UTC, with SHA-256 `9d08f007fd06dbde01b173e1827bcd89695a71fc22d46a8c4fc52228290e0bed` and `d56c757b46a889eba348b7f8b965d29b9c431eb6a4952f04e3a5fa15a1cb3735`. The common calendar closed November 12 through December 11. The shared pipeline produced +7.78% BTC close return and −64.40% turnover change on December 7, and +0.77% ETH close return and −9.44% turnover change on December 8. The corresponding observed Spot activity hypothesis carried four input revisions each. Latest-close quote taker imbalances were −7.63% and −2.31% respectively. These are currently acquired historical summaries from the approved Spot source.

The six official futures probes and the scoped CFTC probe failed before an upstream response. The integrated derivatives assessment was verified with explicitly deterministic archive-shaped fixtures. It used exact aligned observations and distinct receipt witnesses through common funding, quantity change, premium, turnover and taker conditions. [Remediation traceability](PHASE_05_REMEDIATION.md)

### Browser and engineering verification

Chromium desktop (1440 CSS pixels) verified a genuine BTC/USDT Spot chart, the connected historical price and turnover assessment, recent execution sampling, explicit archive access failure, institutional import controls and the separate synthetic demonstration. At 390 CSS pixels, the retail, institutional and participation views were navigable and the chart fit at 358 CSS pixels. Phase 01 CoinLore response, Phase 02 isolated portfolio ledger and valuation, Phase 03 daily chart coverage and Phase 04 psychology navigation were exercised through the real Streamlit app.

Desktop Phase 04 also read the founder-supplied historical response with its user-attested provenance, 3,232 historical observations and archived value of 5. The local complete suite passed **296 tests**, preserving the 269 reviewed cases and adding 27 targeted regressions. Ruff lint and format checks and the hash-locked dependency audit passed. The audit reported no known vulnerabilities.

## Genuine historical follow-up

Independent Decimal comparisons and production admission were repeated on the six user-attested Binance Vision futures archives, including both assets and both unsorted metrics files. [Genuine archive validation](PHASE_05_GENUINE_VALIDATION.md)
