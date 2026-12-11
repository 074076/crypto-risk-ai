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
