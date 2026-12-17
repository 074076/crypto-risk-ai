# Phase 12A live operations and private mobile access

Phase 12A updates [draft PR #14](https://github.com/074076/crypto-risk-ai/pull/14) from reviewed commit `eea3053c16ee34e0371f076104443c46715b50f8`. All 549 inherited tests passed before edits. Targeted tests reproduced missing-neighbor alert evaluation, unreachable archive gaps and delayed prospective settlement against that baseline. The original vision, index formulas, twelve market regimes, cost policy and predictive validation gates were preserved.

## Source verification on 2026-12-17 UTC

The first sweep returned Cloud CONNECT 403 for all fourteen added hosts. The existing Alternative.me and Binance archive routes were already working. After the proxy applied the new policy, each added host accepted CONNECT. The following are upstream results. These probes used the configured proxy and retained restricted samples locally.

| Host | Publisher response and scope |
| --- | --- |
| `data-api.binance.vision` | HTTP 200. Native BTC, ETH and SOL Spot USDT closed one-minute price bars and base volume flow into the collector. |
| `api.coinlore.net` | HTTP 200 JSON for the existing attributed USD reference candidate. The prior local evaluation scope remains separate from durable automatic collection. |
| `fapi.binance.com` | HTTP 451 for SOL premium and USD-M exchange information. The publisher restriction remains in force. Funding, OI, premium and contract verification stay blocked in this runtime. |
| `developers.binance.com` | HTTP 302 on the requested exchange-information page. Documentation cannot establish a current contract observation. |
| `www.federalreserve.gov` | HTTP 200 for the Monetary Policy RSS, original statement and Board disclaimer. Validated first publisher metadata and classified FOMC statements. The Board permits attributed use of qualifying public-domain material. |
| `www.philadelphiafed.org` | HTTP 200 for the vintage catalogues and the original CPI and unemployment variable pages. The two original workbooks downloaded successfully and have 245 labelled quarterly vintage columns each. Labels still need consistent availability dates and further coverage of real yields and monetary liquidity for IDX-07. |
| `www.bls.gov` | Initial feed path returned HTTP 404. The official latest-indicator RSS and its public-domain terms returned HTTP 200. The feed timestamp identifies a bulletin update, separate from original series release and revision timestamps. |
| `www.cftc.gov` | HTTP 200 catalogue and 2026 Traders in Financial Futures ZIP. Its original text had 232 Bitcoin-named contract rows across 50 report dates and five codes. These are multiple contract scopes and report dates, with publication timing and ETF net flow still needed for IDX-05. |
| `data.sec.gov` | HTTP 200 JSON metadata for a named filing entity. EDGAR acceptance and source discovery support follow-up review. The filing metadata does not measure an institutional net flow. |
| `www.okx.com` | HTTP 200 for original BTC-USDT order-book snapshots, including a 20-level request. This verifies candidate snapshots only. Venue scope, source usage and sustained executable history are required for index admission. |
| `docs.tardis.dev` | HTTP 200 documentation. Executable archive rights and machine access remain a separate gate. |
| `api.llama.fi` | HTTP 200 JSON with 2,102 Solana chain TVL observations. TVL measures DeFi value and cannot substitute for venue depth or native on-chain activity. Retention and research permissions still need qualification. |
| `earthquake.usgs.gov` | HTTP 200 official GeoJSON event feed. Asset relevance and economically qualified event classification remain separate. |
| `wikimedia.org` | HTTP 200 JSON with sampled Bitcoin article pageviews. Article attention cannot replace representative normalized search, social or small-trade evidence. |
| `api.alternative.me` | HTTP 200. Original attributed index readings continue to be collected and can issue consented index-point alerts. |
| `data.binance.vision` | HTTP 200 checksum and successful archive collection. Daily evidence remains a distinct lane. |

The worker requests at most 96 closed minute bars per enabled Spot pair using pace-limited REST. The adapter checks the UTC grid, receipt freshness and strict Binance candle schema. Times mark completed bars. Exact exchange publication time is unknown. The worker persists native open, high, low and close values and base volume, computes adjacent percentage moves and sample volatility per bar, and uses the original robust anomaly score only with a contiguous 90-return baseline. It retains unreferenced minute evidence for 48 hours and alert-dependent minute evidence for 30 days. This is a local retention limit within the authorized scope. Historical research evidence and immutable study decisions use separate bounded budgets. Source revocation withholds dependent analytics and withdraws affected alerts.

Federal Reserve and BLS monitors admit publisher metadata, receipt clocks and safe classified labels. The original Board language and linked releases are available at the publisher. A Fed statement and a later BLS bulletin are distinguishable. The assistant can cite them and preserves uncertainty about asset effects. The BLS feed covers a summary bulletin. It requires original series vintage evidence for macro index scoring. Permissions for private authenticated viewing apply only to this government bulletin metadata.

## Operational fixes

- The alert worker evaluates both windows affected by a new or revised close. It waits for consecutive inputs, invalidates prior dependent alerts and records one replacement for a new qualifying dependency pair.
- Archive 404s receive a persistent retry deadline. The next cycle can advance to other missing partitions. A bounded older-gap search supports delayed prospective settlement without dropping pending decisions at a moving query cutoff.
- Active read paths check the current source generation. Revoked or superseded observations remain unavailable to reports and alerts. Long-running research decisions remain immutable and do not carry model publication approval.
- The daily brief summarizes observed currency, freshness, movement, volume and anomaly calibration before receipt details. The source-qualified nine-section assistant retains the existing conditional reaction and historical comparison gates.
- The one-minute, daily, sentiment and official publication rules are explicit opt-ins. The worker persists deduplicated in-app notices. Local OS pop-ups and push delivery require separate verification.
- The worker records due, actual start, first and last receipt, parser verification and calculation completion timestamps. Official publication clocks are stored separately. A click records display acknowledgement as an explicit user action. Spot and initial backfill observations do not supply verified publication-to-display targets.

## Original acceptance IDs

| ID | Phase 12A evidence and remaining acceptance |
| --- | --- |
| EVT-01 | Original Fed and BLS monitoring is operational. Broader independently classified releases, retractions and source rights remain to qualify. |
| EVT-02 | Fresh contiguous Spot and local anomaly calculations operate. Evidence for liquidity, futures, stock-flow and transaction anomalies remains incomplete. |
| EVT-03 | Original government records and independent market observations broaden evidence. Labelled incident and quiet cohorts remain open. |
| EVT-04 | Independent event-conditioned model and economic evaluation remain gated. |
| EVT-05 | The nine-section assistant can cite admitted original publications and abstains from unsupported asset attribution. New portfolio and historical claims need eligible input coverage. |
| EVT-06 | Continuous local polling, alert delivery, restart, quiet hours on price and publisher alerts, deduplication, retention and scoped permission testing. Physical mobile and broader operations need verification. |
| EVT-07 | Internal cycle and receipt-to-assessment stages are recorded. Genuinely new event publication-to-display targets and deployment resource checks remain open. |

## Index readiness

| Index | Scoreable Phase 11 retrospective scope | Phase 12A status |
| --- | --- | --- |
| IDX-01 Market Risk | 90% coverage | Original retrospective scope remains scoreable. Fresh Spot supports a separate observed diagnostic. |
| IDX-02 Speculative Euphoria | 100% documented BTC | Original scope remains scoreable. New spot and sentiment capture do not supply freshly qualified funding and historical overlaps. |
| IDX-03 Capitulation Pressure | 85% | Original scope remains scoreable. Verified live liquidation histories remain missing. |
| IDX-04 Retail Attention | Blocked | Genuine Wikipedia pageviews received. Representative normalized search, social and small-trade measures remain required. |
| IDX-05 Institutional Flow | Blocked | CFTC native contract rows and SEC filing metadata reached. Actual ETF flow, initial AUM and publication-qualified CFTC coverage remain required. |
| IDX-06 Leverage Fragility | 80%, blocked | Genuine OKX books were sampled. Approved executable depth covering the original venue, measurement and coverage thresholds remains absent. |
| IDX-07 Macroeconomic Risk | Blocked | Original Fed and BLS release metadata and Philadelphia vintage catalogues reached. All weighted input histories and calibration remain required. |
| IDX-08 Liquidity Stress | Partial stablecoin diagnostic | Genuine spread and order-book sample available for qualification. Sustained synchronized executable depth remains open. |
| IDX-09 Market Breadth | Blocked | Dated, survivorship-controlled eligible membership and sectors remain required. |
| IDX-10 Sentiment Divergence | 100% documented BTC | Original BTC scope remains scoreable. Sentiment updates support separate alerts. |

The fixed register retains 9 resolved and 35 open requirements. Observed performance and exact hosted verification appear in the PR. [Fixed blocker register](PHASE_11C_BLOCKERS.md#phase-12a-disposition)

## Windows and mobile operation

`start-cryptorisk.cmd` synchronizes the reviewed lock on each run and opens the loopback app after health is ready. A first launch can install uv using its official Windows Package Manager entry. `repair-cryptorisk.cmd` reinstalls locked dependencies. `backup-cryptorisk.cmd` creates a separate offline copy. `update-cryptorisk.cmd` requires a clean tracked tree, a full explicitly approved commit present on official main, a private backup and user confirmation. Dependency failure restores the previous code so the normal launch can resynchronize it. Research storage is separate.

Private mobile access runs independently of the main loopback terminal, requires a separate Serve route and checks the approved login and origin. File exports and desktop holdings stay local. Review actual Tailscale policy and Safari sessions before relying on the device integration. [iOS access guide](IOS_ACCESS_GUIDE.md)
