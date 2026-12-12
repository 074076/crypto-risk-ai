# Genuine Phase 10 validation and eligibility

The branch starts from merged Phase 09 PR #11, commit `4786738dbc93ba3b85b0f98273ffc19d367b600e`. The approved Phase 09 tree matched, and the inherited suite reproduced all 444 tests.

## Seven-day observed comparison

Experiments use net-positive reference outcomes with 20 basis points per side. The forecast coverage below reflects the fixed abstention rule, while accuracy and Brier use all eligible held-out outcomes to fairly compare offline classification.

| Asset scope | Selection winner | Held-out outcomes | Accuracy | Balanced accuracy | Brier | Prevalence baseline Brier | Selective signal coverage |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BTC/USD reference | Momentum-conditioned | 124 | 49.19% | 50.00% | 0.252894 | 0.252619 | 0% |
| ETH/USD reference | Historical prevalence | 124 | 45.97% | 50.00% | 0.255289 | 0.255289 | 0% |
| SOL/USDT venue | Moving-average-conditioned | 57 | 61.40% | 58.33% | 0.246652 | 0.250473 | 0% |

BTC fractions favored no release and its selected model was slightly worse than prevalence on Brier. ETH's baseline won selection. A retrospective SOL prevalence improvement does not establish executable economic value. On that sample, always-down accuracy was 68.42%, illustrating that class imbalance matters. All three selected models abstained on every seven-day outcome at the configured confidence and domain thresholds. Zero coverage implies undefined selective accuracy. No returns were attributed to a selected strategy without a signal.

The paired descriptive 90% circular block ranges for selected-minus-prevalence Brier difference were BTC [−0.002425, +0.002908], ETH [0, 0], SOL [−0.006910, −0.000718]. Blocks have four adjacent nonoverlapping outcomes, with 500 resamples and seed 10. This diagnostic was added for validation and is not a preregistered significance claim. It does not account for the full multiple-model/horizon search or establish profitability. The laboratory displays all model results, confusion matrices, Brier and log loss, reliability bins with counts and trend-proxy slices. Sparse cohort cells remain unavailable. Full approved twelve-regime, event-conditioned and multi-feature performance claims remain gated by contemporaneous coverage.

Return models evaluated no change, historical mean, median and ridge. BTC seven-day no-change MAE was 5.178% and ridge MAE was 5.285%. Calibration-residual intervals are descriptive. BTC and ETH each evaluated 873, 291, 124, and 62 held-out paths at horizons 1, 3, 7 and 14. SOL evaluated 405, 135, 57 and 28. At 30 and 90 days, one or more groups failed the independent minimum even if the total raw samples looked large. No validated probability is published at any horizon.

## Hypothetical same-capital investment comparison

Most recent complete 365-day window per instrument, 10,000 quote units available on the first close and all strategies using 20 basis points of per-fill cost. The immediate order executes on the next reference close. End values include marked positions and cash.

| Instrument | Immediate | Twelve weekly entries | Four staged entries | Cash |
| --- | ---: | ---: | ---: | ---: |
| BTC/USD | $7,085.70 | $6,952.44 | $6,831.36 | $10,000 |
| ETH/USD | $8,348.77 | $7,469.40 | $6,815.22 | $10,000 |
| SOL/USDT | 4,325.66 USDT | 5,204.05 USDT | 5,476.04 USDT | 10,000 USDT |

The independent fill fixture reconciles the specified $10,000, 50-unit and 10-bp example to $10,489.50. The 180-day nonoverlapping study had 32 BTC, 21 ETH and 12 SOL episodes. Immediate median wealth was 13,392.63 USD, 14,520.50 USD and 10,927.10 USDT. Weekly staging medians were 12,784.40 USD, 12,476.30 USD and 10,977.14 USDT. These comparisons are conditional on the observed paths, cash availability and assumptions. They provide no universally preferred entry rule.

## Historical incident and anomaly results

| Verified milestone | BTC 7-day USD move | ETH 7-day USD move |
| --- | ---: | ---: |
| 2022-03-16 later fiscal appropriations record | +3.97% | +9.11% |
| 2022-05-12 Terra staking release | +4.23% | +2.96% |
| 2022-05-13 Terra swap/IBC release | −0.21% | −2.68% |

These are three documentary milestones and two incident families. Reference moves are not causal effects. Per-event exact aligned asset comparison and prior-window control medians are calculated from original close paths. The historical price screen found 257 BTC and 95 ETH anomalies across their respective full reference archives, with zero within three days after the first eligible release in either family. The remaining anomalies are unclassified. Precision, false-alarm rates and warning lead time are unavailable. Neither volume nor execution liquidity is inferred.

## Genuine source receipts and browser evidence

The three Coin Metrics publisher CSV fingerprints were BTC `06495ff8e643432e6948b7b4686ce44fc106217287dabdc1b38351d9ddec46c3`, ETH `46b18f3df967405374b1f6ee8a3d11ee1b7a5b176ac9fb4342caf6bf8648f2cc`, and SOL `dd07271f4be3451b1b4ab7b8eb7f78e244cc40e4c45508051901cf34ee6c5948`. The three Binance daily page fingerprints were `6f46d068e838843df24c23e6075f3f58b8273c7472aa232a8e67ab19588c6a01`, `c201a6037dc1c437628d3f6a26816e28008b856209b295a99d16c6db847e87d5` and `d21fb7e9c98e751299bb6a464f3c188d1cbae9fbb0960b794ebfaf35184cba97`. Actual local archive receipts occurred on December 12, 2026. A close's observation timestamp is retained separately from that receipt.

Chromium at 1440 and 390 CSS pixels rendered genuine BTC evaluation, prediction withholding and reference equity curves. The desktop separately admitted the genuine SOL/USDT venue, evaluated 57 held-out outcomes and removed that result when its data permission was revoked. Earlier-phase smoke checks are tracked with the draft PR. Core offline tests cover exact financial fixtures, prefix invariance, purging, old-assessment intake, later event corrections, acceptance boundaries and model scope. Ordinary CI excludes genuine external data requests.
