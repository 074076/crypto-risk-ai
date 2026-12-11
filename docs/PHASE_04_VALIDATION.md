# Phase 04 validation

The base is merged main `123c9eae4c5b670287476dd26c86ff5a98e62f8b`. Its tree matches reviewed Phase 03 commit `5ddb70d3fa0e637bce8087e063b07cb8a1b2b465`. The inherited local suite passed all 180 cases before changes. [Phase 03 PR](https://github.com/074076/crypto-risk-ai/pull/4)

## Independent fixture checks

| Check | Expected result verified in regression |
| --- | --- |
| Change from 25 to 40 | +15 index points. A missing comparison day returns unavailable. |
| Official classification | Published Fear stays Fear even with an explicitly mismatched fixture value of 90. Custom cohorts use separate numeric boundaries. |
| Prior-only rank and durations | 40 outranks 35 eligible prior 25 readings. A missing day splits a 35-day run from the next one. |
| USD entry 100 and exact seven-day close 110 | 10% BTC and ETH return. |
| 100, 120, 90, 110 wealth path | 25% maximum drawdown from 120 to 90, including the initial entry. |
| Returns −20%, 0%, +10%, +30% | Mean 5%, median 5%, positive frequency 50%, zero and negative each 25%. |
| Date-only and additional lag | Entry strictly after D+1 00:00 UTC. One additional day delays entry and exit by exactly one day. Actual receipt mode also shifts entry. |
| Missing ETH interior price and 20 forward days | The seven-day paths for both assets are rejected when ETH is missing one interior date. The 30/90/180-day results are right-censored. |
| Duplicate and revised reads | Identical duplicates collapse, conflicting dates are quarantined, a refresh preserves unchanged first receipts, revised values have a new receipt. HTTP 429 enforces shared cooldown and a stale warning. |
| Overlap and deterministic uncertainty | Fixture Extreme Fear seven-day BTC cohort gives 78 eligible outcomes and 12 disjoint windows. Shared endpoints are valid. The seeded illustrative interval is approximately −4.32% to +5.02%. The same fixture at 30 days fails the nonoverlap floor. |
| Temporal and provider boundaries | Test a changed sentiment revision against an otherwise stable prefix, mismatched USDT references, unsupported direct constructs, mixed FOMO proxy and unclassified stage. |

[Test cases](../tests/test_behaviour.py) · [Runbook](PHASE_04_RUNBOOK.md)

## Observed application and browser validation

On December 11, 2026 Chromium loaded the Streamlit Investor Psychology workspace with 365 observed eligible daily CoinLore reference marks per asset. Both Alternative.me domains were denied at the Cloud proxy. The application reported `network_denied_or_unavailable` and withheld matched observed outputs. No genuine latest index value, classification, missing-date count or alternative provider SLA was inferred. [Coverage](PHASE_04_DATA_COVERAGE.md)

Chromium at 1440px showed both the observed provider gate and the separate synthetic cohort view. The latter rendered the index chart, inference button, return and drawdown distributions, source labels, evidence and comparison panels. At 390px the sentiment chart was 358 CSS pixels wide and the evidence selector was reachable after sidebar collapse. The same desktop session reopened the Portfolio workspace and verified a genuine 365/365 Phase 03 daily chart. The screenshots are available in the shared Cloud workspace, with observed availability and educational fixtures separately titled.

## Engineering run

The December 11, 2026 local run on Linux Python 3.12.14 passed 206 tests, including all 180 inherited cases and 26 Phase 04 cases. Ruff lint and Ruff format checks passed. The locked dependency audit found no known vulnerabilities. The product vision and dependency files match the approved predecessor. The PR checks provide Windows and Ubuntu runner evidence for the submitted revision.

## Independent review remediation

The reviewed revision `a777a53551f1a3d3f7fe07c1eccefd903bae40e6` passed 206 tests in the local baseline. The remediated revision passed 239 tests on Linux, retaining all 206 existing cases. Ruff and format checks passed. The hash-locked dependency audit reported no known vulnerabilities. Git diff checks passed and the product vision and dependency files remain unchanged. The final commit's Windows and Ubuntu status is recorded in PR #5. [Remediation and regression traceability](PHASE_04_REMEDIATION.md)

Chromium verified the observed provider gate, 365 eligible BTC and 365 ETH CoinLore USD daily references, and the separately labeled official-response import controls. At 390 CSS pixels, the fixture chart measured 358 pixels and the cycle evidence expander exposed all 12 hypotheses. The seven-day Extreme Fear fixture reproduced 78 complete and 12 disjoint outcomes and the experimental block-two interval of −4.32% to +5.02%. The eligible-observed contract fixture suppresses resampling for this same regime pattern because it has fewer than ten disjoint episodes. Earlier portfolio and technical workspaces remained available in the browser. No real import or live Alternative.me response was available for a genuine sentiment study.

The screenshots in the Cloud shared workspace show the observed provider gate and the educational fixture as separate sessions. [Data evidence](PHASE_04_DATA_COVERAGE.md)

## Founder-supplied historical archive

Independent PDF extractors reproduced the same API payload. The application imported 3,232 eligible observations, with four historic calendar gaps and no duplicates, conflicting dates or out-of-range readings. The retrospective validation used 365 exact shared USD closes and examined all 208 combinations across the two assets, 13 cohorts, four horizons and two publication lags. Exact entries, complete paths, count reconciliation, Decimal return and drawdown calculations, episode floors and disabled recorded-acquisition mode were verified. The updated local suite passed all 239 tests, with Ruff and formatting checks. [Genuine results and provenance](PHASE_04_GENUINE_VALIDATION.md)

Chromium verified the genuine upload, provenance acknowledgement, archived score of 5 (Extreme Fear), adjacent attribution and price alignment on desktop and at 390 CSS pixels. The chart measured 358 CSS pixels on mobile. The desktop test requested the BTC seven-day Extreme Fear experiment and switched to ETH at 180 days to verify uncertainty suppression at two disjoint windows. The mobile test opened the cohort view after uploading the same reconstruction. The cold-cache test exercised the paced CoinLore retry. Screenshots reside in the shared Cloud workspace.
