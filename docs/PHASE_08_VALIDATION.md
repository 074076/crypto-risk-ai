# Phase 08 cumulative validation

PR #8 merged at `ca366950c5a4c2ee5bbd64939389d82a6a625c59` with a tree identical to approved `7a486bb3a589b8ae3ae8f4a6090daa59c633b100`. The inherited suite passed **389** tests. Product vision, dependency lock and predictive-validation requirements are unchanged.

## Source verification

| Observed source | Publication or observation | Actual local receipt UTC | SHA-256 |
| --- | --- | --- | --- |
| [Terra Classic v0.5.19](https://api.github.com/repos/terra-money/classic-core/releases/tags/v0.5.19) | 2022-05-12 16:55:14 UTC, staking power restriction | 2026-12-12 05:54:21.126209 | `f49b029c208f37672696cf0ef6df32a4171170e97fbb6f94b697ca4b8d18aa61` |
| [Terra Classic v0.5.20](https://api.github.com/repos/terra-money/classic-core/releases/tags/v0.5.20) | 2022-05-13 07:05:59 UTC, swap restrictions and three channel closures | 2026-12-12 05:54:21.566219 | `5f72924333850c5856cdfab2e665935241057549cbebb04a3137fe60fae829a2` |
| [GPO H.R. 2471](https://raw.githubusercontent.com/usgpo/bill-status/main/samples/formatChange/future/BILLSTATUS-117hr2471.xml) | 2022-03-15 law action. Date-only boundary 2022-03-16 04:00 UTC. Later fiscal context. | 2026-12-12 05:54:01.237768 | `ab11fb000e6ade0b654a1489353fa9687b1056a93d6ed4e69e36326781bbfbb1` |
| [BTC](https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv) | 5,789 eligible USD daily closes, 2010-07-19 through 2026-05-24 | 2026-12-12 06:03:59.093243 | `06495ff8e643432e6948b7b4686ce44fc106217287dabdc1b38351d9ddec46c3` |
| [ETH](https://raw.githubusercontent.com/coinmetrics/data/master/csv/eth.csv) | 3,942 eligible closes, 2015-08-09 through 2026-05-24 | 2026-12-12 06:04:03.033040 | `46b18f3df967405374b1f6ee8a3d11ee1b7a5b176ac9fb4342caf6bf8648f2cc` |
| [SOL](https://raw.githubusercontent.com/coinmetrics/data/master/csv/sol.csv) | Seven eligible closes, 2026-05-19 through 2026-05-25 | 2026-12-12 06:04:06.152311 | `dd07271f4be3451b1b4ab7b8eb7f78e244cc40e4c45508051901cf34ee6c5948` |
| [USDC Ethereum](https://raw.githubusercontent.com/coinmetrics/data/master/csv/usdc_eth.csv) | Eight eligible observation days March 10–17, 2023. Minimum 0.970647824663939 USD on March 11. | 2026-12-12 06:04:08.746102 | `e08a8607cd78e4b5fbf17c0ee2f3cd4be2f55f3722da092d54fb1647508a34ce` |

Both Terra JSON files passed exact release identity checks. GPO’s official XML matched the bill and law action. Terra’s release documents closures involving Osmosis, Crescent and Juno without financial exposure amounts. USDC’s independently checked daily reference low was **2.9352% below one USD**. The daily reference does not establish an intraday venue low or reserve impairment.

## Independent observed price research

The [registry](PHASE_08_CRISIS_REGISTRY.md) records every exact window. Independent rational arithmetic from matching archived raw bytes reproduced the returns, maximum drawdowns, benchmark returns and first peak recovery when observed. Prior and post volatility use 14 daily returns. The BTC and ETH COVID rows are contemporaneous context only. All rows had the full required close path. Comparisons are descriptive and windows can share confounding events.

| Case | Asset | Closes | Event return | Drawdown | Peak → trough | Recovery or last monitored date | Days after trough | Prior-window return | Volatility before → after |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: | --- |
| covid | BTC | 34 | -42.8113% | 51.3569% | 2020-02-19 → 2020-03-13 | 2020-06-02 | 81 | 9.8920% | 54.982% → 89.997% |
| mt-gox | BTC | 29 | -12.5537% | 30.1036% | 2014-02-07 → 2014-02-26 | Censored at 2015-03-07 | 374 | -4.4129% | 66.129% → 42.464% |
| crypto-2018 | BTC | 343 | -81.2966% | 81.2966% | 2018-01-07 → 2018-12-15 | Censored at 2019-12-15 | 365 | 1741.9689% | 136.220% → 103.312% |
| china | BTC | 18 | 0.8479% | 15.9271% | 2021-09-19 → 2021-09-22 | 2021-10-05 | 13 | -1.5959% | 73.646% → 60.839% |
| terra | BTC | 15 | -17.1063% | 21.1791% | 2022-05-06 → 2022-05-19 | Censored at 2023-05-20 | 366 | -4.2367% | 67.168% → 66.848% |
| celsius | BTC | 35 | -32.9590% | 36.7564% | 2022-06-10 → 2022-06-19 | 2023-04-12 | 297 | -17.1869% | 66.160% → 69.259% |
| three-arrows | BTC | 26 | -19.3023% | 29.1328% | 2022-06-13 → 2022-06-19 | 2023-03-18 | 272 | -6.8250% | 72.590% → 62.752% |
| ftx | BTC | 20 | -20.6851% | 25.9600% | 2022-11-06 → 2022-11-10 | 2023-01-21 | 72 | 6.9633% | 34.543% → 36.533% |
| svb | BTC | 9 | 10.0798% | 8.7228% | 2023-03-08 → 2023-03-11 | 2023-03-14 | 3 | -4.7888% | 32.997% → 69.366% |
| usdc | BTC | 8 | 23.0637% | 1.4503% | 2023-03-15 → 2023-03-16 | 2023-03-17 | 1 | -8.0865% | 43.935% → 69.924% |
| covid | ETH | 34 | -56.8205% | 61.0924% | 2020-02-19 → 2020-03-13 | 2020-07-26 | 135 | 60.7490% | 93.628% → 76.815% |
| crypto-2018 | ETH | 343 | -91.7422% | 93.9799% | 2018-01-14 → 2018-12-15 | Censored at 2019-12-15 | 365 | 8973.8765% | 102.706% → 172.517% |
| china | ETH | 18 | -4.1282% | 23.0364% | 2021-09-17 → 2021-09-22 | 2021-10-07 | 15 | 11.1468% | 93.124% → 45.917% |
| terra | ETH | 15 | -26.5875% | 30.0596% | 2022-05-06 → 2022-05-19 | Censored at 2023-05-20 | 366 | -4.6052% | 72.852% → 87.338% |
| celsius | ETH | 35 | -37.8957% | 44.4494% | 2022-06-10 → 2022-06-19 | 2022-08-11 | 53 | -34.6655% | 78.414% → 132.254% |
| three-arrows | ETH | 26 | -14.5532% | 31.5022% | 2022-06-13 → 2022-06-19 | 2022-07-19 | 30 | -26.9189% | 89.782% → 121.309% |
| ftx | ETH | 20 | -27.8824% | 33.5468% | 2022-11-05 → 2022-11-10 | 2023-01-21 | 72 | 21.3628% | 69.040% → 58.601% |
| svb | ETH | 9 | 6.1156% | 8.0690% | 2023-03-08 → 2023-03-11 | 2023-03-13 | 2 | -4.4522% | 38.446% → 66.400% |
| usdc | ETH | 8 | 16.7463% | 3.0149% | 2023-03-15 → 2023-03-16 | 2023-03-18 | 2 | -7.6716% | 48.735% → 66.403% |

The selected European sovereign debt window missed 109 BTC closes, older traditional windows started before BTC eligibility, and ETH did not exist during Mt. Gox. No SOL case contained a complete price path. No terminal value, migrated-token continuation, traditional benchmark price or counterparty amount was imputed.

## Independent stress fixtures

| Fixture | Expected and observed |
| --- | --- |
| 100, 120, 60, 90, 120 | 50% drawdown, recovery at 120, required gain 100% |
| 90% drawdown and permanent 100% loss | 900% recovery gain and no finite gain respectively |
| $100k frozen portfolio, BTC/ETH/SOL shocks −20/−30/−40% | $8k, $9k and $8k losses. $10k cash unchanged. $75k ending value, $25k loss and 25% drawdown |
| 20,000 units, $1 to $0.85 | $17k ending value and $3k loss |
| $20k exchange claim at 30% assumed recovery | $6k recoverable and $14k economic loss |
| Sequential 20% percentage losses | 36% compounded market loss before custody and execution |
| $100k bond, modified duration 5 and +100 bp | $5,000 possible price loss before convexity |
| Equal weights, 20% annual volatility per asset | 14.142% at zero correlation and 20% at perfect positive correlation |
| Hypothetical cyclic credit portfolio | $14k and $3k edge impairments in two waves. No edge charged twice. |

## Cumulative audit

| Phase | Preservation review | Unresolved prior limit |
| --- | --- | --- |
| 00 | Vision hash, requirement/phase graph, documentation links, provider policy and planning fixtures verified | Existing release gates preserved |
| 01 | Local CoinLore application response verified | Approved scoped data use only |
| 02 | Ledger and marks, NAV, FX and cash, research gates and private session isolation | Full C2 historical FX and tail coverage |
| 03 | Eligible daily close chart rendered | Price-only research cannot supply genuine intraday or OHLC volatility |
| 04 | Founder sentiment historic import rendered | Genuine cohort and inference limits |
| 05 | Archive marks and connected evidence exercised. Unaligned combinations withhold the calculation. | Venue and participation coverage remain limited |
| 06 | Genuine BTC calendar and benchmark, SOL unavailable intervals, responsive client and revocation exercised | Sparse SOL and token network data |
| 07 | Approved merge verified and exact FRED features reconstructed under original clocks | Latest-revised snapshots cannot prove release-time knowledge |
| 08 | Source integrity, complete price windows, exact private stress and browser workflows | Primary-document admission, traditional data, predictive coverage and observed counterparties still scoped |

Phase 08 corrected a cross-workspace integration weakness where Streamlit’s widget lifecycle would remove the observable macro/on-chain permission flag during navigation. The scoped authorization now stays in its local session until explicit revocation. Existing permission and provenance requirements still apply. The external source probes distinguish Cloud CONNECT denials from actual publisher denials.

The additional tests cover chronology and cutoffs, source identity, revision and withdrawal, asset existence, separated token identities, exact price paths, recovery and censoring, terminal fixtures, benchmark, FX gaps, shock arithmetic, signed linear exposure, invalid correlation, cyclic credit and reconstructed evidence.

## Application evidence

The desktop and 390 CSS pixel Chromium runs showed the Terra primary timeline, actual BTC close path and **21.18%** trough drawdown, the hypothesized $75,000 ending portfolio and $25,000 loss, and cleared archive selection when permission was revoked. Desktop recorded-acquisition mode withheld the backfilled path. A real application session test reconstructed fresh founder-attested Phase 07 GDP and liquidity inputs through the Crisis Lab. The weekly liquidity proxy increased $127.569B and contradicted liquidity stress; quarterly real GDP rose 1.0537% and supported macro recovery context. The USDC price witness was stale at the December 2026 cutoff. Historical comparisons remained unavailable because there were no eligible archived receipts on the selected 2022 date. These states do not constitute crisis forecasts.

Final handoff verification identified and corrected an initial opt-in edge case. A valuation frozen in Portfolio remains private when the Crisis Laboratory first opens. It becomes usable after the explicit local opt-in and is then cleared on revocation or when the Portfolio session is cleared. The regression exercises an isolated second session and re-enabling permission after revocation.
