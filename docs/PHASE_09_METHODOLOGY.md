# Phase 09 methodology

Phase 09 produces descriptive market evidence, experimental scores and conversational research. Every production score is constructed by the local research service from admitted upstream collections. A caller can use the pure arithmetic helpers for experiments. A released snapshot is verified by reconstructing it at the requested scope and comparing the complete typed result.

## Clock and data model

A snapshot records the reference close, decision timestamp, frozen receipt bound, information mode, feature methodology, normalization window, settings hash, current and calibration witnesses, missing feature mask, permissions and output. A witness includes the measured time, release time when documented, receipt, source, immutable revision, fingerprint and methodology. Permission removal reconstructs dependent results without the source.

Latest-revised research may use archive rows supplied after their observation but excludes measurements after the advertised decision date and receipts after the frozen acquisition bound. Public research requires documented release timing on every required witness. Recorded research requires possession by the decision time. Historical scores recut their public and recorded views at each point. The current approved Coin Metrics downloads do not supply exact old publication times or recorded historical possession. Archive-derived studies are retrospective.

## Asset price features

Use exact UTC daily reference closes. A contiguous window has 31 closes and 30 returns. Volatility is the sample standard deviation of simple daily returns multiplied by the square root of 365. Downside deviation is the square root of 365 times the average squared negative part of all 30 returns. Drawdown uses the Phase 02 peak-to-trough decimal calculation. Momentum is the last close divided by the seventh preceding close minus one. Trend is the last close divided by the mean of the latest 20 closes minus one. RSI reuses Phase 03 Wilder smoothing for gains and losses, seeded inside the declared 30-return window. A flat window maps to 50, positive gains with zero losses map to 100. Missing days suppress these features. The bounded close-based RSI does not replace the existing Technical Analysis indicators on complete OHLC series.

Funding, open interest, premium and taker-side features use admitted Phase 05 observations and their original same-window construct function. A Phase 07 overlay can expose US real yields and the latest compatible unemployment, inflation and liquidity features. Sparse releases are never expanded into daily observations. Phase 06 supply and reference marks remain chain-specific. Imported Alternative.me observations apply to BTC only and use their conservative dated boundary in retrospective mode.

## Selection and scoring

The 90, 180, 365 and 730 day windows select calibration measurements strictly preceding the scoring observation. Daily ranked features need at least 30 distinct observations and 80% of nominal calendar samples. Lower-frequency features carry their own distinct sample minima and maximum measurement ages in the registry. A fixed bounded input uses its stated domain and does not need an empirical sample. Empirical ties receive half-weight. Robust scoring uses median and median absolute deviation, multiplying the centered distance by 0.67448975, then clipping 50 + 15 times that robust z-score into the 0–100 domain. Zero dispersion returns to midrank. Assets and input units cannot mix within a feature calibration series.

Component weights are normalized to one. The original admitted weight divided by total configured weight is disclosed before any qualified renormalization. A missing mandatory feature, sub-floor coverage or insufficient distinct feature families withholds the score. Reverse-direction features use 100 minus the normalized measure. Repeated families and materially shared sentiment/price inputs are displayed. Sensitivity varies one eligible original weight at a time by plus or minus 20% and recomputes the qualified result. A sensitivity interval describes those settings. It carries no confidence level. Equal weights are available as a research alternative.

See the [index registry](PHASE_09_INDEX_REGISTRY.md), [regime rules](PHASE_09_REGIME_METHODOLOGY.md), [prediction handoff](PHASE_09_PREDICTIVE_HANDOFF.md) and [verification](PHASE_09_VALIDATION.md).
