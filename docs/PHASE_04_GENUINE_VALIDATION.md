# Phase 04 genuine sentiment validation

## Provenance and import

The founder supplied an eight-page Safari PDF of the official Alternative.me response. The attachment contained the response PDF rather than a separate JSON file. Poppler `pdftotext -layout` and PyMuPDF independently extracted and parsed the same JSON object. The Poppler output included 253 standalone Safari colon separators, which were removed before parsing. Reconstruction preserved all rows and source fields. No missing observations were filled.

| Check | Result |
| --- | --- |
| PDF SHA-256 | `d628ee0ad83d90b2aeba6324a136eb3febde31c02bb7d19625f32f24bfe711aa` |
| Reconstructed JSON SHA-256 | `284355b7ee98db510930e6e73a9f1a64347c780b021a005b4b687cfbc09d4e2c` |
| Eligible dates | 3,232 of 3,236 from 2018-02-01 through 2026-12-11 UTC, or 99.88% |
| Missing dates | 2018-04-14, 2018-04-15, 2018-04-16 and 2024-10-26 |
| Duplicates, conflicting dates, out-of-range readings | 0, 0, 0 |
| Final archived reading | 5, Extreme Fear, dated 2026-12-11 UTC |
| Local research receipt | 2026-12-11 08:58:43 UTC |

The existing validator assigned `imported` provenance and cleared the provider countdown. The application disabled recorded-acquisition mode, and an independent call through the research contract rejected it. The index is attributed to Alternative.me in the application. The local receipt describes validation of the reconstruction supplied by the founder. Automatic sentiment connectivity and historical point-in-time availability remain unverified. The PDF and response rows are excluded from version control. [Official API](https://alternative.me/crypto/fear-and-greed-index/#api)

## Market alignment and safeguards

CoinLore returned 365 eligible closed aggregate USD daily marks per asset, with no gaps or quarantined marks. Both assets had the same UTC close window from 2025-12-12 through 2026-12-11. The December 11 research receipts were 08:58:44 UTC for BTC and 08:58:49 UTC for ETH. Upstream payload SHA-256 values were `fd37787487b7cb3e07f31f8aad580d7869f908a7b602b579e2fe40c264d2758f` and `8b40a94b8ea2189d602fbd2b3bf1e0bed0b2393a994de8c24a5e257f89321213` respectively.

The validation exercised all 208 asset, cohort, horizon and lag combinations. For every released outcome it independently verified chronological disjoint selection, the exact retrospective entry and horizon, complete daily paths for both assets, return and drawdown using Decimal closes, and feature receipt bounds where applicable. All delivered counts reconciled against candidates, out-of-window records, unavailable features and other cohorts. All candidate counts reconciled against completed outcomes and exclusions. The date-only rule uses the first UTC close strictly after the assumed end of the observation day and any later logical feature confirmation. The extra one-day lag was rerun separately. The four sentiment gaps predate the price window. [Methodology](PHASE_04_METHODOLOGY.md)

## C4 coverage by cohort and horizon

The table uses **complete / disjoint / disjoint episode windows**, with no extra publication lag. The counts agree across the two assets in this run, including the separately evaluated divergence cohorts. Candidate counts are listed separately. Within the declared entry grid, every candidate exclusion was right-censoring, so candidate minus complete gives that exclusion count. Bold marks a combination eligible for experimental resampling. A value of 30 or more complete outcomes supports a descriptive summary.

| Cohort | Candidates | 7 days | 30 days | 90 days | 180 days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Extreme Fear | 184 | **177 / 31 / 11** | 157 / 8 / 6 | 156 / 3 / 3 | 121 / 2 / 1 |
| Fear | 97 | **97 / 21 / 17** | 94 / 8 / 8 | 85 / 3 / 3 | 52 / 1 / 1 |
| Neutral | 23 | 23 / 8 / 7 | 23 / 4 / 4 | 11 / 2 / 2 | 11 / 1 / 1 |
| Greed | 60 | 60 / 10 / 4 | 60 / 4 / 3 | 23 / 2 / 2 | 1 / 1 / 1 |
| Extreme Greed | 1 | 1 / 1 / 1 | 1 / 1 / 1 | 0 / 0 / 0 | 0 / 0 / 0 |
| Custom 0–20 | 133 | 126 / 22 / 7 | 106 / 6 / 5 | 106 / 3 / 3 | 90 / 1 / 1 |
| Entry into an extreme | 20 | 20 / 12 / 12 | 19 / 7 / 7 | 17 / 3 / 3 | 10 / 1 / 1 |
| Exit from an extreme | 20 | 20 / 13 / 13 | 20 / 9 / 9 | 18 / 3 / 3 | 10 / 1 / 1 |
| Fifth consecutive extreme day | 6 | 6 / 6 / 6 | 5 / 4 / 4 | 5 / 2 / 2 | 5 / 1 / 1 |
| Increase of at least 15 points | 5 | 5 / 5 / 5 | 5 / 4 / 4 | 3 / 2 / 2 | 2 / 1 / 1 |
| Decrease of at least 15 points | 4 | 4 / 4 / 4 | 4 / 2 / 2 | 0 / 0 / 0 | 0 / 0 / 0 |
| Confirmed divergence | 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Capitulation proxy | 5 | 3 / 2 / 2 | 3 / 2 / 2 | 3 / 2 / 2 | 3 / 1 / 1 |

The 30-event descriptive gate passed for 28 of 104 asset-cohort-horizon combinations. Of these, four seven-day combinations passed both the disjoint-window and episode floors for experimental intervals. Seven-day Greed and Custom 0–20 reached the disjoint outcome floor, with fewer than ten disjoint episodes. No 30-, 90- or 180-day combination reached ten disjoint outcomes. Full C4 acceptance and formal benchmark-relative inference remain unavailable.

## Eligible descriptive results

Percent values are based on complete daily paths and rounded to two decimals. The baseline uses all comparable eligible entry dates for the same horizon. Both returns and drawdowns are descriptive historical results.

| Asset | Horizon | Cohort | Complete | Mean return | Median return | Positive | Worst drawdown | Baseline mean |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BTC | 7 | Extreme Fear | 177 | -1.39% | -0.37% | 46.89% | 28.32% | -1.02% |
| BTC | 7 | Fear | 97 | -0.66% | -0.69% | 42.27% | 25.61% | -1.02% |
| BTC | 7 | Greed | 60 | -0.01% | -0.53% | 41.67% | 7.44% | -1.02% |
| BTC | 7 | Custom 0–20 | 126 | -1.08% | -0.44% | 46.03% | 28.32% | -1.02% |
| BTC | 30 | Extreme Fear | 157 | 1.69% | 2.40% | 68.79% | 42.90% | -2.53% |
| BTC | 30 | Fear | 94 | -4.63% | -3.40% | 39.36% | 43.82% | -2.53% |
| BTC | 30 | Greed | 60 | -3.04% | -2.77% | 48.33% | 34.07% | -2.53% |
| BTC | 30 | Custom 0–20 | 106 | 4.07% | 3.93% | 74.53% | 29.65% | -2.53% |
| BTC | 90 | Extreme Fear | 156 | 4.81% | 4.96% | 51.92% | 35.05% | -1.00% |
| BTC | 90 | Fear | 85 | -1.66% | -10.48% | 42.35% | 35.05% | -1.00% |
| BTC | 90 | Custom 0–20 | 106 | 5.69% | 6.27% | 52.83% | 35.05% | -1.00% |
| BTC | 180 | Extreme Fear | 121 | -3.30% | -3.95% | 47.11% | 50.34% | -6.81% |
| BTC | 180 | Fear | 52 | -13.06% | -15.76% | 26.92% | 39.56% | -6.81% |
| BTC | 180 | Custom 0–20 | 90 | 1.70% | 7.55% | 55.56% | 50.34% | -6.81% |
| ETH | 7 | Extreme Fear | 177 | -0.79% | -0.46% | 48.59% | 26.11% | -1.11% |
| ETH | 7 | Fear | 97 | -1.16% | -0.95% | 37.11% | 35.35% | -1.11% |
| ETH | 7 | Greed | 60 | -0.97% | -1.37% | 40.00% | 11.17% | -1.11% |
| ETH | 7 | Custom 0–20 | 126 | 0.03% | -0.09% | 50.00% | 26.11% | -1.11% |
| ETH | 30 | Extreme Fear | 157 | 3.01% | 6.25% | 71.34% | 45.63% | -3.24% |
| ETH | 30 | Fear | 94 | -5.33% | -11.45% | 37.23% | 45.63% | -3.24% |
| ETH | 30 | Greed | 60 | -7.09% | -10.01% | 40.00% | 44.85% | -3.24% |
| ETH | 30 | Custom 0–20 | 106 | 6.20% | 7.42% | 80.19% | 39.51% | -3.24% |
| ETH | 90 | Extreme Fear | 156 | 5.98% | 1.06% | 50.64% | 45.63% | -1.22% |
| ETH | 90 | Fear | 85 | -2.62% | -13.70% | 42.35% | 45.63% | -1.22% |
| ETH | 90 | Custom 0–20 | 106 | 6.17% | 1.06% | 50.94% | 45.63% | -1.22% |
| ETH | 180 | Extreme Fear | 121 | -2.97% | -2.17% | 47.93% | 53.34% | -8.06% |
| ETH | 180 | Fear | 52 | -17.31% | -13.59% | 26.92% | 53.34% | -8.06% |
| ETH | 180 | Custom 0–20 | 90 | 4.63% | 11.40% | 57.78% | 53.34% | -8.06% |

## Seven-day uncertainty and lag sensitivity

Intervals are seeded experimental resampling ranges for one cohort mean. They do not establish formal significance or comparison with the baseline. All four displayed ranges include zero. The extra day preserved descriptive and experimental eligibility counts across horizons.

| Asset | Cohort | Base mean | Base experimental interval | Mean with one extra day | Experimental interval with one extra day |
| --- | --- | ---: | --- | ---: | --- |
| BTC | Extreme Fear | -1.39% | -3.68% to 0.49% | -1.32% | -3.84% to 0.49% |
| BTC | Fear | -0.66% | -3.83% to 2.61% | -0.82% | -5.16% to 2.01% |
| ETH | Extreme Fear | -0.79% | -3.70% to 1.04% | -0.79% | -3.64% to 1.15% |
| ETH | Fear | -1.16% | -5.77% to 3.54% | -1.27% | -6.93% to 2.92% |

## Validation status

The full local regression suite passed all 239 tests. Browser checks and the submitted revision's engineering checks are recorded in the validation record and PR. [Validation record](PHASE_04_VALIDATION.md) · [Existing PR](https://github.com/074076/crypto-risk-ai/pull/5)
