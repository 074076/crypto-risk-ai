# Phase 05 data coverage

The following are metric-specific gates. C1–C4 retain their existing scope and thresholds. Phase 05 does not extend their eligible instruments, horizons or use rights.

| Scope | Verified data | Local release eligibility |
| --- | --- | --- |
| BTC/USDT and ETH/USDT Binance Vision Spot, daily | 30/30 closed UTC days for both assets, opening 2026-11-11 through closing 2026-12-11. Zero missing closed dates in each declared window. | Spot turnover, taker activity and quote CVD in the scoped local dashboard. History charts require 20 contiguous closed days. CVD resets at gaps. |
| BTC/USDT and ETH/USDT Spot trades | 100 individual executions returned for each current request. Request-specific start/end and receipt shown. Population completeness and total venue coverage are unknown. | Sample execution-size metrics and descriptive threshold shares. The recent-sample freshness indicator expires after two minutes. |
| Binance Vision BTC/ETH USD-M perpetual archive | Founder-attested BTC and ETH November files supply 90/90 funding and 30/30 candle rows per market. Both November 30 positioning archives provide 288/288 observations. | Funding plots and archive summaries require a validated selected ZIP. Settled-rate totals split at missing settlements and interval changes. Positioning expected grid is 288 five-minute records per date. Per-metric missing values remain missing. |
| Cross-market turnover, premium and HHI | 20 common BTC closes and 20 common ETH closes in the observed Spot and futures history. One venue. | Eligible same-venue quote turnover and last-close premium. Cross-venue HHI remains unavailable. |
| Completed forced orders and leverage | No authorized complete or sampled executions feed verified for release. | Calculator exercised by fixtures. Dashboard withholds observed counts, heatmaps, leverage estimates and cascade attribution. |
| SEC, issuer ETF and treasury data, CME | Provider or rights/timing gates remain open. | Product candidates and fixture-based accounting. Actual holdings, flow totals and prices unavailable. |
| CFTC CME Bitcoin TFF futures-only | Official candidate export blocked in Cloud. User-attested JSON schema tested in deterministic fixtures. | Import records actual receipt and as-of dates separately. No automatic acquisition, historical release timestamp or verified multiplier for the observed report. |
| Search, social and speculative sectors | No eligible time series. A current CoinGecko category query returned HTTP 200. | Search normalization, social sampling/bot filtering and historical sector membership unavailable. |

The quote currency for Binance data is USDT. CoinLore’s fiat-USD routes remain distinct. Source permissions, exact probes and refresh limitations are in the [provider assessment](PHASE_05_PROVIDER_ASSESSMENT.md).

## Remediation coverage and release

Fresh genuine Spot reads confirmed 30/30 BTC/USDT and ETH/USDT closed daily observations and the same independent source scope. These records now reach the typed Spot evidence engine. The initial Cloud remediation could recover no genuine futures payload directly. The founder-assisted follow-up below resolved historical admission. CFTC, ETF and SEC coverage remains unverified. Observed SOL admission remains disabled. [Actual evidence](PHASE_05_VALIDATION.md) · [Source investigation](PHASE_05_PROVIDER_ASSESSMENT.md)

## Latest genuine historical validation

Founder-assisted imports supersede the earlier zero-admitted archive counts. BTC and ETH each have 90/90 November eight-hour settlements, 288/288 five-minute positioning timestamps on November 30, and 30/30 November daily futures bars. Each has 20 common daily closing timestamps with the direct Spot sample. Adjacent daily OI boundaries, matched OI marks and genuine institutional and liquidation series remain unavailable. [Genuine archive validation](PHASE_05_GENUINE_VALIDATION.md)
