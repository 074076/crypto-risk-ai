# Phase 11B provider and financial reasoning remediation

This iteration continues draft PR #13 from reviewed head `af1c0e268d263eabcfd9df6ac3f8b1f2ff295179`. The inherited 503-test suite was reproduced. Automatic acquisition remains free, keyless and source-consented. Registered financial measurements expose the native instrument, quote, observation clock and approved routes. Only equivalent routes may satisfy an acquisition request. Technical reachability, rights and eligibility remain distinct.

## Newly operational data workflows

### Native USD reference and chain observations

The approved Coin Metrics Community publisher archive returned genuine CSVs for nine additional chains on December 13, 2026. The production workflow discovered, downloaded, SHA-256-manifested, parsed and admitted these files under the existing CC BY-NC 4.0 attributed local research scope. Each dataset retains native chain identity, measurement and receipt clocks, and currency. Direct block finality and precise historical publication time remain unverified. Eligibility uses the original parser with bounded schema, UTC date, duplicate and observation rules. Restricted raw files remain outside Git. [Publisher archive and terms](https://github.com/coinmetrics/data)

| Asset | First delivered day | Last delivered day | Days with eligible data | Days without eligible data | Eligible USD closes |
| --- | --- | --- | ---: | ---: | ---: |
| LTC | 2011-10-07 | 2026-05-24 | 5,343 | 1 | 4,801 |
| DOGE | 2013-12-08 | 2026-05-24 | 4,550 | 1 | 4,504 |
| BCH | 2017-07-28 | 2026-05-24 | 3,218 | 5 | 3,218 |
| XRP | 2013-01-01 | 2026-05-24 | 4,891 | 1 | 4,300 |
| ADA | 2017-09-23 | 2026-05-24 | 3,165 | 1 | 3,096 |
| DASH | 2014-01-19 | 2026-05-24 | 4,508 | 1 | 4,488 |
| ETC | 2016-07-20 | 2026-05-24 | 3,595 | 1 | 3,590 |
| ZEC | 2016-10-28 | 2026-05-24 | 3,495 | 1 | 3,494 |
| XLM | 2014-08-12 | 2026-05-24 | 3,889 | 415 | 3,889 |

The DASH publisher file contained 491 negative `FeeTotNtv` observations. The DASH contract excludes the entire fee field pending a verified convention. It still admits clean transaction, address, supply and USD price observations. Receipt manifests preserve the original publisher content and coverage. The research cohort at the shared May 24 UTC measurement boundary expanded to 15 reference instruments, 14 with eligible capitalization proxies. Added histories support descriptive network analysis, price-based diagnostics and risk comparison. They do not establish listing/delisting, historical market eligibility or dated sector membership, and are excluded from original cross-sectional index gates.

At that archived boundary the assistant reported LTC's 177,991 transactions, 269,476 active addresses and 77,202,053.81109733 LTC supply. These are publisher network aggregates and do not identify beneficial owners. SOL still has seven eligible USD reference rows from this publisher and no usable transaction or active-address columns in the Community file. The SOL/USDT exchange archive remains separately identified.

### Original Terra Classic interventions

Two previously vetted emergency intervention milestones now flow through an automatic official publisher adapter. GitHub returned both original records and the production parser checked the exact repository, tag, canonical release URL, draft status and predeclared supporting text. It retains the publisher timestamp and actual receipt, discards release-note prose from generated reports, and de-duplicates the same event identity against the separately authorized historical crisis baseline.

| Event | Publisher UTC | Actual receipt UTC | SHA-256 |
| --- | --- | --- | --- |
| Terra emergency staking restriction, v0.5.19 | 2022-05-12 16:55:14 | 2026-12-13 10:29:57.954859 | `f49b029c208f37672696cf0ef6df32a4171170e97fbb6f94b697ca4b8d18aa61` |
| Terra swap and IBC restrictions, v0.5.20 | 2022-05-13 07:05:59 | 2026-12-13 10:30:00.295786 | `5f72924333850c5856cdfab2e665935241057549cbebb04a3137fe60fae829a2` |

They are two publisher observations within one incident family, not independent events or evidence of a causal move in BTC, ETH or SOL. Phase 11 report scope invalidation responds to the Terra grant and publisher revision. [Staking source](https://api.github.com/repos/terra-money/classic-core/releases/tags/v0.5.19) · [Swap source](https://api.github.com/repos/terra-money/classic-core/releases/tags/v0.5.20) · [Terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)

## Independent source probes

The following are bounded outbound checks, separate from ordinary CI. CONNECT 403 means the Cloud proxy responded before an upstream exchange or publisher. It is not an upstream response, entitlement, schema verification or evidence of a provider outage.

| Financial variable | Independent sources tested | Result and next eligible scope |
| --- | --- | --- |
| Settled funding and perpetual history | OKX funding and archives, Bybit public funding, Bitget historical funding, Deribit funding, Kraken Futures historical funding, Gate USDT futures funding, Hyperliquid public `fundingHistory`, Binance USD-M REST | CONNECT 403 before publisher on each tested host. No new venue admitted. Their native contracts and funding intervals are not interchangeable. Bybit OI and premium and Hyperliquid depth/other payload types were not separately exercised after host denial. |
| Fiat USD venue OHLC | Kraken REST and Coinbase Exchange | Kraken returned HTTP 200 for SOL/USD, with 720 closed daily rows from December 23, 2024 through December 12, 2026 plus the provisional December 13 bar. The payload used eight fields per row. Official documentation states bounded recent coverage rather than unbounded historical pagination. The existing project rights review remains unresolved for archival integration and derived use, so this response remains probe evidence. Coinbase was denied at CONNECT. [Kraken OHLC](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/) · [Permission review](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix) |
| Solana activity, DeFi and TVL | Solana mainnet RPC host, DefiLlama historical Solana TVL, official DefiLlama documentation repository | RPC and data endpoint were denied at CONNECT. The official free endpoint register returned HTTP 200, which supplies documentation rather than market or network observations. TVL remains distinct from executable bids and offers. [Free endpoint register](https://github.com/DefiLlama/api-docs/blob/main/llms-free.txt) |
| Original sentiment and attention | Alternative.me historical request and Wikimedia pageviews | CONNECT 403. Wikimedia pageviews would be a distinct attention diagnostic and would not satisfy the original sentiment, social or normalized search variables. |
| Macro vintages | Philadelphia Fed real-time dataset page, US Treasury rates, and ECB SDMX | CONNECT 403. Original release clocks remain required. |
| Institutional | CFTC official compressed history route | CONNECT 403. ETF net flows and publication-qualified COT remain unavailable. AUM and position size remain separate definitions. |
| Executable liquidity | OKX historical platform, Kraken Futures host and Hyperliquid information host | CONNECT 403. No reconstructed order books, and no substitute inferred from OHLCV, TVL or trade activity. |

Prior compatible acquisition routes remain enabled. The planner exposes financial identity and only applies original same-definition Binance Spot routing, with no claim of newly approved exchange alternatives or cross-exchange composites. Existing authentication and permission constraints remain in force. Incomplete higher-priority methods remain in the backlog with exact required observations, rather than founder-operated downloads.

## All-ten index readiness

| Index | Reviewed before | Phase 11B result |
| --- | --- | --- |
| IDX-01 Market Risk | Partial price-risk score | Existing BTC result reproduced at **16.42/100** descriptive points. More asset price histories support scoped diagnostics without changing concentration/premium requirements. |
| IDX-02 Speculative Euphoria | Blocked | Unchanged. Aligned original sentiment and eligible funding needed. |
| IDX-03 Capitulation Pressure | Blocked | Unchanged. Original sentiment and aligned futures aggressor side needed. Spot data cannot substitute. |
| IDX-04 Retail Attention | Blocked | Unchanged. Distinct authorized search, social and optional trade-size windows needed. |
| IDX-05 Institutional Flow | Blocked | Unchanged. Eligible reported flows and CFTC publication-time observations needed. |
| IDX-06 Leverage Fragility | Blocked | Unchanged. Aligned settled funding, native position sizes, matched premium and executable depth needed. |
| IDX-07 Macroeconomic Risk | Blocked | Unchanged. Genuine publication vintages and fully eligible inflation, unemployment, yield and liquidity coverage needed. |
| IDX-08 Liquidity Stress | Partial peg component only | Existing contract peg evidence retained. No genuine order-book history or full score. |
| IDX-09 Market Breadth | Blocked | Larger observational cohort, with the original dated, survivorship-controlled 20-instrument and sector requirements withheld. |
| IDX-10 Sentiment Divergence | Partial prior BTC retrospective scope | No new score on the observed snapshot. Original Alternative.me overlap and calibration still required for automatic refresh. |

No new predictive fit, signal or probability was released. New datasets can be used for descriptive aligned experiments under their rights. Prior predictive comparisons and independent release rules remain in force. A future preregistered protocol must reserve untouched evaluation periods, authenticate vintage/venue coverage, compare asset/horizon/market regimes against the registered baselines and preserve negative results.

## Assistant corrections and quantitative verification

The retrieval policy now requires a matching event class or a uniquely identified visible event. Outage, exploit, regulatory, economic and routine-release words select their own classes. A generic incident request without a category or eligible identity abstains. Category and source identity must agree when both are provided. Retractions, timestamps, revocation and citation gates remain in force.

Consented private historical risk asks now invoke existing aligned return, portfolio universe, VaR, Expected Shortfall, volatility, Sharpe, Sortino and covariance methods. With only a frozen holdings record, the result is explicitly a constant-weight retrospective scenario. It requires USD reference history for every holding, uses zero USD cash yield, assumes daily rebalancing and omits costs. Actual ledger performance remains separately measured in Portfolio. The 95% one-day empirical tail still needs 20 effective observations. With an **illustrative** USD 60 BTC / USD 40 LTC allocation applied to **genuine** 730/730 common daily returns, observed replay VaR was 4.05%, Expected Shortfall 6.18%, Sharpe 0.217, Sortino 0.305 and BTC–LTC return correlation 0.636. Consent release still invalidates the report and export. No private portfolio data or market text enters optional inference.

Validation reproduced the 503-test inherited baseline and passed **514 local tests** after remediation. Ruff, formatting and the unchanged locked dependency audit passed. Added tests exercise mismatched and ambiguous event categories, complete identity matching, original tail sample floors and evidence, DASH measurement exclusions, denied index promotion, distinct venue/quote contracts and publisher consent. Draft PR #13 records the exact-head hosted and browser verification separately.
