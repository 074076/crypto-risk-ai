# Phase 01 permitted live verification

Cloud egress was observed enforced after reconnection. CoinLore, Kraken REST, Binance public REST and CoinGecko API endpoints returned actual HTTP responses. Initial probes for Coinbase REST and both WebSocket candidates returned CONNECT 403 before the provider could respond. The Kraken allowlist retest below supersedes that initial Kraken result. The HTTP 401 from CoinMarketCap was an upstream authentication response. This distinguishes proxy policy and missing authentication from provider downtime, geography, rate limiting or a TLS failure. No DNS/egress bypass was attempted.

## Validated source samples

All dates are 2026-12-10 UTC. No raw provider payloads are committed. Recorded times are retrieval times; the quote's source time is the provider snapshot timestamp. Historical availability begins at acquisition unless independent evidence proves otherwise.

| Live evaluator endpoint | HTTP and identity | Timestamp and SHA-256 |
| --- | --- | --- |
| CoinLore `/api/v2/ticker/?id=90,80,48543,2710,58&currency=usd` | 200, validated five unique USD asset rows, decimal prices and optional nonnegative volume/cap | Source 13:47:01, received 13:47:58.231 · `0265c4179dec010302521bd7596d75d69b72ad603d0ad17e58d1a8f212f87ba0` |
| CoinLore `/api/v2/coin/ohlcv/?coin=90&limit=365` | 200, BTC/USD aggregate daily, 365/365 eligible, 0 missing, 0 quarantined | Received 13:48:01.149 · `800fcb26a6017c2c5afa106eaf4b19cd543ce52fb28065734487dbfb053e550e` |
| CoinLore `/api/v2/coin/ohlcv/?coin=80&limit=365` | 200, ETH/USD aggregate daily, 365/365 eligible, 0 missing, 0 quarantined | Received 13:48:06.374 · `b4e4eeb43d6ab7ba268a764031cd80a3b89bb45aebafd826c886c8959f1ce107` |

For both histories the validated UTC grid was 2025-12-10 through 2026-12-09 inclusive. The parser checks closed boundaries, OHLC consistency and volume denomination, and stores confirmed closed bars in DuckDB memory with acquisition receipts. The reference series are separate from exchange-specific spot bars. CoinLore's 365 days cannot supply 400 or 2,000 eligible daily loss observations. Kraken's 720-row API is a candidate for 400 after excluding provisional observations, subject to rights. The Binance archive is a candidate for longer separately denominated histories; rights and point-in-time eligibility remain unverified.

An approximately simultaneous Cloud read around 13:48–13:50 compared CoinLore's USD reference snapshot (source 13:48:02) with Kraken's last executed trade, whose REST ticker lacks a comparable source timestamp. CoinLore was 6.75 basis points lower for BTC and 7.84 basis points higher for ETH relative to Kraken. Venue and timestamp differences prevent interpreting these deltas as a pricing error.

## Automatic updates in the running application

A real Chromium session stayed on the overview without refresh clicks or synthetic input. The source timestamps visible in the UI were **13:47:01, 13:51:02 and 13:54:02 UTC**, with five rows at each update and three distinct displayed quote sets. Observed source-to-source gaps were 241 seconds and 180 seconds, with a 180-second app schedule. A separate four-sample REST check (approximately 180 seconds between requests) observed 179, 181 and 179 seconds between sampled source timestamps, distinct price digests, and 203–480 ms request times. These are observed polling intervals and point samples. They do not establish the provider's intrinsic update interval or streaming latency.

The local program validated the exact source response before constructing table rows. Closed BTC/ETH bars were read through the observed in-memory DuckDB store. A Chromium screenshot captured the actual quote rows and candlestick/volume display. A separate browser check selected ETH history, verified its chart, and confirmed the live view remained visible at 390 px width. No provider data was exported as a downloadable dataset.

## Gate assessment

| # | Requirement | Assessment |
| --- | --- | --- |
| 1 | Legitimate zero-cost current provider | Passed for attributed local REST evaluation. |
| 2 | Applicable usage permission reviewed | API and general terms reviewed. Local evaluation bounded; production rights sign-off open. |
| 3 | Actual independent retrieval | Passed, including independent Kraken comparison. |
| 4 | Automatically updated BTC and ETH | Passed in Chromium for near-real-time polling; three snapshots and changing displayed quotes. |
| 5 | Verified streaming or founder-approved polling | **Pass for local technical verification.** Kraken stream updates were rendered in the dashboard. |
| 6 | BTC and ETH supported history | Passed for local evaluation, 365 closed UTC rows each. |
| 7 | Genuine live dashboard values | Passed for attributed local Streamlit evaluation. |
| 8 | Freshness, source and timestamps | Passed for local evaluation. |
| 9 | Missing/unavailable behavior | Passed deterministic tests; real WebSocket denial separately recorded. |
| 10 | Verified sustainable free-tier consumption | Documented keyless/no monthly quota, endpoint ceiling and shared consumption model. No long-term production load test. |
| 11 | Synthetic/live isolation | Passed. Local provider memory cache and synthetic demo use separate stores and modes. |
| 12 | Critical findings | Dataset identity/schema, exact fresh-acquisition coverage, displayed provenance and observed research eligibility implemented with regressions. |
| 13 | Regression suites | See [validation and PR checks](PHASE_01_VALIDATION.md). |
| 14 | End-to-end real evidence | Live REST parser, observed in-memory DuckDB history, and rendered Streamlit overview exercised. Kraken WebSocket updates were observed end to end in the loopback dashboard. |
| 15 | Intended public display and derived use | **Blocked.** CoinLore API permits attributed website/research uses, but broader terms and retention/derived/AI scope need documented clarification and sign-off. |
| 16 | No mandatory paid dependency | Passed for the selected local stack. No keys, subscriptions, trials or card details used. |

Temporary timeout, 429, stale and recovery behavior is verified offline. A provider-side 429 was not deliberately provoked against a real public service. The opt-in Actions workflow requires operator authorization and remains separate from offline CI. Its runner-region use is not preapproved and the workflow must be available to GitHub Actions before dispatch.

See [provider rights and budgets](LIVE_DATA_PROVIDER_SELECTION.md) and the [Windows/network procedure](PHASE_01_RUNBOOK.md#coinlore-local-evaluation-and-streaming-egress).

## Kraken WebSocket retest after egress approval

On 2026-12-10 at 14:03 UTC, the enforced Cloud allowlist included `ws.kraken.com`. A TLS-verified connection to `wss://ws.kraken.com/v2` returned HTTP 101 in 296 ms in one measured run. Kraken acknowledged public, trade-triggered `ticker` subscriptions for both BTC/USD and ETH/USD. Each pair delivered an initial snapshot and a subsequent update with a provider timestamp.

| Pair | First update source (UTC) | Client receipt (UTC) | Observed source-to-receipt difference |
| --- | --- | --- | --- |
| ETH/USD | 14:03:29.042627 | 14:03:29.130839 | 88 ms |
| BTC/USD | 14:03:30.300290 | 14:03:30.365983 | 66 ms |

These are single samples and depend on clock alignment. The probe used no credentials, stored no payloads and closed the connection after verification. This closes the WebSocket egress and subscription check. The following dashboard check also verified application streaming and controlled reconnect. Production usage rights remain to be verified. C1 remains open.

## Final dashboard and cache checks

A Chromium session on the real loopback Streamlit app rendered Kraken venue-specific BTC/USD and ETH/USD prices, with changing values and timestamps on both pairs without manual refresh. Across eight sampled rows at 14:10 UTC, provider timestamp to application receipt was **57–196 ms**. Application receipt to first browser observation was **328–1,650 ms**, including the one-second fragment cadence, startup and browser sampling. These samples depend on clock alignment and do not represent a latency guarantee. The Reconnect ticker button deliberately closed the socket; the browser observed the stale-price warning, followed by automatic reconnection and current quotes. No external outage was induced. No ticker payloads were persisted.

The stricter 365-day CoinLore smoke passed for BTC and ETH in a fresh local process around 14:11 UTC, with 365/365 eligible each, zero missing days and zero quarantined days. A regression rejects seven bars presented as 365. The restart regression separates a normal five-minute request reservation and short shared pacing from any longer provider Retry-After, which stays on disk and takes precedence. No market observations are written into the scheduler store.

Gate 2 remains **open** for applicable Kraken API terms confirmation and CoinLore scope reconciliation. Gate 15 remains **blocked** for production/public display and related rights. Gates 1, 3–8, 11–12, 14 and 16 have local technical evidence in this report. Gate 9 includes controlled in-app reconnect and offline failure tests. Gate 10 has documented local free usage and limits; production load remains unverified. Gate 13 is tracked by the [PR checks](https://github.com/074076/crypto-risk-ai/pull/2/checks). There is no Phase 01 production approval or Phase 02 authorization.


## Revised acceptance decision

Published CoinLore API terms support attributed, subscription-free local monitoring and historical research. That local live-data gate passes on the real provider evidence. Genuine Kraken streaming passed technically in the prior app observation; its local third-party-app authorization is still unresolved under the applicable regional terms. This distinction leaves the full mandatory local package including authorized true streaming open, independently of future deployment. Open-source code distribution, public deployment, persistent retention and AI processing each have their own gate in the [provider permission matrix](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix).

The streaming integrity revision latches equal-timestamp disagreements until a strictly newer observation, rejects stale snapshots as reconnection confirmation, ignores malformed frames and counts repeated short-lived connections toward the retry limit. Offline fault tests cover those cases. No additional Kraken app traffic is required to establish what the provider terms say.

Recheck under the revised policy, 2026-12-10 UTC: Chromium observed both BTC and ETH prices change automatically between CoinLore source snapshots at 14:26:02 and 14:29:01. The dashboard displayed source freshness, provider attribution with its official hyperlink, and 30/30 selected daily bars. A separate live smoke verified 365/365 eligible daily bars for each symbol, with zero missing and zero quarantined, acquired at 14:27:24 UTC (BTC) and 14:27:29 UTC (ETH). Neither verification used synthetic data or a subscription. The prior real Kraken dashboard replay remains the latest live streaming evidence; this revision rechecked its failure handling offline while the scope of applicable Kraken app permission is unresolved.
