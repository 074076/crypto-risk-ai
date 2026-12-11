# Phase 05 genuine archive validation

The founder supplied six original Binance Vision ZIPs and their companion files after accessing the source in Safari. The production importer admitted all six for attributed local noncommercial research. This records user-attested historical provenance and independently recomputed SHA-256 matches against the supplied companions. The application did not fetch those companions independently. Exact historical publication and possession remain unverified. The archive payloads and companions stay out of Git and default CI. [Official public data format](https://github.com/binance/binance-public-data) · [Applicable licence](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## Source, identity and coverage

| Instrument and feed | Eligible / expected | Original order | ZIP SHA-256 | Actual validation import on 2026-12-11 UTC |
| --- | ---: | --- | --- | --- |
| [BTC settled funding](https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip) | 90 / 90 | Sorted | `984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2` | 14:58:08.671138 |
| [BTC OI and positioning](https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-11-30.zip) | 288 / 288 | Unsorted | `fdea264d2c2165cbcad466a28c44afb5408d152913c05dca0c2d5e70efa616e4` | 14:58:08.673544 |
| [BTC daily futures candles](https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-11.zip) | 30 / 30 | Sorted | `b439b8e7c55002dfcf0f7a30073bffa8253aef6ec6f8cabe97e1471b4252e1f9` | 14:58:08.698840 |
| [ETH settled funding](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2026-11.zip) | 90 / 90 | Sorted | `6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd` | 14:58:08.702356 |
| [ETH OI and positioning](https://data.binance.vision/data/futures/um/daily/metrics/ETHUSDT/ETHUSDT-metrics-2026-11-30.zip) | 288 / 288 | Unsorted | `812038d7d27e2baed11fdee2cbec8d2b852b6cfac5985eb1cb0b084df106db72` | 14:58:08.703856 |
| [ETH daily futures candles](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1d/ETHUSDT-1d-2026-11.zip) | 30 / 30 | Sorted | `f1bef161a8a7bdbdea0144299bb6a4f7dd9b3dc4682a1472586910e9e2b5ed0c` | 14:58:08.725897 |

Independent CSV reads reproduced all six complete grids with zero duplicate timestamps and zero missing grid records. Each ZIP contains the single expected CSV member. Each row in the positioning files identifies its market and contains all six measures. Funding and candle identity relies on the expected archive and member, matching companion and attestation. The importer sorted both unsorted positioning files. It accepts funding epoch milliseconds and preserves original subsecond values, retains exact positioning UTC measurement times and keeps the candle's inclusive last millisecond alongside the exclusive close boundary used for joins.

The fixed instruments are BTCUSDT and ETHUSDT linear USDⓈ-M perpetuals with USDT quote and settlement. OI quantity is admitted in native BTC or ETH and reported OI notional in USDT. No guessed lot multiplier or stablecoin-to-fiat conversion is used. The archive field headers and instrument symbols match the published source format. Binance's Exchange Information documentation was reachable, while the live `exchangeInfo` endpoint was blocked by Cloud before an upstream response. Historical changes in contract specifications and current multipliers were not independently established. [Exchange Information contract](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information) · [OI statistics fields](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics)

## Independent Decimal checks

The reference read the ZIP members independently of the importer, sorted each raw time series, constructed each expected grid and calculated rates, ratios and turnover in Decimal arithmetic. The importer reproduced all raw values for the funding, positioning and ratio series. Engine comparisons used unrounded Decimal results. Display values below are rounded where indicated by their precision.

| Metric | BTC | ETH |
| --- | ---: | ---: |
| Nov 30 16:00 UTC eight-hour settled funding | +0.003966% | +0.004294% |
| November sum of settled rates | +0.497691% | +0.276132% |
| Last settlement percentile versus 89 earlier settlements, midrank | 33.707865% | 56.179775% |
| Positive / negative / zero settlements | 83 / 7 / 0 | 67 / 23 / 0 |
| Longest positive / negative streak, events | 44 / 2 | 11 / 3 |
| Final positive streak, events | 24 | 9 |
| Nov 30 23:55 UTC OI in native base units | 106,050.546 BTC | 2,445,811.484 ETH |
| Last five-minute OI quantity change | −111.004 BTC (−0.104561%) | −143.473 ETH (−0.005866%) |
| 23:55 UTC reported OI notional | 6,323,380,460.850600 USDT | 4,072,034,766.152735 USDT |
| Last five-minute OI notional change | −16,481,143.599400 USDT (−0.259961%) | −5,641,202.211535 USDT (−0.138344%) |
| Last market account / top account / top position / taker ratio | 3.41069703 / 4.00025695 / 2.09687600 / 0.41989700 | 2.68508034 / 4.37545502 / 1.92523300 / 0.69951500 |
| Last futures daily turnover (close boundary Dec 1 UTC) | 13,812,645,749.95220 USDT | 7,429,438,229.96686 USDT |
| Last futures taker buy / sell | 6,793,633,358.69560 / 7,019,012,391.25660 USDT | 3,737,611,813.70751 / 3,691,826,416.25935 USDT |
| Last futures signed taker imbalance | −1.631686% | +0.616270% |
| November futures quote CVD | −3,568,078,147.15026 USDT | −2,422,366,961.15090 USDT |

Reference funding uses the sum and same-interval midrank, with streaks broken on a sign change. Funding sums are rate accumulation rather than realized account payments. Independent OI change uses the last two consecutive measurements, with the prior as the proportional-change denominator. Quote taker sell is total minus buy. Imbalance is signed quote turnover divided by total, and CVD sums that signed value from the first November bar. Provider account, position and taker ratios use distinct populations and denominators. They do not identify beneficial owners. [Top-trader account definition](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Top-Long-Short-Account-Ratio) · [Top-trader position definition](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Top-Trader-Long-Short-Ratio) · [Market account definition](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Long-Short-Ratio)

## Genuine integrated evidence

The session collection admitted all six archives and both direct Spot samples at once. Spot returned 30/30 daily closes per asset, November 12 through December 11, yielding 20 common futures and Spot closing timestamps. The first common close has no preceding eligible Spot observation for a paired return. Direct Spot snapshot receipts were 14:58:09.753588 UTC for BTC (SHA-256 `295d45d1e82eed3ab6030b6d70189402e3a5ac4f201b5e75f01f3d4d43f7551d`) and 14:58:12.977211 UTC for ETH (SHA-256 `a71115b1c23ed590e7fe062052b57d221723c189399db6cfe237a1c8247fea76`). The fixed Spot endpoint used `interval=1d` and `limit=31`, with the forming candle excluded. Comparisons stayed within the same asset, venue, USDT quote and closing boundary. [Direct Spot source](https://data-api.binance.vision/api/v3/klines)

| Window and assessment | BTC | ETH |
| --- | --- | --- |
| Nov 30 00:00 UTC derivatives-heavy rising activity | Mixed. Futures return +1.0834% and turnover 9.2186× Spot supported the rule. Futures taker imbalance +0.9357% was below its +10% threshold. | Mixed. Futures return +0.5393% and turnover 15.8210× Spot supported the rule. Futures taker imbalance −1.4646% contradicted it. |
| Nov 30 00:00 UTC daily funding and aligned futures close premium | +0.017573% settled-rate sum and −0.048856% premium. Daily OI change unavailable. | +0.012964% settled-rate sum and −0.040454% premium. Daily OI change unavailable. |
| Nov 30 08:00–16:00 UTC native funding window with OI endpoints | +0.003966% settled, +0.011898% simple daily reference, +0.972210% quantity and −0.357037% reported notional. Premium unavailable at this interval. | +0.004294% settled, +0.012882% simple daily reference, +1.875645% quantity and +0.046601% reported notional. Premium unavailable at this interval. |

The daily turnover ratios matched independent futures turnover divided by Spot turnover. Premium used aligned last futures and Spot closes, with no mark or fair-value inference. Each derivatives-heavy assessment retained six distinct underlying revisions. Ratios preserved both imported and direct witnesses. Asset selection returned only the selected asset's rows. The native funding and OI comparison joined two exact positioning endpoints with the settlement for that instrument. The decision-time view frozen at the original November observation emitted no features from December-acquired inputs. These results are revised historical descriptions.

Price rules now use independent return features. Spot-heavy and shrinking Spot activity use Spot closes. Derivatives-heavy, squeeze and price/OI hypotheses use the derivative instrument's closes. Missing returns stay unavailable. Adversarial fixtures reverse the two price directions to verify that neither rule silently substitutes the other series. Features preserve original timestamps and measured versus locally available times under `participation-v3`. The study does not establish participant identity, causal leadership or predictive accuracy. [Permanent BTC, ETH and SOL validation gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md)

## Coverage remaining

The supplied five-minute day ends at 23:55 UTC. It contains neither the November 29 00:00 UTC nor December 1 00:00 UTC boundary needed for adjacent daily OI changes. Compatible contemporaneous marks are also needed to decompose valuation. The importer and evidence panel suppress these results. CFTC JSON was absent from this delivery. There is therefore no genuine CFTC reconciliation, verified publication clock or contract multiplier here. ETF flows, corporate treasury positions, complete liquidations and actual leverage distributions remain unavailable. [Exact adjacent archives, checksum links and CFTC export](PHASE_05_RUNBOOK.md#additional-inputs-for-daily-oi-and-cftc)

## Engineering and inherited smoke checks

The locked local suite passed 302 tests, preserving the 296 reviewed tests and adding six cases. Ruff linting, formatting, the hash-locked dependency audit and Git diff checks passed. The dependency audit reported no known vulnerabilities. New cases use independent synthetic fixtures for observed-format CSV headers, out-of-order metrics, exact source milliseconds, checksum mismatch and opposing Spot and futures returns. Raw archives are excluded from CI and the repository.

Browser smoke checks exercised the genuine CoinLore response, Phase 02 separate ledger preview and isolated session, Phase 03 chart with 365 of 365 closed daily candles, and Phase 04 founder-supplied history with 3,232 observations and user-attested provenance. This Phase 05 scope maintains zero mandatory subscription cost.

Chromium desktop verified the BTC funding, OI, positioning ratio and futures turnover charts. The browser rejected a deliberately wrong funding checksum before accepting the supplied companion. The genuine November 30 comparison rendered the archived origin and mixed derivatives-heavy evidence alongside the 9.22× turnover ratio. Release status and completed browser checks are recorded on the draft PR. [PR #6](https://github.com/074076/crypto-risk-ai/pull/6)
