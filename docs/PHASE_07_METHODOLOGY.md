# Phase 07 methodology

The `cryptorisk.macro` package separates registry and source admission, immutable observations, calculations, event lifecycle, market research and presentation. Every economic row carries registry identity, definition, frequency, native units, period, source receipt and fingerprint, vintage and publication boundary when known, and a derived revision identifier. Calculations retain their complete input witnesses.

## Timing and revisions

Latest-revised description uses records received by the cutoff. Public-vintage reconstruction also requires a documented historical release boundary and can incorporate original vintages acquired later. Recorded use requires both that boundary and actual receipt by the cutoff. A date-only release becomes eligible at the next local midnight in the publisher's time zone. Unknown publication times exclude latest-only CSV rows from both vintage views. Archive omissions remain ambiguous and withhold old values. An explicit, qualified withdrawal differs from an omission. Same-time conflicts fail closed. Value reversals preserve each receipt and revision.

## Economic transformations

- The Fed midpoint averages matching target bounds. A rate-point change multiplied by 100 gives basis points. Fed, ECB, BoJ and RBI policy definitions stay distinct.
- The simplified US liquidity proxy subtracts the aligned TGA and overnight reverse repo from Fed total assets, with all three quantities normalized to USD on the same Wednesday. The proxy has no direct investability or causal interpretation.
- Month and year growth divide the current eligible level by its exact lagged level and subtract one. Annualized short-period changes compound at the declared period count. Price-level growth, changes in inflation and price deflation are distinct. Real GDP and nominal local-currency GDP stay separate.
- Treasury spreads subtract compatible short yields from long yields. Approximate real rates subtract compatible inflation from nominal rates. The exact Fisher transformation divides one plus the nominal fraction by one plus the inflation fraction and subtracts one. Market-implied real yields have separate registry identity.
- The Sahm-style reference subtracts the minimum prior eligible three-month unemployment average from the current three-month average within its specified window. Coverage and release timing are required. Credit spreads require compatible market, tenor, time and units.
- USD conversions use timestamped, eligible FX observations and grouping by matching economic definition. A currency conversion does not make incompatible monetary aggregates additive. No observed global monetary total is published.
- Fiscal totals sum actual OMB receipt components in USD thousands and convert to dollars. The 1976 transition quarter and estimated FY 2016–2021 are excluded. Annual WDI GDP uses the publisher's linked nominal series in each country's native currency.

## Cross-asset and event research

Return pairs require identical absolute interval boundaries and complete eligible endpoint witnesses. Traditional sessions require an explicit calendar, local time zone, early closes and holidays where applicable. No forward filling from closed markets. A lag uses only its designated eligible samples. Pearson uses paired returns, Spearman uses average ranks for ties, the slope is paired OLS with an intercept, and the bounded multivariate solver rejects singular designs. Report sample counts and missing windows. Association is descriptive.

An action date uses the next New York midnight and the first eligible UTC close strictly after it. The recorded receipt view also applies acquisition. Pre- and post-event paths require exact intervening marks. Benchmark paths use up to 52 prior same UTC weekdays, exclude overlap with event windows, known confounds, other selected benchmark windows and incomplete paths. A minimum of 12 eligible paths is required to display the mean. Report percentage-point excess and compounded relative performance separately. Event coverage is incomplete and these are neither causal estimates nor predictive tests.

Economic surprises need separately verified pre-release consensus and original actuals. Historical effect claims, out-of-sample predictions and multi-asset validation remain governed by [the BTC, ETH and SOL validation gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md).

[The independent review remediation](PHASE_07_REMEDIATION.md) documents current evidence freshness, legislative replacement snapshots and the ALFRED request-series envelope.

Retrospective macro/crypto studies match dated movements to complete seven-calendar-day USD reference paths from the measurement-period boundary. The common benchmark uses the same eligible calendar. The study gate requires the latest-revised descriptive mode. [Exact eligibility and results](PHASE_07_GENUINE_VALIDATION.md#btc-eth-and-sol-retrospective-research)
