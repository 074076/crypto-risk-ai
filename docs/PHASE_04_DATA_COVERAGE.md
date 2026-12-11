# Phase 04 data coverage and permissions

| Source | Applicable use | Verified technical evidence and status |
| --- | --- | --- |
| Alternative.me Fear & Greed Index | The independent reviewer inspected official rules permitting free public and attributed commercial API use. Attribution must appear next to the display and the application must avoid impersonating the provider. Full history uses `limit=0`. The API documents JSON and CSV. The index is Bitcoin-oriented. | The current Cloud allowlist omits `api.alternative.me`. The app supports its fixed direct JSON route and a user-supplied official JSON import with separate provenance. The checks below produced no upstream response. [Official API terms](https://alternative.me/crypto/fear-and-greed-index/#api) |
| CoinLore BTC and ETH aggregate daily USD marks | Existing scoped local use and attribution. Each asset uses the Phase 03-approved daily aggregated fiat-USD reference identity. | Prior verified and this review workspace data preserve separate BTC and ETH marks. Every observed study also checks Phase 03's 365 daily closes and 95% structural coverage at the requested cutoff. The common path requires exact daily closes. [Official CoinLore API](https://www.coinlore.com/cryptocurrency-data-api) |
| Coin Metrics Community daily archive | The official repository applies CC BY-NC 4.0 to these data. An attributed bounded noncommercial archival route is a candidate. Commercial or current-feed claims are outside the available evidence. | Official BTC and ETH CSVs verified. The source methodology and clock gate below still blocks study integration. [Official archive and licence](https://github.com/coinmetrics/data/tree/f1a36afb962731c387bb03982758ab0103063da5) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) |
| Binance Vision Spot | Separate scoped Phase 03 use on noncommercial BTC/USDT and ETH/USDT venue charts. | Venue prices and quote currencies differ from Phase 04 USD references. [Phase 03 scope](PHASE_03_DATA_COVERAGE.md) |

## Alternative.me connectivity

On December 11, 2026, current Cloud Runtime status showed an enforced restricted policy with the API hostname absent. Using the original proxy and TLS trust, curl returned CONNECT 403 and origin HTTP code `000` for `/fng/`, `/fng/?limit=1`, `/fng/?limit=0` and `/fng/?limit=0&format=json`. The documentation host had the same Cloud denial. This happened before an upstream response. The independent review establishes published permission, while the probe establishes a Cloud access blocker. The scoped access request was for `api.alternative.me` only.

A user-supplied official response uses the same schema, size, class, duplicate and conflict validation as a direct response. The upload is marked historical and user-attested, with a local acquisition timestamp and content fingerprint. Import cannot validate a direct live feed, historical receipt, source authenticity or current sentiment. This review recorded no genuine provider response or supplied archive.

## Longer historical USD archive

The official Coin Metrics Community archive generation script retrieves the Community API asset-metric timeseries and writes only the date portion of each point's timestamp. The verified `PriceUSD` data are distinct from the separately named `ReferenceRateUSD` column. The latter contains seven dates in the inspected files, from May 18 through May 24, 2026. The archive alone does not establish the exact daily sampling boundary, publication latency or reference methodology for `PriceUSD`. The provider's documentation and Community API hosts returned Cloud CONNECT 403. The CSVs also carry no historical vintage or revision receipt. An archival release remains withheld until the reference methodology and an appropriate dated-mark alignment can be established. Historical freshness is reported as context. No history is combined with CoinLore. [Generator source](https://github.com/coinmetrics/data/blob/f1a36afb962731c387bb03982758ab0103063da5/scripts/generate.js#L117-L127)

| Sample | First date | Last date | Eligible-format dates | Interior missing dates |
| --- | --- | --- | ---: | ---: |
| BTC `PriceUSD` | 2010-07-18 | 2026-05-23 | 5,789 | 0 |
| ETH `PriceUSD` | 2015-08-08 | 2026-05-23 | 3,942 | 0 |
| Common `PriceUSD` calendar | 2015-08-08 | 2026-05-23 | 3,942 | 0 |

The last PriceUSD row was 202 days before the December 11, 2026 acquisition. Verified hashes begin `06495ff8e643432e` for BTC and `46b18f3df9674053` for ETH. [BTC archive](https://raw.githubusercontent.com/coinmetrics/data/f1a36afb962731c387bb03982758ab0103063da5/csv/btc.csv) · [ETH archive](https://raw.githubusercontent.com/coinmetrics/data/f1a36afb962731c387bb03982758ab0103063da5/csv/eth.csv)

## C4 by cohort and horizon

All 13 registered published-class, custom, transition, sustained, large-change, divergence and capitulation cohorts have the following status for **both BTC and ETH**. Counts below for the archive are calendar capacities, conditional on treating each date as a mark. They do not count eligible sentiment events.

| Horizon | Genuine observed cohorts | Maximum disjoint CoinLore paths on 365 common dates | Coin Metrics structural paths / maximum disjoint paths |
| --- | --- | ---: | ---: |
| 7 days | Unavailable pending eligible sentiment acquisition | 52 | 3,935 / 563 |
| 30 days | Unavailable pending eligible sentiment acquisition | 12 | 3,912 / 131 |
| 90 days | Unavailable. Sentiment access and disjoint CoinLore capacity | 4 | 3,852 / 43 |
| 180 days | Unavailable. Sentiment access and disjoint CoinLore capacity | 2 | 3,762 / 21 |

Structural full paths are (N-h). Disjoint capacity is `floor((N−1)/h)` on a contiguous calendar, before any source, release or cohort restriction. C4 needs 30 eligible events and an initial floor of 10 nonoverlapping outcomes. Mathematical fixtures exercise the gates. Genuine descriptive and inferential cohort results remain unavailable. [Validation](PHASE_04_VALIDATION.md)
