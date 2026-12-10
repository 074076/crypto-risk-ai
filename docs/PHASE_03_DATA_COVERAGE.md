# Phase 03 data coverage and permissions

Verified predecessor `3c8759555d7432ce34d8d447227592135834c3e3`. The repository owner deliberately marked Phase 02 PR #3 ready and merged the reviewed revision. The Phase 03 implementation treats that action and the renewed instruction to implement Phase 03 as approval to use the merged base. This action does not change provider rights or the Phase 02 C2 result.

| Asset | Interval and basis | Coverage and capability | Use status |
| --- | --- | --- | --- |
| BTC, ETH | 1 day, CoinLore aggregate reference in fiat USD | 365/365 closed bars per asset in observed browser verification. Supported price indicators subject to warm-up, and reported-USD OBV and relative volume. | Attributed local retrospective research. |
| BTC, ETH | 1 week, Monday UTC, derived from the same daily series | Only complete daily constituent sets are considered. Require 52 complete eligible weeks and the full daily gate. A 365-day input with partial edge weeks can yield only 51 complete weeks. | Available only when the derived grid passes the weekly subgate. |
| BTC, ETH | 4 hours | 90-day gate requires 540 expected bars and at least 513 eligible bars. No approved intraday series. | Unavailable. |
| BTC, ETH | 1 hour | 90-day gate requires 2,160 expected bars and at least 2,052 eligible bars. No approved intraday series. | Unavailable. |
| BTC, ETH | 15 minutes | 90-day gate requires 8,640 expected bars and at least 8,208 eligible bars. No approved intraday series. | Unavailable. |
| BTC, ETH | Trade-level USD with base quantity | No eligible trade feed. CoinLore reported USD candle volume supports its own OBV variant and relative volume. | Exact VWAP, bar VWAP and true volume profile unavailable in the workspace. |
| Additional assets and one-minute bars | All | No additional approved and verified instrument/interval contracts. | Unavailable. |

## Free-source investigation

- CoinLore's current documentation grants free attributed API use for research and documents up to 365 daily USD OHLCV bars. The separate history route returns price points for the latest 24 hours, with 30-minute or hourly intervals. Those points lack the OHLCV or historical duration needed for intraday C3. [CoinLore API](https://www.coinlore.com/cryptocurrency-data-api) · [CoinLore terms](https://www.coinlore.com/terms-of-use)
- Kraken documents at most 720 recent observations including the current incomplete entry. That cannot reach 90 days at 15 minutes or one hour. Four-hour coverage is structurally possible under that cap. Kraken's approved local ticker evaluation does not license the intended historical research or trade-profile uses. [Kraken OHLC](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/) · [Project provider permission matrix](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix)
- Coinbase Exchange documents historical candle requests capped at 300 buckets per request. Paging and a venue-specific USD series would require source approval plus actual gap, calendar and acquisition verification. The configured adapter stays unchanged. [Coinbase Exchange candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles)
- Binance public archives are organized by venue instrument and resolution. USD-stablecoin pairs and exchange bases cannot extend CoinLore's fiat-USD reference series. Coin Metrics' earlier candidate was daily reference data and subject to noncommercial conditions. The phase enables neither as an intraday source. [Binance public data](https://github.com/binance/binance-public-data) · [Coin Metrics assessment](PHASE_02_DATA_COVERAGE.md#independent-review-follow-up)

The daily subgate and the full C3 gate are tracked separately. Full C3 is unmet because approved intraday coverage and trade-level volume research are unavailable. No provider data are exported or persisted by this workspace. Public deployment, wider redistribution, and vendor-specific uses remain independently gated.
