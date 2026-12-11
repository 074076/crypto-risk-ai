# Phase 05 evidence registry

The executable [registry](../src/cryptorisk/participation/evidence.py) defines thresholds before observation. Changes below are dimensionless fractions unless designated as quote amounts. A comparison requires the same asset, compatible currency, exact same observation end and interval, compatible acquisition origin, recorded availability and a two-day freshness bound by default. Older institutional reports require their own as-of analysis. Confirmation is the latest acquisition timestamp among the contributing revisions.

| Hypothesis | Required observable conditions | Additional evidence and interpretation |
| --- | --- | --- |
| Crowded long or short | Daily equivalent funding ≥0.03% or ≤−0.03%, OI quantity up at least 3%, premium in the same direction. | Top-trader ratios and liquidity may corroborate. Account counts cannot identify institutions. |
| Long or short squeeze vulnerability | Same funding and OI thresholds with prices moving against the candidate direction. | Exposure is a vulnerability hypothesis. Verified forced executions require a distinct feed. |
| Observed squeeze candidate | Price up at least 2%, OI quantity down at least 3%, nonzero verified short-position execution notional. | Voluntary closure, arbitrage and migration can also contribute. Venue coverage matters. |
| Deleveraging | OI quantity down at least 3%. | Expiry, voluntary closure and venue migration remain alternatives to forced liquidation. |
| Derivatives-heavy or Spot-heavy rising activity | Positive return, derivatives/Spot turnover at least 2 or at most 1 respectively, and the corresponding taker imbalance ≥0.10. | Comparable activity does not establish historical leadership or causation. |
| Cascade vulnerability | OI quantity growth ≥3%, volatility expansion ≥25%, depth decrease ≥20%. | Maintenance-margin distributions and actual executions remain unavailable. |
| Negative attention and positive product flows, or the reverse | Opposite signed attention and covered flow changes. | Attention depends on a comparable sampling population. Fund flows represent covered products. |
| Positive or negative alignment | Observed attention and fund-flow measures in the same direction. | Shared underlying activity, asset repricing, defensive exposure and shocks can confound both measures. |
| Rising prices and weakening Spot activity | Positive close return and negative Spot turnover change. | Turnover is an activity proxy. Taker imbalance and liquidity are separate evidence. |
| Four price/OI combinations | Exact observed price-return and quantity-OI-change signs. | Funding, basis, flow, hedging, migration and counterparties may explain an observed pair. |

The dashboard lists supporting observations, contradictions, missing inputs, possible corroboration and alternatives. A neutral funding observation can contradict crowding when OI rises. A falling price alone cannot establish liquidation. Historical predictions, exact leverage distributions, proprietary indices, trading and crisis simulations are outside this scope.

The 90-day, 20-observation past-only percentile contract supplies historical comparisons when the source supports them. The currently verified Spot sample supports descriptive activity. Cross-source historical forecasting, mixed-frequency sector/ETF comparisons and retrospective positioning work remain gated by coverage and publication timing.
