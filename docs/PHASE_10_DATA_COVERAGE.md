# Phase 10 evidence coverage

| Instrument | Admitted history | Seven-day complete experiment rows | Independently spaced held-out outcomes |
| --- | --- | ---: | ---: |
| Coin Metrics BTC/USD reference | 5,789 closes, 2010-07-19 to 2026-05-24 UTC | 3,789 / 3,797 requested dates since 2016-01-01 | 124 |
| Coin Metrics ETH/USD reference | 3,942 closes, 2015-08-09 to 2026-05-24 UTC | 3,789 / 3,797 requested dates since 2016-01-01 | 124 |
| Binance Vision SOL/USDT daily spot | 2,314 closes, 2020-08-12 to 2026-12-12 UTC | 2,276 / 2,314 observed venue dates | 57 |
| Coin Metrics SOL/USD reference | 7 eligible closes from 2026-05-19 to 2026-05-25 UTC | Withheld | 0 |

The SOL/USDT venue path is independently admitted. No stablecoin parity, USD equivalence, converted benchmark or stitched history is assumed. Its first eligible close is market-price evidence and does not establish the complete original listing/delisting or action record. SEC, GDELT and other official publication history remain separate data requests. Eligible close paths for feature fitting do not establish actionable public availability at historical decision-time, or spread/depth and execution simulation capacity.

For the final seven-day cohort, BTC and ETH had 2,183 training rows and 104 nonoverlapping calibration candidates, and SOL had 1,564 and 43 under its separate protocol. BTC/ETH had eight censored horizon rows and no missing paths in their declared spans. SOL had 30 initial warm-up omissions and eight censored rows. Horizons 1, 3, 7 and 14 days ran through the fixed protocol. The 30- and 90-day folds had fewer than 20 independent outcomes and were withheld on all three. None of these retrospective experiments qualifies for release.

Remediation verified 2,314 SOL/USDT daily OHLCV observations and 2,276 complete seven-day SOL feature/outcome rows. Matched counts for each feature family, older BTC/ETH price cutoffs and current derivative/vintage gaps are recorded in the [ablation evidence](PHASE_10_FEATURE_ABLATION.md) and [data acquisition gap report](PHASE_10_DATA_ACQUISITION_UTILITY.md).
