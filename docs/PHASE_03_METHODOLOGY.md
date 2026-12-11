# Phase 03 technical research methodology

`technical-v1.1` operates on closed, validated OHLCV with explicit asset, provider, venue, denomination, interval and price basis. The display window is a zoom on the evaluated series, so earlier contiguous observations can initialize indicators. Daily BTC/USD and ETH/USD use CoinLore's aggregate reference OHLCV. Price is in USD and volume is reported USD volume. No price or volume field represents identified traders or actual resting orders.

## Eligibility, clocks and versioning

| Contract | Convention |
| --- | --- |
| Grid and completeness | UTC half-open intervals. Closed daily observations use their next midnight as close. UTC weeks start Monday. Constituent aggregation uses first open, highest high, lowest low, last close, sum of compatible volume, and maximum availability and retrieval. Edge-only partial periods are excluded. Missing interior constituents leave a gap. |
| Eligibility | Approved purpose, compatible identities and at least 95% coverage across the evaluated grid. Daily observed claims also require 365 closed bars. Intraday requires 90 calendar days per instrument and interval. Derived weekly requires complete constituent intervals, the evaluated-grid coverage floor, and eligibility of the underlying daily or intraday source. Each weekly indicator independently requires its own warm-up. Compute indicators separately on contiguous runs and reset after a gap. |
| Information timing | Earliest logical confirmation is the end of the required candle. Actual availability also includes the latest recorded availability and acquisition among the contiguous input prefix. A daily close that arrives with later backfill remains retrospective. The higher-timeframe selector requires actual availability and a closed bar by the requested timestamp. |
| Provenance | Store the dataset and snapshot context for a study. Events include immutable IDs, parameter configuration, methodology version, original observation, confirmation, acquisition, availability, evidence, referenced revisions and a hash of the dependence prefix. Correction or retraction boundaries are inherited from the Phase 01 snapshot. A changed input prefix yields changed event identities. Revision comparisons return explicit removed and added IDs. |
| Unsupported inputs | Reject duplicate or misaligned grid observations, unsupported instruments, configured purpose without approval, unopened intervals and mismatched price basis. Missing indicator values and missing denominators remain unavailable. Preserve source Decimal values through ingestion, candle aggregation and trade computations. Standard indicators and chart geometry use float64. |

## Indicators

All periods below are configurable. A trailing period includes the current closed observation unless explicitly specified.

| Indicator | Calculation, seeding and warm-up |
| --- | --- |
| SMA | Mean of the last N closes. Warm-up N. Default overlays 9, 20, 21, 50, 100 and 200. |
| EMA | Seed from the first N eligible closes by SMA. Then use alpha 2/(N+1). Slope is the one-bar change and distance is 100 × (close/EMA − 1). Strict ordering across the chosen periods describes alignment. Loss of previously ordered alignment emits a weakening candidate. Stable-side changes emit crossovers at close. |
| RSI | Wilder average gain and loss, seeded by the first 14 changes. RSI is 100 × gain/(gain+loss). Zero loss gives 100, zero gain gives 0, both zero give 50. Reference bands 30/50/70. Warm-up N+1. |
| MACD | SMA-seeded fast and slow EMA difference (12 and 26), 9-period SMA-seeded EMA signal, and their difference as histogram. Signal and histogram need slow+signal−1 closes. Record signal and zero crosses and changes in absolute histogram size. |
| Stochastic RSI | 100 × (RSI − trailing minimum)/(maximum − minimum), followed by simple 3 and 3 means for K and D. Default trailing length 14. Zero range is unavailable. First unsmoothed value needs RSI period + stochastic period closes. |
| TR and directional movement | From the second candle, largest of high−low, abs(high−prior close), abs(low−prior close). First TR is high−low. +DM or −DM is the strictly larger positive high rise or low fall. Inside bars and ties contribute zero. |
| ADX | Wilder directional/TR averages on matched second-bar inputs, period 14. DI is 100 × smoothed DM/TR. DX is 100 × abs(+DI−−DI)/(+DI+−DI), then Wilder smooth DX. Zero denominators contribute zero directional strength. First ADX after 2N bars. |
| ATR | SMA seed then Wilder smooth TR from the first eligible candle. ATR percentage uses current close. Relative ATR divides by the preceding ATR baseline (default 20), excluding the current bar. Expansion at 1.25× and contraction at 0.75×. |
| ROC and momentum | N+1 bars. 100 × (current close/lagged close − 1) and absolute close difference. Default lag 10. |
| Bollinger | Twenty-bar SMA ± 2 population standard deviations. Percentage B is 100 × (close−lower)/(upper−lower). Bandwidth is 100 × width/middle. Degenerate percentage B is unavailable. Interactions use wick range. Compression requires three consecutive qualifying observations below the past-only lower quartile of bandwidth. Expansion crosses above the upper quartile. Range evidence can support consolidation. |
| OBV and relative volume | OBV starts at zero for each contiguous run, adds or subtracts compatible reported volume when the close moves, and stays flat on unchanged closes. Relative volume divides current reported volume by the preceding 20-bar mean, with zero baselines unavailable. An unusual-volume candidate uses at least 1.5× the baseline or the higher configured value. |
| Divergence | A regular reversal candidate compares two confirmed price highs or lows, matched to distinct confirmed RSI, MACD or relative-volume extrema within the configured bar distance. Emit only after both matches exist and move in opposite directions. Hidden divergence is unavailable. |

## Price structure

A tolerance is the larger of the level times the configured fraction (default 0.005) and the configured ATR multiple (default zero). Positive user-supplied ATR thresholds require eligible ATR when used for swing prominence or displacement.

| Candidate | Formation, timing and invalidation |
| --- | --- |
| Swing and trend state | A strict extremum has higher highs or lower lows against both neighboring windows. Default two bars each side. Confirmation follows the final right-hand close. Ties produce no pivot inside the window. Confirmed same-side pivots use the configured minimum separation and can be higher, lower or equal under tolerance. Rising high and low pairs support bullish structure. Falling pairs support bearish. Equal pairs or contracting pairs support a range. Divergent extensions are ambiguous. Other combinations are transitional or insufficient. |
| Reaction levels | Cluster confirmed same-side pivots within tolerance and recency. A cluster requires two touches by default. Bounds extend the lowest and highest eligible touches by tolerance. Publish each version only when the latest pivot confirms. Expire zones outside recency or invalidate on a close through the outer edge. |
| Trendline and channel | Fit the last two directionally appropriate pivots and check intermediate wick violations and an earlier pivot residual when present. Turn down for resistance and up for support. The prior geometry remains in the event history. A close through tolerance invalidates. Pair near-parallel confirmed lines for a channel candidate. |
| Breakout and breakdown | A previously confirmed swing or reaction boundary must exist before evaluation. Emit once per level after a strict closing breach beyond tolerance and optional past-baseline volume confirmation. The first wick breach stays provisional until follow-up evidence exists. |
| Retest and failure | Observe the next eight bars by default. A wick within tolerance and a close on the breakout side confirms a defense candidate. A re-entry close through the boundary invalidates the break and can confirm a potential bull or bear trap. Expire an unconfirmed retest after the specified window. |
| BOS and CHoCH | A structural level is the latest previously confirmed high or low. Record the prior state, tolerance and source swing. BOS uses a close-confirmed break. CHoCH additionally requires an established opposing prior structure. Neither implies a permanent reversal. |
| Sweep and Wyckoff-inspired | Detect strict wick breach and closing re-entry at a confirmed swing or reaction level. If closing re-entry is delayed, bound it by the retest window. Range or compression context can support a spring-like or upthrust-like candidate. A chart pattern cannot establish stop orders, accumulation or intent. |
| Fair value gap | Bullish if the third low strictly exceeds first high. Bearish if third high strictly falls below first low. Optional minimum ATR width (default 0.1). Start untouched at third close, then record partial/full revisits, closure through far boundary or expiry. Gaps in the source grid break formation. |
| Order block | After structural confirmation and a same-direction body at least the configured ATR multiple (default 1), select the most recent opposing body from the bounded lookback. Use its low/high and record the structural parent. Retest, invalidation and expiry follow the zone state machine. |
| Supply and demand | Use the prior candle's low/high when a confirmed structural displacement leaves an established range or compression. Track revisits, closing invalidation and expiry. These are price-reaction geometries. |
| Fibonacci and range | Use the latest confirmed opposite-side pair, with direction fixed by their start/end prices. For signed length L, retracement r is end−rL and extension e is start+eL. Defaults 0, 23.6, 38.2, 50, 61.8, 78.6 and 100% plus 127.2, 161.8, 200 and 261.8% extensions. Use the midpoint for premium/discount classification. Record each new pair prospectively. |

## Trade calculations

Exact VWAP is the sum of price × base quantity divided by eligible base quantity after the anchor. The caller can pass a UTC-session or confirmed-event anchor. Approximate bar VWAP is a separately named typical-price-weighted result using (high+low+close)/3 and eligible base volume. It resets on the selected UTC session, and a source gap suppresses the continuing anchor. CoinLore's quote-volume feed is ineligible for both forms of VWAP in the dashboard.

The trade profile assigns price p to the half-open bin [floor(p/width) × width, (floor(p/width)+1) × width). Sum exact base quantity. Point of control is highest volume with lower-price tie break. Expand the contiguous value area from the point of control by choosing the heavier adjacent bin, choosing the lower bin on ties. Default area 70%. Top and bottom quartile-sized sets of occupied bins describe high and low nodes. Empty bins contribute zero quantity. With no approved trades, neither trade VWAP nor the profile is enabled.

See [validation](PHASE_03_VALIDATION.md) for hand-calculated values and event fixtures. [Wilder's 1978 methodology](https://openlibrary.org/works/OL5052802W/New_concepts_in_technical_trading_systems) · [Bollinger Bands methodology](https://www.bollingerbands.com/bollinger-band-rules)


## Review corrections

Positive ATR tolerances require a finite eligible ATR at the evaluated bar. An eligible zero remains a valid input. An ATR gap resets the contiguous warm-up. Fixed stored levels retain their recorded widths. A single watch owns each eligible level excursion. A close-confirmed break supersedes an earlier provisional penetration. A defended retest remains monitored until failure or expiry. A volume-gated re-entry without qualifying volume can resolve a provisional watch without a confirmed sweep. Equivalent coincident excursions do not duplicate sweep or trap claims.

Chart markers use the logical confirmation timestamp and expose actual recorded availability separately. Current summaries use the latest contiguous segment with active support and resistance. Historical and superseded evidence remains in the chronological table. Price overlays stop at a segment boundary or their first terminal or replacement event, whichever comes first. All indicator panels use the same missing-grid separators. Half-open provider bars and closed UTC weekly aggregation retain their independent eligibility.

An approximate bar VWAP needs an exact complete-candle boundary. A recorded event availability timestamp must be at or before a confirmed-event anchor. Missing first or subsequent candles suppress the run, with UTC sessions resetting only at their own eligible midnight boundary. Exact trade VWAP can use an intrabar timestamp. An observed trade profile is scoped by provider, venue, instrument, quote, base units, retrieval and a declared half-open interval. Without continuity evidence, its label is supplied trades only. Coverage-attested reports require a provider receipt tied to the complete scope.

Stable event IDs retain their namespace for unchanged evidence. A fixed history start, methodology, parameters, and unchanged eligible input prefix are the conditions for stability. A rolling start can reseed indicators. A correction, retraction or a changed report eligibility gate can affect what is shown. Retrospective availability is not evidence of live executability.

[Review traceability](PHASE_03_REMEDIATION.md)
