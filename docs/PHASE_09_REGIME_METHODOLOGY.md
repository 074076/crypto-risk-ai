# Market regime methodology

Version `regimes-v1`. Evaluate each registered conjunction independently. All confirmed predicates support a rule. All failed predicates contradict it. A mixture produces mixed evidence. Any missing required input produces insufficient evidence. Multiple supported states can coexist. Threshold equality passes the declared predicate. Trend and returns are fractions. Percentiles apply only to the named measure.

| Rule | Required predicates |
| --- | --- |
| Bullish expansion | Trend ≥ 2% and seven-day return ≥ 2% |
| Bearish contraction | Trend ≤ −2% and seven-day return ≤ −2% |
| Sideways consolidation | Trend and seven-day return both within [−2%, 2%] |
| High-volatility uncertainty | Past-only volatility percentile ≥ 80 |
| Low-volatility compression | Past-only volatility percentile ≤ 20 |
| Risk-on environment | Net eligible breadth ≥ 0.20 and seven-day return ≥ 2% |
| Risk-off environment | Net eligible breadth ≤ −0.20 and seven-day return ≤ −2% |
| Potential accumulation | Trend within [−2%, 2%], sell-side imbalance ≤ −0.15, reported ETF flow / initial AUM ≥ 1% |
| Potential distribution | Trend within [−2%, 2%], sell-side imbalance ≥ 0.15, reported ETF flow / initial AUM ≤ −1% |
| Deleveraging | OI quantity change ≤ −5% and seven-day return ≤ −2% |
| Speculative overheating | RSI ≥ 70, funding percentile ≥ 80, OI quantity increase ≥ 5% |
| Recovery | Trailing drawdown ≥ 15% and seven-day return ≥ 4% |

Positioning hypotheses do not identify counterparties. The UI exposes supporting, contradicting and missing features. Rules are explicit research defaults. No HMM, clustering or outcome-optimized thresholds are fitted.

## Analogues

Use the trailing year of candidate closes, omit outcome windows touching the reference boundary, require a complete 7-, 14- or 30-day forward close path, and use the same momentum, volatility and drawdown percentile mask in candidate and reference. Each candidate uses its own preceding calibration window with the selected retrospective receipt bound. Distance is the mean absolute gap in percentile points. Select nearest first with date as the tie-breaker, skipping overlapping outcome intervals. Endpoints may coincide. Display observed forward return, drawdown and volatility. The unconditional and momentum-sign-matched benchmarks use chronologically selected nonoverlapping paths and publish means only with at least 10 episodes. Matching the momentum sign is a descriptive baseline. It does not establish incremental predictive value. Long-span crisis comparisons remain separately available through Phase 08 on exact windows.

Version `regimes-v2` retains the registered thresholds. Partial predicate agreement remains a partial match. Directional transitions require two distinct comparable boundaries with one fully supported directional rule on each side. Ambiguous overlap at exact closed boundaries stays unclassified for the transition. Constant empirical calibration suppresses percentile regime predicates. Selected analogue distributions include count, mean, median, sample standard deviation, range, positive frequency and exact negative outcomes plus separate feature, calibration and outcome witnesses. [Remediation](PHASE_09_REMEDIATION.md)
