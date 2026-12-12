# Phase 07 validation

Phase 06 PR #7 merged as `1250c9609c0d22e51ca409edc3fde48876d92f9c`. Its tree is identical to independently accepted `3cc3a8e241a7970031cba41e00b2f8f24710892c`. The inherited suite passed 358 tests.

## Independent deterministic calculations

The fixtures in `tests/test_macro.py` validate January inflation's 3.2% initial publication and 3.0% subsequent vintage, actual receipt separation, value reversals, withdrawals, withheld missingness and conflicting revisions. The Fed midpoint fixture matches 4.375% to 4.125%, a 25 bp cut. The $7T, $0.8T and $0.2T proxy fixture equals $6T. Additional independent cases cover proportional and compound inflation/GDP, Fisher rates, dollar and credit compatibility, curve spreads, calendar-aware mark alignment, Pearson/Spearman, known OLS coefficients, singular regression, legislative lifecycle and exact event and benchmark windows. These cases use constructed research inputs.

## Genuine acquisition and independent checks

The production source smoke run used official files and UTC receipts on 2026-12-11. Independent CSV parsing and rational arithmetic reproduced the observations, derived growth and selected market-study results. Latest annual changes below are nominal.

| Route | Acquired UTC | Result | SHA-256 |
| --- | --- | --- | --- |
| [OMB actual fiscal receipts](https://raw.githubusercontent.com/WhiteHouse/budgetdata/2017/data/receipts.csv) | 18:05:01 | FY2015 $3,249,886,000,000, up 7.5592% from FY2014 | `85750aa2cea829b7a074cba60bed7898fc5347b6061c61dd1d25d618b2d29c1f` |
| [World Bank WDI](https://raw.githubusercontent.com/worldbank/macroanomaly/main/inst/extdata/wdi_data_long_subset.csv) | 18:05:03–08 | US +6.5899%, Japan +5.5357%, India +9.5958%, each 2023 vs 2022 | `eb87cfcda1bc45674f860d76e1b9ae6bf5cd188076babe35e15332fbc9453fd4` |
| H.R. 5376 | 18:05:10 | Four deduplicated actions | `abd47814277ac27650322c8c70fffd7b0a5ff1e079772cf970c8787adfd45513` |
| H.R. 3055 | 18:05:12 | Three actions | `ebb073a486990750305b43d15c0faae24184da42b61ffe2e70f4de41d86a61a6` |
| H.R. 5278 | 18:05:14 | One action | `631f2d30e781be43026517957cb2ad9b115cd59b6eec0376e2fa1751e32adfbd` |
| BTC `PriceUSD` | 18:05:16 | 5,789 eligible price closes | `06495ff8e643432e6948b7b4686ce44fc106217287dabdc1b38351d9ddec46c3` |
| ETH `PriceUSD` | 18:05:18 | 3,942 eligible price closes | `46b18f3df967405374b1f6ee8a3d11ee1b7a5b176ac9fb4342caf6bf8648f2cc` |
| SOL `ReferenceRateUSD` | 18:05:20 | Seven eligible price closes | `dd07271f4be3451b1b4ab7b8eb7f78e244cc40e4c45508051901cf34ee6c5948` |

Event sources and coverage are listed in the [event registry](PHASE_07_EVENT_REGISTRY.md) and [coverage log](PHASE_07_DATA_COVERAGE.md).

H.R. 5376 enactment action-date sensitivity produced the same August 18–25, 2022 UTC window for both crypto assets. BTC returned −8.1906% versus a prior-weekday mean of −0.7113%. ETH returned −9.5168% versus −0.1726%. Each had 51/52 complete nonoverlapping benchmark paths. One path touched the event or pre-period. SOL had no eligible event outcome. Recorded historical possession was not established. No causal estimate follows from these comparisons.

Thirty aligned BTC and ETH reference return pairs ending May 24, 2026 gave Pearson 0.908456, Spearman 0.917686 and ETH-on-BTC slope 1.057373. Zero selected intervals were missing. No genuine traditional-market predictor was admitted.

## Application and engineering checks

Chromium rendered the actual OMB chart and GPO BTC market reaction at desktop width 1,440 and mobile width 390 CSS pixels. Desktop verified the WDI series and its 18/19 calendar points. The mobile chart fit the viewport, and revoking and re-enabling local permission removed the loaded timeline. Verification exercised the real Streamlit entry point.

The local suite ran 379 tests including the 358 inherited tests. The CI-equivalent Ruff code checks passed, and the locked dependency audit reported no known vulnerabilities. The dependency lock, product vision and earlier financial engines remain untouched.

## Founder-supplied Treasury and ECB archive validation

On December 12, 2026 at 04:56:56 UTC, the production import path admitted all five attached files, preserving their supplied bytes and recording actual local receipts and SHA-256 digests. Publisher origin is user-attested. These snapshots support local retrospective description. Actual historical publication timestamps and original release vintages were absent, so the recorded and reconstructed public views withheld the series.

| Series | First and last eligible observations | Eligible rows | Blank rows | Last supplied value |
| --- | --- | ---: | ---: | ---: |
| [DGS3MO](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO) | 1981-09-01 to 2026-12-10 | 11,318 | 495 | 4.36% |
| [DGS2](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2) | 1976-06-01 to 2026-12-10 | 12,628 | 555 | 4.78% |
| [DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10) | 1962-01-02 to 2026-12-10 | 16,220 | 723 | 4.93% |
| [DFII10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10) | 2003-01-02 to 2026-12-10 | 5,989 | 257 | 2.80% |
| [ECB_DFR](https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV?format=csvdata) | 1999-01-01 to 2026-09-16 | 69 | 0 | 2.50% |

The FRED files contained no duplicate dates. Blank rows stayed unavailable. Independent exact decimal subtraction matched the app’s 10Y–2Y spread of **+15 bp** and 10Y–3M spread of **+57 bp** on December 10. The respective histories shared 12,628 and 11,318 eligible dates. The 10Y nominal–real difference was **+213 bp** from the same date, independently calculated over an overlap of 5,989 dates. That difference is a market-based measure of inflation compensation, including premia, and is distinct from observed CPI inflation.

The ECB file arrived as `data.csv`. Its key `FM.B.U2.EUR.4F.KR.DFR.LEV`, dimensions and unscaled percentage units were verified on every row. It records effective change dates. The chart shows the 69 supplied entries as points and does not treat the intervening calendar as missing observations. The last change in the supplied snapshot does not establish the current live ECB rate.

| Attached file | SHA-256 |
| --- | --- |
| `DGS3MO.csv` | `8dbf3d3e002bf5fe1c33b7aeb2130ac8cd6e9a4bcb75b76fbae0bd81760608f8` |
| `DGS2.csv` | `01cdeddfa56a61f7853c02ad9d6ce2b33fb86536b65dc2027cfe264babba7983` |
| `DGS10.csv` | `0df617f5e294491e0570275225e84ae67447dae5661ea7b314b04875ba85b2b7` |
| `DFII10.csv` | `29e4e3690bd78118e9736aaa1e91f02304d469468aab9290b17a6d6c9481cc52` |
| `data.csv` | `3b8163aa7331ea6fc41fbf8dbb9833de64b40f6cec4977efbb9bac834b7946af` |
