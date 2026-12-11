# Phase 06 independent review remediation

This work continues draft PR #7 from reviewed revision `52aca90349192b544a927719ffda428984287147`. It preserves the approved Phase 00–05 implementations, six existing licensed archives, product vision and dependency lock. Zero mandatory subscription cost is unchanged. Final acceptance remains an independent review decision.

## Findings, corrections and proof

| Review finding | Correction | Regression and observed proof |
| --- | --- | --- |
| Full exports retained obsolete cells | An expected full-export replacement quarantines a previous value when the source leaves a blank, removes a row or column, or truncates the tail. The earlier snapshot remains available to earlier cutoffs. A declared partial update leaves unaddressed cells alone. An explicit blank in a partial update is ambiguous. An explicit withdrawal requires the latest admitted prior witness and a newer same-scope receipt. The CSV source has no verified withdrawal marker. | Official-shaped tests show the original quantity at its prior cutoff, quarantine at the new receipt, and fresh admission on reappearance. A separate withdrawal fixture verifies removal from only the newer view and rejects a stale withdrawal witness. |
| Duplicate handling lost A→B→A or hid a conflict | Same-time statements are compared together before coalescing. A return to a former value after a change gets a new receipt and revision. Consecutive unchanged observations keep their first admitted information clock. | The five-receipt sequence A→A→B→A→A produces three distinct revision identities. Same-time conflicts fail even when one receipt repeats the previous value. |
| No dated unconditional benchmark or complete reconciliation | The benchmark includes all feature-eligible dates before signal filtering. Both arms calculate entry from identical information-boundary rules and require the same complete dated price path. Candidate counts, missing-window counts, threshold rejections and path exclusions reconcile. Nonoverlap counts use chronological entry order. | Independent Fraction arithmetic reproduces both arms and their difference on synthetic and genuine BTC paths. Regressions cover missing features, nonqualifying dates, right censoring, missing entry and incomplete paths. |
| Study accepted caller-supplied activity features without sufficient validation | The study reconstructs the canonical rule, metric, exact 14-day window, value, availability and revision identity from admitted rows. Direct observed event lists require independent source observations. Recorded feature mode uses the observation boundary as the eligibility cutoff. | Tampered value, rule, window, missing witness, method, receipt and revision cases fail. The recorded-mode test shows that later-acquired archive data cannot form a historical feature. |
| Chart compacted sparse history and freshness used unrelated metrics | The UTC end control determines the exact calendar span. The chart provides a null for every missing day and disables connecting across missing values. Coverage uses the full span. Last measured day and freshness are computed per metric. | Genuine BTC desktop plot verified 89/90 transactions through May 24, with a trailing null and a May 23 last measurement. Selecting May 23 gave 90/90. SOL showed 0/90 transaction observations independently of 7/90 price observations. The narrow viewport chart fit at 358 CSS pixels. |
| Earlier context could consult a broader price series | CoinLore context validates the existing USD reference identity and permission, rebuilds eligibility from receipts at the cutoff, then runs Phase 03 RSI on the eligible contiguous prefix ending at the requested anchor. | Tests reject a wrong instrument identity and a later revision at an earlier cutoff. The 365-day eligibility standard still applies. The genuine dashboard displayed CoinLore RSI after comparison. |
| Preserve reorganization, attribution, financial arithmetic and scope safeguards | Existing chain-parent, reorganization, historical label and verified bridge rules are unchanged. Benchmark arithmetic uses 64-digit Decimal precision. Resource bounds include snapshots, rows, withdrawals and blanks. Both rows and quarantine metadata require current authorization. | Tests verify reorganization removes obsolete transactions from derived activity, exclude labels acquired after an event and reject unverified bridge balances. A desktop toggle-off/on emptied the collection. A separate session began empty. |

## Genuine revalidation

The production client re-fetched all six files on 2026-12-11 UTC. Fingerprints were unchanged from the pinned original validation. An independent CSV parse checked value identity, including the two newly admitted BTC metrics. [Pinned data and original fingerprints](PHASE_06_VALIDATION.md#direct-source-evidence)

| Scope | Actual receipt UTC | Revalidated coverage |
| --- | --- | --- |
| BTC | 17:31:31.963950 | 6,350 network days, 6,344 hash-rate days and 5,789 MVRV days. |
| ETH | 17:31:34.004541 | 3,951 network days. |
| SOL | 17:31:35.810402 | Seven USD reference days and zero network observations. |
| Ethereum USDT | 17:31:38.032625 | 3,099 contract supply days. |
| Ethereum USDC | 17:31:40.169417 | 2,851 contract supply days. |
| Ethereum DAI | 17:31:42.247980 | 2,379 eligible contract supply days. |

The 2026-05-23 BTC hash-rate estimate is 1,113.686990 EH/s after exact normalization from TH/s. The provider-reported BTC MVRV is 1.414564660605659749. Official sources verify the definitions and units. The existing Community archive licence governs these data. Official documentation also defines the separate realized-cap and difficulty series. None is present in the verified BTC CSV. [Hash rate](https://github.com/coinmetrics/product-docs/blob/master/docs/network-data/network-data-overview/mining/hash-rate.md) · [Difficulty](https://github.com/coinmetrics/product-docs/blob/master/docs/network-data/network-data-overview/mining/difficulty.md) · [MVRV](https://github.com/coinmetrics/docs-website/blob/master/asset-metrics/market/capmvrvcur.md) · [Realized capitalization](https://github.com/coinmetrics/docs-website/blob/master/asset-metrics/market/caprealusd.md)

| BTC seven-day retrospective study | May 11 UTC anchor | May 24 UTC anchor |
| --- | ---: | ---: |
| Candidate dates / missing feature windows / nonqualifying dates | 365 / 0 / 285 | 365 / 0 / 285 |
| Qualifying dates / complete paths / nonoverlap | 80 / 80 / 21 | 80 / 79 / 20 |
| Benchmark dates / complete paths / nonoverlap | 365 / 365 / 53 | 365 / 357 / 51 |
| Cohort / benchmark censored | 0 / 0 | 1 / 8 |
| Cohort / benchmark mean | −0.382209% / −0.386994% | −0.520340% / −0.508003% |
| Cohort minus benchmark | +0.004785 percentage points | −0.012337 percentage points |

There were zero missing-entry, incompatible or incomplete paths in these two genuine windows. Synthetic regressions exercise those exclusions. The overlap between cohort and benchmark and the overlapping return paths prevent independent-sample inference.

## Remaining source gates and exact handoff

The SOL archive has market references only. The official DefiLlama OpenAPI verifies no-key chain TVL and stablecoin endpoints. Its documentation leaves data-use and redistribution permissions unverified, and the previous Cloud denials remain the runtime evidence for those hosts. Coin Metrics' broader USDT and USDC CSVs contain current-supply figures, but their historical component membership and bridge treatment are unverified. Those figures remain outside economic aggregation. [Official DefiLlama OpenAPI](https://github.com/DefiLlama/api-docs/blob/main/defillama-openapi-free.json) · [Official Coin Metrics supply method](https://github.com/coinmetrics/product-docs/blob/master/docs/network-data/network-data-overview/supply/current-supply.md) · [Exact remaining source URLs and filenames](PHASE_06_RUNBOOK.md#remaining-founder-assisted-inputs)

## Engineering verification

Local pytest passed 358 tests, including the 338 reviewed tests and 20 new regressions. Ruff lint and formatting, Git whitespace checks and the hash-locked dependency vulnerability audit passed. The audit reported no known vulnerabilities. Desktop and 390px Chromium checks exercised genuine archives, the chart boundary, BTC mining and holder panels, the cohort benchmark and authorization isolation. The normal suite remains independent of live networking. The final matrix is linked from the existing draft PR.
