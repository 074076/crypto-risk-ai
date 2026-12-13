# Matched feature-family evaluation

Protocol `matched-exploratory-logistic-v1`. This revisits previously inspected outcome periods. All results are exploratory. Seven-day net-positive labels use 20 bp per side. Training observations end before the one-day embargo preceding validation. BTC and ETH validation begins 2022-01-01 and test begins 2024-01-01. SOL validation begins 2025-01-01 and test begins 2025-11-01. Validation and test use the same chronological, nonoverlapping selection for both models in each row. Each leave-one-out row keeps the full configuration's exact date mask.

Models use fixed L2 logistic regularization at 0.1, with means and scales fitted on training data only. Prevalence, always-up and always-down share the same cohorts. The reviewed experiment also retains moving-average, momentum, mean reversion and volatility-conditioned benchmarks and ridge for return magnitude. New nonlinear models, quantile outcomes and regime-conditioned ensembles have not been validated. A chronology-aware design and genuine unopened outcomes are required before selecting a model for release.

| Asset | Added inputs | Eligible dates | Train / validation / test | Matched price / expanded Brier | Expanded accuracy | Coverage |
| --- | --- | ---: | --- | --- | ---: | ---: |
| BTC | Technical | 3789 | 2183 / 104 / 124 | .252376 / .251440 | 46.77% | 3.23% |
| BTC | Sentiment | 3011 | 1407 / 104 / 124 | .249939 / .251658 | 45.16% | 0% |
| BTC | Blockchain | 3789 | 2183 / 104 / 124 | .252376 / .252793 | 50.00% | 0% |
| BTC | Macro | 2594 | 1495 / 103 / 124 | .248824 / .249681 | 50.00% | 0% |
| BTC | All four | 2065 | 966 / 103 / 124 | .249071 / .259673 | 45.97% | 6.45% |
| ETH | Technical | 3789 | 2183 / 104 / 124 | .253067 / .253967 | 45.97% | 1.61% |
| ETH | Blockchain | 3789 | 2183 / 104 / 124 | .253067 / .253074 | 47.58% | 0% |
| ETH | Macro | 2594 | 1495 / 103 / 124 | .254736 / .248088 | 54.84% | 0% |
| ETH | All three | 2594 | 1495 / 103 / 124 | .254736 / .247386 | 54.03% | 0.81% |
| SOL | Technical | 2276 | 1564 / 43 / 57 | .248663 / .247341 | 59.65% | 0% |
| SOL | Macro | 1557 | 1071 / 43 / 57 | .252364 / .253762 | 43.86% | 0% |
| SOL | Venue OHLCV | 2276 | 1564 / 43 / 57 | .248663 / .245174 | 57.89% | 0% |
| SOL | All three | 1557 | 1071 / 43 / 57 | .252364 / .245638 | 40.35% | 0% |

The same-date always-down benchmark scored 68.42% on SOL's technical and OHLCV dates. BTC technical issued four long evaluations with +3.31% compounded net reference return and 6.51% maximum drawdown sampled at exits. Four outcomes cannot support an economic inference. ETH technical issued two long evaluations with −1.31% net. Some configurations issued only negative classifications. Their long-only economic result stays unavailable. The interface also reports precision, recall, reliability counts and costed selective activity via the result contract.

Leave-one-out expanded Brier, in registry order of the removed features:

- BTC technical .258754, sentiment .258517, blockchain .258515, real yield .250785 (same-date price .249071).
- ETH technical .249025, blockchain .246486, real yield .253606 (same-date price .254736).
- SOL technical .248667, real yield .243884, venue OHLCV .251546 (same-date price .252364).

For BTC technical, the 5th–95th percentile paired baseline-minus-expanded Brier range was −.001835 to +.003933 with blocks of four and −.001901 to +.003955 with blocks of eight. For ETH macro the four-outcome block range was −.002494 to +.015349. SOL OHLCV range was −.000158 to +.007326 at four and unavailable at eight because the independent outcome floor was unmet. These are descriptive circular-block sensitivity results from 500 draws with a fixed seed. They do not correct the multiple-family search. No feature earned independent predictive-release approval.

Original price-only results, including zero signal coverage for all three assets, remain recorded in [predictive validation](PHASE_10_PREDICTIVE_VALIDATION.md). The BTC/ETH macro test dates in this new protocol ran 2024-01-03 to 2026-05-14 and the SOL macro test dates ran 2025-11-01 to 2026-12-02. Plain technical test dates were 2024-01-01 to 2026-05-11 and 2025-11-01 to 2026-11-28 respectively.

## Fixed nonlinear comparison

Protocol v2 adds a deterministic gradient-boosted stump model with 16 steps, learning rate 0.5, four training quantile thresholds per feature and ten training observations per leaf. The equal-weight ensemble combines its probabilities with logistic probabilities. No test cohort contributes training thresholds, feature scaling, weights or predictions. The dashboard exports derived metrics and complete cohort intervals locally, with release explicitly false. An optional diagnostic calibration intercept and slope describe frozen predictions and never recalibrate them.

| Asset, all eligible families | Price logistic Brier | Expanded logistic Brier | Boosted Brier / accuracy / coverage | Ensemble Brier / accuracy / coverage |
| --- | ---: | ---: | --- | --- |
| BTC | .249071 | .259673 | .262778 / 45.16% / 41.13% | .260693 / 45.97% / 4.84% |
| ETH | .254736 | .247386 | .250158 / 47.58% / 0% | .248612 / 50.81% / 0% |
| SOL | .252364 | .245638 | .247270 / 54.39% / 0% | .246286 / 52.63% / 0% |

The BTC boosted model issued only negative classifications in this configuration and had no qualifying long trades. SOL's same-date always-down benchmark in the combined panel was 61.40%, while it was 68.42% on the separate technical/OHLCV dates. The v2 observations reinforce the decision to withhold release. Performance claims at horizons other than seven days remain in the initial price-only report.
