# Phase 09 final remediation and cumulative audit

Draft [PR #11](https://github.com/074076/crypto-risk-ai/pull/11) continues reviewed commit `26e4180ef1059619f38b54b395a16deba872c960` on approved Phase 08 base `85f6cac9cf07b533b830d492381b38a4aef77162`. The reviewed baseline passed all 425 tests. The original product vision, dependency lock and permanent BTC/ETH/SOL predictive-validation gate are unchanged. Independent acceptance remains open.

## Findings, corrections and independent checks

| Finding | Corrected behavior and check | Remaining scope |
| --- | --- | --- |
| Macro and derivatives adapters contributed only the latest calculated observation, and the liquidity adapter scaled an already billion-denominated value a second time. | Reconstruct exact monthly inflation/unemployment, weekly liquidity, daily yield and venue settlement-window features from selected Phase 07/05 witnesses. Missing period pairs are omitted. A documented liquidity fixture now yields +25 and +10 USD billion. Derivative funding requires a complete nonoverlapping set of eligible settlements ending at the same UTC boundary. | Current official historical sources do not cover every index and instrument. |
| Lower-frequency calibration relied primarily on a fixed count. | `indices-v2` uses frequency-aware expected counts, one observation per distinct period, original sample minima, empirical midranks and flagged constant or zero-MAD history. A 730-day weekly window expects 104 observations. Twelve weekly observations fail. The 10/20/30/40/50 fixture at 40 remains 70. | Weekday counts proxy business-day calendars where official exchange or release holidays are not admitted. Unscheduled disclosures cannot use an inferred schedule. |
| Index scope and weight-only alternatives could obscure missing sources. | IDX-01 labels a price-only result as an asset price-risk subscore. Sensitivity compares alternate calibrated windows, robust/percentile methods, component removal, equal component weights and equal family weights. Each candidate rechecks the original-weight floor and core groups. BTC and ETH measurements are unchanged at the requested archive boundary. | The signed optional positive carry component retains its established formula. Negative-basis dislocation is separate evidence, pending a reviewed bidirectional methodology. |
| Partial agreement, constant distributions and analogue uncertainty needed clearer disclosure. | `regimes-v2` preserves the twelve formulas and labels partial matches separately. A directional transition requires one fully supported directional label on each side of a comparison. Constant calibrated distributions cannot support percentile regime predicates. Analogue selection retains both sides' exact feature and calibration witnesses, separately from subsequent outcome revisions. | Small retrospective outcome sets establish no calibrated probabilities, causality or predictive lift. |
| Current archive identity could be read as historical listing or stablecoin market-wide scope. | First reference close, exchange listing, optional first trading, existence basis and primary exposure roles remain separate. Tests preserve correction reversal, future listings, failed and renamed instruments and duplicate exposure rejection. | Six named reference instruments. The USDT and USDC observations cover Ethereum contracts only. SOL capitalization lacks compatible supply at the evaluation close. |
| Natural-language percentage shocks were always interpreted as losses. | Require consistent signed or directional asset-specific changes and reject duplicate directions, conflicts, absent positions and incomplete multi-asset requests. Route all eligible scenarios through Phase 08 stress. Tests prove both directions, mixed directions, unavailable valuations and malformed requests. | The preview does not infer trade size, provide liquidation levels or execute orders. |
| Investment replies and follow-ups lacked evidence and context. | Retrieve archived regimes, supporting and contradictory observations, scoped indices, selected analogue outcomes, freshness and available witness links. The context accepts a separately stated horizon, risk tolerance and USD capital. The original asset and boundary carry through a follow-up. Unknown indices and unspecific market declines ask for clarification. | Free-text route coverage is bounded. Predictive advice abstains. |
| Prior chatbot answers could be silently recalculated under new settings or private consent. | Freeze answer content, boundary, original source signature and per-turn consent on submission. A change in source scope or revisions withholds the affected turn until the user submits a new question. A private answer also needs the same frozen valuation and active consent. A chat widget submission event is separate from settings rerenders. | Session-local history only. No external AI or portfolio transfers. |
| Snapshot metadata did not always describe the effective replay cutoff. | Record explicit requested and effective cutoffs, instrument and dated universe identity, methodology versions, permissions, current and calibration witnesses and the missingness mask. Authenticate by full reconstruction. Regression rejects forged cutoffs and altered evidence. | Predictive eligibility remains disabled. |
| Founder-approved event intelligence needed additive traceability. | EVT-01 through EVT-07 specify event acquisition, anomalies, historical labels, predictive gates, evidence, alerts and latency. The Phase 10–12 design preserves original requirements and explicitly stages functionality. | Phase 09 does not deploy collection, forecasting or monitoring. [Requirements](REAL_TIME_EVENT_INTELLIGENCE_REQUIREMENTS.md) · [Architecture](REAL_TIME_EVENT_INTELLIGENCE_ARCHITECTURE.md) |

## Verified genuine results

Six Coin Metrics archive files were reacquired through the existing permissioned service on December 12, 2026 UTC. Their verified fingerprints match the [prior receipts](PHASE_09_VALIDATION.md#genuine-coverage-and-independent-calculations) and the known source archive baselines. The founder-attested sentiment import retained 3,232 observations and four missing days with SHA-256 `284355b7ee98db510930e6e73a9f1a64347c780b021a005b4b687cfbc09d4e2c`. Official derivative ZIPs were re-imported with matching checksums and the actual receipt. Neither the names nor the provenance of earlier outputs were silently replaced.

| Result at the 2026-05-24 UTC archive close | Reproduced value |
| --- | ---: |
| Covered capitalization, 5 of 6 pairs | USD 1,946,537,820,749.77 |
| BTC share | 78.855652% |
| ETH share | 13.232877% |
| HHI / effective names | 0.642550916 / 1.556297 |
| Breadth | 4 advancing, 2 declining, 0 unchanged |
| BTC price-risk, 90 daily calibration observations per component | 20.763889 points at 80% eligible weight |
| ETH price-risk, 90 daily calibration observations per component | 25.000000 points at 80% eligible weight |
| BTC sentiment divergence, 90 days | +0.888889 signed / 0.888889 magnitude |
| BTC and ETH regimes | Low-volatility compression both. ETH bearish contraction supported. BTC directional rules partly matched. |
| SOL | Seven eligible closes. Regime, calibrated index and predictive input coverage withheld. |

Independent raw-file arithmetic reconciled capitalization, ranks, drawdown, downside and risk weighting. BTC's 90-day volatility, drawdown and downside percentiles were 3.333333, 39.444444 and 18.888889. ETH's were 3.333333, 61.111111 and 3.333333. The BTC return percentile of 28.888889 minus the published-scale sentiment value of 28 gave the signed gap. The qualified perturbation ranges remain 19.249249–22.177177 for BTC and 22.072072–27.519380 for ETH. Equal-component weights on IDX-01 produce only 60% weight under the admitted price-only sample and are withheld. Removing a mandatory price component also withholds the variant. The 90-day robust variant was 32.844277 BTC and 32.228367 ETH. The 180-day percentile variant was 16.423611 BTC and 16.666667 ETH. Equal-family weights admitted one of three families by weight and withheld both asset scores.

Across the last 365 days before the May close, the re-imported official macro sources provided **10** CPI acceleration, **10** unemployment change, **52** exact weekly liquidity change and **250** real-yield features. Latest eligible changes were +0.493288 CPI percentage points, 0.0 unemployment percentage points, −10.566 USD billion on the weekly liquidity proxy, and 2.16% for the real yield level. Coverage varies by series. The CPI and unemployment samples fall below the twelve distinct-period minimum. These historical files also lack verified old release clocks. The genuine November BTC and ETH funding files each yielded 29 complete UTC funding windows. They fall outside the May reference-price window, and even their own month alone is too short for the funding calibration minimum. Do not merge the USD reference and the USDT venue instrument into one price series. The downloaded futures candle archives supplied 30 historical taker-side imbalance observations per asset for November. No eligible synchronized historical premium or daily open-interest pair was available. These latter exclusions are data and matching limits.

The BTC 14-day analogue results remained +11.504%, +2.699%, −0.658%, +7.113% and −22.446%, from July 2, June 16, August 7 and September 22, 2025 and January 25, 2026 respectively, ordered by distance. Among 351 eligible candidate paths, selected count was five, mean −0.3576%, median +2.6993%, sample standard deviation 13.1706%, minimum −22.4463%, maximum +11.5042%, and positive frequency 3/5. Two selected outcomes were below zero. The chronological 26-episode unconditional mean was −1.0394%, and the 21-episode momentum-sign matched mean was −0.7089%. These selected outcomes are descriptive and the benchmark selection rules use nonoverlap. The case identity is the exact asset, start/exit and recorded feature and outcome revisions.

## Assistant validation

The genuine archive demonstration exercised 18 prompts. These included market conditions, named risk and divergence indices, covered capitalization, BTC/ETH returns, Terra and 2008, SOL outlook abstention, BTC entry research, a follow-up with three years and moderate risk and USD 500, institutional ownership abstention, unknown index, broad decline clarification, and explicit scenario interpretation. The investment route disclosed that the May data were archived and cited exact historical evidence. Index explanations reported the actual 180-day chat calibration window.

Phase 08 stress was independently checked on a labeled hypothetical USD 100,000 valuation containing USD 40,000 BTC, USD 30,000 ETH and USD 30,000 cash.

| Scenario | Ending valuation | Net NAV change |
| --- | ---: | ---: |
| BTC falls 30% | USD 88,000 | −USD 12,000 |
| BTC rises 30% | USD 112,000 | +USD 12,000 |
| BTC falls 20%, ETH falls 40% | USD 80,000 | −USD 20,000 |
| BTC rises 10%, ETH falls 15% | USD 99,500 | −USD 500 |

Without authorized portfolio access, the prior question stayed unavailable after the toggle was enabled. An explicitly authorized repeat could use the frozen valuation. Revoking access withheld its result. A fresh session and reset had no prior answer state.

## Cumulative boundaries and verification

- Phase 00–01 architecture, original vision, scoped genuine CoinLore, current versus retrospective disclosure, and free-only source requirements remain intact.
- Phase 02–04 portfolio reconciliation and private freeze, deterministic indicators and sentiment permissions continue through their original engines.
- Phase 05–07 contract identity, settlement quantities, funding convention, stablecoin scope, blockchain withdrawals and macro vintages remain governed by original admission. The Phase 09 liquidity scaling issue was in its adapter. It did not change Phase 07 units.
- Phase 08 keeps original crisis witnesses, stress math and provenance. Scenario direction was corrected in the new assistant route.
- Phase 09 retains all ten indices and twelve regime rules with explicit unavailability. Signal custody, chatbot session isolation, source scope, amendment history and no automated trading remain cumulative requirements.
- The final full local suite passed **443 tests**, with Ruff, formatting, Git diff checks and a locked dependency audit reporting no known vulnerabilities. Every hosted job is linked from [PR #11 checks](https://github.com/074076/crypto-risk-ai/pull/11/checks). Genuine providers and browser checks run separately from deterministic ordinary CI. No raw restricted data enter the repository.
- The event research probes reached the Kraken public specification and Coin Metrics publisher repository. The Federal Reserve, EDGAR, ECB, CFTC, GDELT, USGS, GDACS, status, BBC and social candidate probes stopped at Cloud CONNECT 403. These were proxy-layer failures without upstream confirmation. No new acquisition rights or working feed were inferred. [Unified founder-assisted source checklist](PHASE_09_RUNBOOK.md#prioritized-founder-assisted-source-checklist)
