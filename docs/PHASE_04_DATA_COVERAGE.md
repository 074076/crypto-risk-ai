# Phase 04 data coverage and permissions

| Source | Observed access and meaning | Enabled use |
| --- | --- | --- |
| Alternative.me index/API | On December 11, 2026 the Cloud proxy denied CONNECT to both the official index page and `api.alternative.me/fng/?limit=0` with 403, before an upstream response. The Streamlit adapter returned `network_denied_or_unavailable`. The published terms, upstream schema, count, gaps, latest reading and provider latency require verification from a reachable environment. | Local loopback option with explicit configuration after checking the provider's published terms. Visible adjacent attribution implemented. Default disabled. No blanket clearance for durable data storage, redistribution or external AI use. [Official API instructions](https://alternative.me/crypto/fear-and-greed-index/#api) |
| CoinLore BTC and ETH USD aggregate daily OHLCV | The real Streamlit view reported 365 eligible closed daily marks per asset on December 11, 2026. Existing local scope and attribution apply. Quoted USD volume is provider-reported aggregate volume. | Scoped local reference data. No splicing, automatic external publication or independent ETH sentiment claim. [Official CoinLore API](https://www.coinlore.com/cryptocurrency-data-api) |
| Coin Metrics Community daily archive | Official BTC and ETH CSVs were reachable. Screened `PriceUSD` history has 5,789 BTC rows from 2010-07-18 and 3,942 ETH rows from 2015-08-08, both through 2026-05-23, with no interior date gaps. Archive README states CC BY-NC 4.0. Daily timing and point-in-time revision semantics for this study have yet to be established. | Structurally useful candidate for separate local noncommercial evaluation. Archived endpoint sample ended 202 days before verification. The engine does not use it as a current or historically executable reference and does not join it to CoinLore. [Official archive and licence](https://github.com/coinmetrics/data) · [Community API](https://docs.coinmetrics.io/api) |
| Binance Vision Spot | Phase 03 separately verified scoped local noncommercial BTC/USDT and ETH/USDT charts. | Different venue, quote and basis. Excluded from Phase 04 USD reference comparisons. [Phase 03 scope](PHASE_03_DATA_COVERAGE.md) |

## C4 by cohort and horizon

All published classes, custom bands, transition, sustained, large-change, divergence and capitulation cohorts have no genuinely eligible aligned sample in the current environment. This is a source-access blocker, rather than a measured count of eligible events in the upstream dataset. No genuine cohort or inference is released.

| Calendar horizon | All registered cohorts, BTC and ETH | Maximum disjoint intervals even with 365 coincident consecutive closes |
| --- | --- | --- |
| 7 days | Unavailable. Eligible sentiment releases unverified. | 52 |
| 30 days | Unavailable. Eligible sentiment releases unverified. | 12 |
| 90 days | Unavailable. Release access and independent history insufficient. | 4 |
| 180 days | Unavailable. Release access and independent history insufficient. | 2 |

The upper bound is floor((365−1)/horizon) and precedes every sentiment, timestamp and missing-data exclusion. It does not establish actual sample eligibility. C4 requires 30 eligible events and at least 10 nonoverlapping outcomes per cohort and horizon. The application explicitly separates descriptive results from tests of the sample floors. The educational fixture exercises both results. [Validation](PHASE_04_VALIDATION.md)
