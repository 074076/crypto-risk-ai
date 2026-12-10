# Phase 02 data coverage and permission gates

CoinLore USD aggregate reference quotes and closed daily BTC/USD and ETH/USD backfill are the approved local baseline. Use bounded, attributed, memory-only data. CoinLore publishes permission for attributed API research. The project keeps public deployment, durable provider data retention, bulk redistribution, AI processing and authorized exchange streaming as independent gates. The source endpoint's availability does not decide any of those gates. The implementation requires no paid plan. [CoinLore API documentation](https://www.coinlore.com/cryptocurrency-data-api) · [CoinLore general terms](https://www.coinlore.com/terms-of-use) · [Provider permission matrix](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix)

| Gate | Result |
| --- | --- |
| Current local valuation | Verified observed CoinLore BTC and ETH reference marks in a hypothetical USD ledger. Current additional assets can be valued if compatible eligible marks are present. |
| Short-window descriptive research | Verified 90/90 matching BTC and ETH daily returns for return dates 2026-09-12 through 2026-12-10 UTC. Correlation and covariance, benchmark, optimizer and joint bootstrap all used observed data. |
| Full one-year C2 | **Unmet.** A maximum of 365 eligible closed candles per asset produces at most 364 overlapping adjacent returns. Full C2 requires 365 overlapping daily returns and at least 95% eligible expected dates. |
| Empirical historical VaR and ES | Suppressed on available CoinLore coverage. 95% requires 400 and 99% requires 2,000 eligible one-day returns. |
| Additional assets / timestamped FX | Additional historical research and observed FX coverage remain unverified. A current user-entered rate is eligible only as a current valuation assumption. |
| Point-in-time backtesting | Backfill acquired for current descriptive research cannot establish prior historical knowledge or vintage availability. |
| Kraken | Genuine Phase 01 stream implementation is preserved. Scope of third-party application use and historical research remains unresolved. No Kraken data feed was enabled for Phase 02. |

## Zero-cost extension assessment

CoinLore documents a limit of 365 OHLCV observations. Paging or retention capable of supplying eligible earlier adjacent data has not been established. Kraken documents up to 720 entries from REST OHLC including an open candle, but applicable app and research rights remain unresolved. The existing Coinbase integration lacks an active approval for the required app uses. CoinGecko Demo plan access and daily history rights require endpoint and limit verification. Binance market archives are venue- and quote-specific. Stablecoin pairs cannot supply fiat USD marks by assumption and broader usage still requires review. Coin Metrics' community datasets are candidates for a per-series currency, source, timing and licensing evaluation. None of these produced an approved comparable extension in this phase. [Kraken REST OHLC](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/) · [Coinbase candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles) · [CoinGecko API plans](https://www.coingecko.com/en/api/pricing) · [Binance public data](https://github.com/binance/binance-public-data) · [Coin Metrics community data](https://github.com/coinmetrics/data)

See the [validation record](PHASE_02_VALIDATION.md) for the actual application checks and numerical outputs.

## Observed acquisition evidence

The separate local smoke check reported three successful quote acquisitions at 2026-12-10 14:56:43, 14:59:46 and 15:02:49 UTC. Provider source times were 14:56:02, 14:59:01 and 15:02:01 UTC. Both history requests returned HTTP 200 with 365/365 eligible bars, zero gaps and zero quarantined observations. BTC and ETH acquisitions completed at 15:02:51 and 15:02:56 UTC respectively. This is evidence of local REST monitoring and historical retrieval.

## Independent review follow-up

| Candidate | Evidence | Decision |
| --- | --- | --- |
| Approved CoinLore | Browser reproduced 365 eligible closed daily USD bars for both assets, and 364/365 adjacent dates in the one-year report. The fully matched 90-day research view remained available. | Full C2, 95% VaR/ES and 99% VaR/ES remain unavailable. |
| Coin Metrics free CSV archive | At pinned revision `f1a36afb962731c387bb03982758ab0103063da5`, an in-memory structural check on 2026-12-10 15:34 UTC found 5,789 positive finite BTC `PriceUSD` days and 3,942 ETH days. The intersection from 2015-08-08 through 2026-05-23 contains 3,942 observations and 3,941 adjacent pairs, with zero gaps inside that intersection. The last observed archive date precedes the current report. | The archive structurally exceeds the 366, 401 and 2,001 mark floors. Its published CC BY-NC 4.0 license is conditional on noncommercial use. The archive generator confirms Community daily asset metrics. A complete reference-price methodology, availability record, and authorization for this application's uses were not established. It remains a separate candidate dataset. |
| Kraken official OHLC | Endpoint documents a rolling maximum of 720 entries, including the current open interval. The project has no allowance for this historical research use. | Exchange-specific prices remain separate. The limit alone cannot supply 2,000 daily returns. |
| Coinbase, Binance and CoinGecko | Existing candidate review found distinct venue or aggregation bases, potential stablecoin quotes, limited plans and unresolved researched-use conditions. | The existing assessment does not support a verified, freely usable replacement. |

No Coin Metrics prices were imported, joined to CoinLore, committed, exposed through the app, or used in portfolio estimates. This due diligence counted timestamp eligibility and did not establish provider approval. [Pinned Coin Metrics archive](https://github.com/coinmetrics/data/tree/f1a36afb962731c387bb03982758ab0103063da5) · [Archive license](https://github.com/coinmetrics/data/blob/f1a36afb962731c387bb03982758ab0103063da5/LICENSE) · [Coin Metrics market-data documentation](https://docs.coinmetrics.io/market-data/market-data-overview) · [Kraken OHLC documentation](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/)
