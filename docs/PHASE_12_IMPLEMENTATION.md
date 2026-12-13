# Phase 12 continuous financial intelligence

## Baseline and review scope

Phase 12 starts from merged Phase 11 commit `1c5d59b17bdbb7c40fc38055706d20f46865b83b`. Its tree was compared with the independently reviewed commit `39eec60a108fc5ec9e5cdc90bdec15781544349c` using `git diff --exit-code`. The inherited suite passed all 539 tests before changes. The SHA-256 of `PRODUCT_VISION.md` remains `49d413cf7f7c690db3b382e110bf02f5cad03f24c9aa1d7907ce1f996ffbbf63`. The predictive validation, original index methodology and EVT requirement documents remain governing gates.

The local launcher starts collection independently of the Streamlit server and browser page. Operator authorization is explicit and persists per lane. Five independently scheduled lanes use three publisher scopes. A lane reserves a restart-safe lease before requesting anything. Failed requests back off independently. Binance requests share archive pacing with the existing provider quota store. A bounded number of new partitions enters each cycle. An interrupted cycle can replay validated partitions safely because unchanged values preserve their first receipts. Each source has its own authorization generation. The collector checks it before subsequent requests and again in the write transaction. A withdrawn generation cannot return through a new grant. See [local operating instructions](../README.md#continuous-local-research).

The database stores normalized private evidence, individual measurement and receipt times, publication precision, URLs and SHA-256 fingerprints. It uses SQLite transactions, scoped indexed queries and a 100,000 revision budget. Existing large on-chain and derivatives stores remain separate. Raw HTTP payloads are processed in bounded memory and are unnecessary for rendering this ledger. Under revocation the ledger preserves audit records privately while withholding evidence and withdrawing dependent alerts. Physical retention and deletion schedules require a separate pre-release review.

The daily briefing groups eligible changes by UTC receipt date and shows a comparison with the previous day's eligible record count. It distinguishes archive evidence from current market observations. Original Anza software metadata can participate in the existing nine-section assistant through the same asset and category qualification. The integration preserves source revocation and withholds export of reports using the continuous metadata scope. Software publication does not establish a network outage, activation or a causal price reaction.

## Production evidence collected on 2026-12-13 UTC

From the authorized Cloud execution environment with no credentials. The first completed continuous worker cycle admitted the following before any browser visited the app. Exchange dates refer to the **UTC session's start**. Price marks are the close at the following midnight. Provider attestations and actual receipts are distinct clocks.

| Publisher and exact route | Initial operating coverage | Example evidence and receipt |
| --- | --- | --- |
| Binance public data `https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2026-12-11.zip` and `.CHECKSUM`, with same-publisher monthly backfill | 33 BTC/USDT daily bars dated 2026-11-01 through 2026-12-11. The initial cycle includes November, Dec 01 and Dec 10–11. December 02–09 were initially pending. | Dec 11 session, received 19:26:32. ZIP SHA-256 `2f614611ca89af776ef3d097a7c3fb1d148a89f0d46ad8675b3a88bf80b737a7`. |
| Binance public data `https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1d/ETHUSDT-1d-2026-12-11.zip` and `.CHECKSUM`, with same-publisher monthly backfill | 33 observations per first cycle over the same instrument-specific calendar and gaps as BTC. | Dec 11 session, received 19:26:28. ZIP SHA-256 `0fd1beb46f00dadcc4e00f8494054f12d002f3298983567ce5a667dad793b6d7`. |
| Binance public data `https://data.binance.vision/data/spot/daily/klines/SOLUSDT/1d/SOLUSDT-1d-2026-12-11.zip` and `.CHECKSUM`, with same-publisher monthly backfill | 33 observations per first cycle over the same instrument-specific calendar and gaps as BTC. | Dec 11 session, received 19:26:30. ZIP SHA-256 `4e065b064b4793384e7ba3f4633ed94d12c4fe963cdd4bb564fe55a4d8e88c32`. |
| Alternative.me `https://api.alternative.me/fng/?limit=14&format=json` | 14 distinct daily readings from 2026-11-30 through 2026-12-13. No missing dates in the returned interval. | Dec 13 reading received at 19:26:22. Historical publication instant unknown. SHA-256 `8f3a6afaf65c16e272f2b8d2d5c15a96f35261a30ac9888321452c240290b3d3`. |
| Anza at `https://api.github.com/repos/anza-xyz/agave/releases?per_page=100&page=1` | 52 selected stable client software publication records, dated 2025-07-18 through 2026-12-08. Filtered publisher page, so the count does not imply exhaustive incident coverage. | Latest publication in the batch at 21:55:58 on Dec 08. Batch received Dec 13 at 19:26:23. SHA-256 `50c9f200e213a35ee4dfd4f478970efdf91e8a16cc37f4ce68b117b2a0c3cae6`. |

Each SHA-256 identifies acquired publisher bytes. Real time trials require market feeds with separately approved permissions. No portfolio records, credentials or bulk financial datasets were committed. This report publishes fingerprints and operational metadata. It does not repeat the individual source values used in the first draft evidence table.

For the five observed acquisition cycles above, wall times were respectively 46.55 s, 42.66 s, 44.35 s, 0.41 s and 1.32 s. The Spot times include two daily partitions, one monthly partition, one missing daily partition, checksum requests and shared request pacing. The lanes ran concurrently. These small samples do not support reliable per-lane p95/p99 estimates. Staged timing does not establish public-to-display performance. Browser acknowledgement records the explicit user action only.

## Final operational and engineering verification

The clean Linux x86-64 environment used Python 3.12.14, kernel 6.18.64 and five visible logical CPUs. A sustained bounded acquisition trial recovered **86 BTC, 87 ETH and 86 SOL** native daily sessions at 19:37:17 UTC, measured from September 11 through December 11, 2026. December 4–9 were still missing for BTC and SOL, and December 5–9 for ETH. These are partially filled archive calendars during backfill. The last completed close and checksum were verified independently for each instrument.

The final clean-launch instance produced an eligible SOL/USDT threshold alert, which Chromium displayed at desktop and 390 CSS pixels. A second clean launch restored that alert and all 18 actual prospectively captured BTC/ETH/SOL abstentions. Revoking SOL authorization withheld the prices and six dependent decisions and withdrew the acknowledged alert. No prospective outcomes have matured in this operating trial. The original Anza event answer rendered with all nine report sections and with export disabled for the monitored metadata.

| Measurement | p50 | p95 | p99 | Scope |
| --- | ---: | ---: | ---: | --- |
| Daily eligible receipt snapshot | 1.149 ms | 1.517 ms | 2.354 ms | 50 warm local reads over 165 admitted records |
| SOL native historical close lookup | 0.362 ms | 0.600 ms | 1.472 ms | 50 reads over 33 admitted closes |
| Permission-scoped alert inbox | 0.102 ms | 0.232 ms | 0.418 ms | 50 reads of one live inbox entry |
| Prospective journal lookup | 0.150 ms | 0.272 ms | 0.333 ms | 50 reads over 18 actual decisions |

Loopback health returned after a 1.768-second restart. First-session browser navigation to the briefing took 1.490 seconds on desktop and 2.077 seconds on mobile in one run each. Resident memory snapshots were approximately 156 MiB for the launcher and collector, and 295 MiB for Streamlit with an active browser. The test ledger used 164 KiB. These measurements exclude external source acquisition unless explicitly stated. They do not validate an end-to-end live event target.

The full suite passed **549 tests**. Ruff lint, formatting for 151 files, diff validation, the locked dependency vulnerability audit and a clean locked Linux install passed. Desktop and 390px Chromium opened all sixteen original workspaces under the locally available observed/missing-data configuration. The Windows test job covers the Python environment and regression suite. The Windows launcher was not manually browsed. The hosted matrix and exact review head are linked from the draft.

## Network and permissions

| Exact host | Bounded probe result | Purpose and next admissible step |
| --- | --- | --- |
| `data.binance.vision` | Publisher 200 on BTC, ETH and SOL Spot daily ZIPs and checksum companions. | Continue bounded archive collection under the existing local noncommercial Binance public data scope. |
| `api.alternative.me` | Publisher 200. | Continue attributed BTC-oriented sentiment refresh. |
| `api.github.com` | Publisher 200 for the original Anza repository. | Retain local release metadata only, with publisher attribution. Raw release notes remain outside the processing path. |
| `data-api.binance.vision`, `api.coinlore.net` | Cloud CONNECT 403 before publisher response. | Authorize only a compatible scoped market route for near-real-time observations. Recheck retention, freshness and trading data permissions independently. |
| `fapi.binance.com` | Cloud CONNECT 403 before publisher response to USD-M exchange information. | SOL contract specification and denomination review. Authorize alongside `developers.binance.com` only if contract history and field semantics are needed. |
| `www.federalreserve.gov`, `earthquake.usgs.gov` | Cloud CONNECT 403 before publisher response. | Original monetary policy RSS and USGS event measurements. Verify topic, financial relevance and rights before collection. |
| `www.philadelphiafed.org`, `data.sec.gov`, `www.cftc.gov` | Cloud CONNECT 403 before publisher response. | Real-time macro vintage archive, institutional filings and publication-qualified positioning. Filed holdings cannot stand in for actual net flows. |
| `www.okx.com`, `docs.tardis.dev` | Cloud CONNECT 403 before publisher response. | Check executable L2 history, instrument comparability and documented sampled-data rights. Only assess `datasets.tardis.dev` after route and usage verification. |
| `api.llama.fi` | Cloud CONNECT 403 before publisher response. | Permit a bounded DeFi history probe. TVL remains a separate diagnostic. |

These are scoped candidates for the environment owner. No unrestricted access or manual dataset handling is necessary. A CONNECT denial establishes environment reachability only. The terms registry constrains collection and storage to the existing approved local purposes. Model training, AI processing, public display, redistribution and commercial use remain separate permission checks. No new scope was granted to Kraken or to a reachable host's other content.

## Anomalies, alerts and operations

The archive-only price diagnostic reuses the approved robust score with 90 prior returns, requiring a contiguous 92-close sample overall. The threshold is 4 in absolute robust-score units. Gaps, zero dispersion and stale closes suppress the calculation. Early coverage supports a simpler user-selected close-to-close threshold alert using a native instrument pair, independent of statistically calibrated anomaly eligibility. The price alert requires consecutive completed closes and a measurement within 52 hours. A one-day difference is a descriptive observation. The system does not classify it as an incident or causal mechanism.

The local inbox supports per-asset consent, UTC quiet hours, a 12-per-24-hour local cap, explicit acknowledgements, evidence links and corrections. A change to either close in the alerted return invalidates that alert. Explicit permission withdrawal hides both competing generations and alert financial content. The worker preserves authorization and cooldowns across restarts. No external notification channel is configured in this scope.

| Acceptance scenario | Evidence and remaining requirement |
| --- | --- |
| A · Abnormal price movement | Genuine checksummed daily marks and a deterministic anomaly implementation. Explicit threshold delivery, gaps, quiet hours and deduplication are covered by synthetic tests. Live anomaly-to-notification and false-alarm statistics remain open. |
| B · Original economic announcement | Federal Reserve feed denied before publisher. Existing Phase 07 historical methodology is preserved. |
| C · Network incident | Original Anza metadata flows to the briefing and assistant as software publications. A genuinely received verified outage, handling of a live retraction and financial reaction measurement remain open. |
| D · Stablecoin stress | Existing historical diagnostic preserved. Qualified prospective stablecoin observations and portfolio consent are required for the continuous path. |
| E · Derivatives stress | Existing retrospective funding, OI and premium scopes preserved. No continuous, permission-qualified derivatives feed or executable depth was added. |
| F · Provider outage | Rate-limit cooldown, independent lane failure, degraded health and bounded backfill exercised with fixtures. Cloud CONNECT failures were observed separately. |
| G · Restart | Persisted acquisition leases and alert deduplication verified. Worker collection was observed before the first browser page load. |
| H · Permission withdrawal | Stale in-flight and reauthorized generation rejection, evidence withholding and alert withdrawal exercised. Genuine observer history can be withdrawn without changing disk audit history. |

Median, p95, p99 and resource details require larger operating cohorts and instrument-compatible live feeds. The operational evidence here is a bounded authorized local run. The initial full archive attempt hit the 100-second cycle timeout. After bounding each Spot lane to two recent checks, one completed monthly backfill and one daily gap, the next production run completed. This preserves the timeout rather than removing the budget.

## Original EVT acceptance and scientific limits

| EVT | Current Phase 12 disposition |
| --- | --- |
| EVT-01 | Original publisher collection operational in the Anza software-publication scope. Economic, geographic and verified independent incident breadth remain open. |
| EVT-02 | Genuine delayed Spot inputs and production robust-price diagnostic. Other variables, live feeds and independently sampled false alarms remain open. |
| EVT-03 | Native-source validation and deterministic publication typing ready for admitted metadata. Expanded independent labelled public event cohorts are missing. |
| EVT-04 | Existing historical analogue machinery preserved. The new release batch does not add independent crisis or outage families. |
| EVT-05 | Nine-section assistant uses compatible monitored releases. Wider event impacts, revisions and genuine continuous portfolio scenarios remain gated. |
| EVT-06 | Local archive acquisition and alert lifecycle measurable in their documented scopes. Original detection, classification, analogue, assessment and response latency targets remain unverified under newly received significant events. |
| EVT-07 | Permissioned durable in-app alert delivery and acknowledgement implemented for compatible daily Spot thresholds. Continuous market breadth, other alert types, and independently measured source-to-display delivery remain open. |

The six horizons, BTC/ETH/SOL predictive abstention, existing immutable research journal, leakage checks and model approval gates remain in force. An opt-in continuous venue journal registers immutable, real-time abstentions on the six horizons, scoped to the exact authorized Binance Spot USDT instrument and a known input revision. The first subsequent UTC close anchors a separate cost-adjusted reference path. Outcomes are persisted only when the complete path has matured and been acquired. The implementation starts no automatic model fitting or released forecasts. Independent cohorts and model training permission remain required for scientific acceptance.

## Index readiness

The before and after scopes refer to the same documented historical study, not current conditions. The new data is delayed Spot, sentiment and publication evidence. It does not add missing independent calibration variables in the original engines.

| Index | Before Phase 12 | After this change and open input |
| --- | --- | --- |
| IDX-01 Market Risk | 90%, retrospective | Same scope. Market concentration and synchronized futures premiums remain limited. |
| IDX-02 Speculative Euphoria | 100%, documented BTC 90-day scope | Same scope. Broader venue and continuous funding eligibility remain open. |
| IDX-03 Capitulation Pressure | 85%, retrospective | Same scope. Verified liquidations remain unavailable. |
| IDX-04 Retail Attention | Blocked | Representative search and social attention and financially eligible small-trade histories needed. |
| IDX-05 Institutional Flow | Blocked | Eligible actual ETF flows, beginning AUM and publication-qualified positioning needed. |
| IDX-06 Leverage Fragility | 80%, blocked | Mandatory native executable order-book depth is missing. |
| IDX-07 Macroeconomic Risk | Blocked | Original release vintages and consistent coverage needed. |
| IDX-08 Liquidity Stress | Partial stablecoin diagnostic | Synchronized spreads and executable depth remain unavailable. |
| IDX-09 Market Breadth | Historical membership blocked | Eligible dated primary membership, sectors and delisting histories needed. |
| IDX-10 Sentiment Divergence | 100%, documented BTC scope | Same score scope. Recent sentiment now refreshes independently of the page view. |

The fixed register retains all 44 IDs. The before count was 9 resolved and 35 open. The current count is 9 resolved and 35 open. B-004, B-035 and B-043 gained scoped operational evidence, while the broader live-venue, independent incident and performance gates stay open. [Fixed blocker register](PHASE_11C_BLOCKERS.md#phase-12-disposition)

## Cumulative product vision audit

| Original sections | Evidence in scope |
| --- | --- |
| 1–3 · Mission, repository, stack | Separate branch from the reviewed tree. Python, Streamlit and SQLite use the locked stack. |
| 4–9 · Market, technical, behavioural, participation, FGI and derivatives | Preserved research dashboards and scoped permission rules. Original archive and sentiment collection independently scheduled. Broader authenticated and live feeds remain restricted. |
| 10–13 · On-chain, macro, government and crises | Existing methods retained and navigation exercised. Independent real-time and historical input gaps remain in the original register. |
| 14–18 · Portfolio, regimes, indices, prediction and Backtesting Lab | Original engines, gates and portfolio session consent preserved. No original index definition or scientific threshold was changed. |
| 19–21 · Assistant, sources and UX | Original nine-section assistant, permission-aware Anza metadata, sixteen named workspaces, continuous briefing and health panels. |
| 22–23 · Architecture and verification | Durable collector and source lifecycle with regression coverage. Independent legal, production security and end-to-end operations reviews remain gates. |
| 24–26 · Open source and release | Existing issue and PR templates, community conduct, security policy and proposed release notes. Public release and deployment remain separate approvals. |

## Release handover

Proposed next version is `0.2.0-rc.1` after independent engineering review. The version and dependency lock in this branch remain aligned to the inherited project. The draft is for local private research. Assessment of public use must include applicable financial regulation, data retention, publisher terms, reporting rights, independently measured operational latency and cybersecurity review. [Security and release checklist](../SECURITY.md)
