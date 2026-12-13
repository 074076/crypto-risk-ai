# Phase 11E scoped closure evidence

Reviewed predecessor a718f2626b422f601a44f88634050f7f5236f484. Draft PR #13 remains the Phase 11 review branch. This iteration closes one additional registered gate, the BTC and ETH native daily open-interest change requirement in its authorized historical scope. The fixed population remains 44, with 9 resolved and 35 open. Original vision, licence, index definitions, predictive release and event requirements are preserved. [Unchanged source and phase register](PHASE_11C_BLOCKERS.md)

## Acquired financial observations

The approved Cloud hosts were still api.alternative.me and data.binance.vision under runtime specification 11. A rate-limited, resumable production download added **192 checksum-verified Binance ZIPs** to the 170 previously acquired. The new partitions were 142 positioning days, 48 monthly funding and candle archives, and two daily price-distance archives. The verified metadata ledger now includes 362 Binance archives and one active Alternative.me snapshot. Its SHA-256 is **940f78c7568fe312ac33a8c11f1e7a5bd302404000506b2004c41a29133a0db8**. The per-receipt fingerprints, counts, actual timestamps, source URLs and omissions are in the separate metadata-only ledger. No raw source payloads were committed.

| Source series | Total admitted partition scope | Eligible base records | Missing inside selected partitions |
| --- | --- | ---: | ---: |
| BTC settled funding | January 2023–November 2026 plus four noncontinuous crisis months | 4,656 | 0 |
| ETH settled funding | January 2023–November 2026 | 4,290 | 0 |
| BTC perpetual closes | Same BTC coverage as settled funding | 1,552 | 0 |
| ETH perpetual closes | Same ETH coverage as settled funding | 1,430 | 0 |
| Native positioning | March 5–May 25, 2026, 82 adjacent complete UTC days each for BTC and ETH | 23,616 five-minute epochs each | 0 |
| Published ±1% order-book distance bands | May 23, 2026 for BTC and ETH, 00:02:31 to 23:59:31 UTC | 2,659 paired timestamps each | 0 unpaired within sample |
| Alternative.me | February 1, 2018–December 13, 2026 | 3,234 | 4 dates |

The original sampling limits outside those requested windows still apply. The 2023 monthly acquisition completed its interrupted partitions without changing their original receipts. The daily backfill retains the historical index window and adds bounded recent adjacent dates. Alternative.me refreshed at **17:35:46.041075 UTC on December 13, 2026**, SHA-256 **b5bb8d56fc8cc7d1dbca346047a9cedea800d30d4dbb7f6f4b1f88f25a747f5b**. The retained receipt reader found zero revised observations and kept earlier receipt times and fingerprints for unchanged readings.

The BTC median published bid and ask ±1% notionals were **205,844,569 and 208,441,138 USDT**. ETH's were **88,079,428 and 99,548,712 USDT**. Production required the publisher checksum, matching single bounded ZIP member, valid signed bands including ±0.20%, finite nonnegative amounts and unique timestamp-band identities. It paired the ±1% values at identical observed timestamps. The files lack individually executable quotes, best bid and ask, gap-certified sequences and fiat USD pricing. The assistant displays the diagnostic with its witness while continuing to withhold the original executable-depth input. A candidate liquidation snapshot endpoint returned publisher 404 and no liquidation samples were admitted.

SOL funding and positioning samples and their companion files returned HTTP 200. The positioning CSV explicitly names SOLUSDT. Current and historical instrument metadata could not be verified through the blocked specification hosts. The prior SOL Spot evidence remains separate. SOL derivatives admission requires verified earliest listing, settlement currency, historical funding/contract changes and native OI unit evidence. Neither an archive filename nor the current price/OI ratio establishes a historical contract specification.

## Original ten-index matrix

Results are scoped to the **May 24, 2026 UTC retrospective archive boundary**. The 90-day calibration is an original supported window. The comparison column uses the reviewed predecessor with that same 90-day calibration, where available from the unchanged input coverage, rather than comparing 90 days to the default 180. BTC and ETH each supplied **79 of 90 prior daily native OI changes**, above the original 72-day gate, plus the boundary observation. The longer 180-day OI calibration still falls short. The scores remain absent for ineligible historical publication or recorded cutoffs and are descriptive, not predictions.

| IDX | BTC 90-day original eligible weight, before → after | BTC 90-day Phase 11E result | Outstanding |
| --- | --- | --- | --- |
| 01 Market Risk | 90% → 90% | **25.74** | Historical capitalization concentration |
| 02 Speculative Euphoria | 80% → 100% | **46.86** | All original weighted inputs covered at this anchor |
| 03 Capitulation Pressure | 85% → 85% | **55.21** | Optional verified liquidation executions |
| 04 Retail Attention | 0% → 0% | Unavailable | Representative search/social measures and small-trade history |
| 05 Institutional Flow | 0% → 0% | Unavailable | Actual ETF net flows and beginning AUM, publication-qualified CFTC |
| 06 Leverage Fragility | 50% → 80% | Unavailable | Mandatory executable depth |
| 07 Macroeconomic Risk | 0% → 0% | Unavailable | Original vintages of all four monetary and economic inputs |
| 08 Liquidity Stress | 0% → 0% at BTC scope | Unavailable | Executable spread and depth, separate eligible peg and liquidity coverage |
| 09 Market Breadth | 0% → 0% | Unavailable | Dated listings/delistings, survivorship-qualified universe and sectors |
| 10 Sentiment Divergence | 100% → 100% | **0.89** | BTC-only by method, with no transfer to ETH or SOL |

ETH 90-day Market Risk was **31.98** at 90% weight. ETH Leverage Fragility improved from 50% to 80% and remains withheld on executable depth. ETH euphoria reaches 80% weight but still lacks required BTC-specific sentiment applicability. The standard 180-day BTC results remain Market Risk 20.46, Speculative Euphoria 52.15 at 80%, Capitulation Pressure 51.21 and Sentiment Divergence 6.44. Four indices remain scoreable in the documented BTC retrospective scope. Six complete index gates remain open.

## Storage, assistant and research controls

- Coin Metrics direct snapshots migrate automatically from existing validated caches to a private SQLite asset-and-receipt index. Receipts have immutable keyed versions, matching SHA-256 on read, scoped asset and date queries, transactional insertion and bounded raw storage. Legacy manually admitted collections and the 400,000-observation bound remain. The lazy research view caches at most two individual asset panels. Revoking authorization removes access in the session, and reauthorization requires a new validated admission.
- The equivalent cold-query benchmark returned the same 77 BTC observations from the same 21-source collection. Materializing all legacy archives then querying took **63.64 seconds** and **182.0 MB** peak traced Python allocations. A seven-day indexed query after persistence took **0.42 seconds** and **14.9 MB**. The database was **23.99 MB**. These are one measured cold workload under tracing, including old eager loading and excluding the one-time database population in the new read. Immutable raw CSV exports are still checked and parsed within the addressed asset, rather than maintained as individual materialized SQL rows.
- Alternative.me restart replay verifies each persisted pair and preserves unchanged original receipts. Corrected values take their later receipts and newly acquired dates do not become revisions. Adversarial tests cover unauthorized and reauthorized references, corrupted asset data, prior cutoff views, blanks and deduplication. The active application only accesses historical receipts through an admitted canonical source and session-level grant.
- The assistant recognizes the supported calibration windows in index requests and keeps venue depth measurements separate from executable index eligibility. Authorized retrospective case comparisons use fixed registry windows. In the FTX window, November 2–21, 2022, BTC and ETH USD returned **−20.69% and −27.88%** with drawdowns of **25.96% and 33.55%**. SOL had 0/20 eligible USD reference closes in this particular window. Case-window price movements do not attribute observed causation. Conditional regime cohorts and broader independent incident discovery remain open.
- The private portfolio assistant reuses the existing long-only retrospective solvers for efficient frontier, risk parity, minimum variance and maximum Sharpe only after frozen-valuation consent. A genuine BTC/ETH 90-day example with hypothetical 50/50 weights produced a minimum-variance sleeve of **100% BTC** and an equal-risk sleeve of **57.82% BTC / 42.18% ETH**. These are sample estimates with fixed cash and no transaction costs. Nonconsented replay withheld allocation output.
- The expanded fitting entry point applies publisher permission checks after reconstructing the authoritative panel. The original previously approved price-derived baselines retain their explicit local consent gate. Newly acquired Alternative.me, derivatives, on-chain and other witness families with no explicit training grant stay out of new fitting. Original six horizons remain **1, 3, 7, 14, 30 and 90 days**. Release stays in abstention. No new model was trained on these restricted inputs, and the prior inspected outcomes were not relabeled as holdouts. The optional loopback model still receives only opaque order identifiers, with no source or private portfolio content.

## Minimal network authorization for further validation

The following exact HTTPS GET hosts are the narrow consolidated scope for the next independent measurements, grouped here by purpose. Except for the already authorized Binance Vision archives, observed tests for these destinations failed before a publisher response. Neither availability nor rights have been established. A grant would permit inspection of the named source only.

| Exact host | Publisher evidence to verify |
| --- | --- |
| fapi.binance.com | Official USD-M exchange information, SOL settlement/contract metadata |
| developers.binance.com | Historical instrument announcement references and open-interest field/unit documentation |
| www.philadelphiafed.org | Unauthenticated real-time macro vintages and release-clock conventions |
| www.bls.gov | Original inflation and employment releases |
| www.federalreserve.gov | Original H.4.1 and monetary-policy publications |
| www.cftc.gov | Original historical COT archives, report classifications and calendar |
| data.sec.gov | Official filings metadata and timestamps, with source pacing and permission review |
| www.okx.com | Official history and book/dataset archive discovery |
| datasets.tardis.dev and docs.tardis.dev | Keyless sample verification, retention terms and sample calendar checks |
| api.llama.fi | Canonical protocol and chain TVL coverage, as a separate DeFi measurement |
| wikimedia.org | Clearly separate attention diagnostics and access rights |

The scoped next requests do not require unrestricted internet, authenticated ALFRED or user credentials. Independent exchange derivatives, direct RPC/on-chain data, broader traditional benchmarks and global policy sources remain under their prior access and source-compatibility gates. The reachable SOL spot archive remains separate from a qualified SOL derivatives history.

## Final engineering review and Phase 12 handoff

The 533-test predecessor reproduced and the full local suite passed **539 tests**. Ruff, 142-file formatting, locked dependency audit and Git diff checks passed. An authorization-gated Chromium harness uses the production dashboard and verified provider caches rather than synthesizing engine values. Exact-head hosted and browser results are attached to draft PR #13. Previous workspaces were smoke-tested through the standard app navigation.

The pre-release independent legal/security checklist is publisher-specific acquisition, retention, attribution, derived output, local/export and redistribution review; separate model and commercial rights; read-only source/evidence integrity, versioned dependency invalidation, session consent and revocation tests; safe CSV/ZIP/JSON bounds; Git history and dependency scans that avoid exposing credentials; operator recovery, privacy segregation, event timing and external deployment review. The MIT software licence remains separate from provider permissions.

EVT-01 to EVT-07 retain original acceptance boundaries. Verified historical facts, release-vintage filtering, event corrections/retractions, contextualized market and portfolio measures and source-aware assessments are available under current scoped admission. Further Phase 12 work requires original publisher schedules, consented collectors with gap/sequence recovery, source health and parallel processing limits, conditional controls, delivery/acknowledgement tests and measured post-receipt latency. The original operational thresholds and predictive approval controls remain. [Phase 11D report and provenance](PHASE_11D_REMEDIATION.md) · [Permanent predictive gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md) · [Event requirements](REAL_TIME_EVENT_INTELLIGENCE_REQUIREMENTS.md)
