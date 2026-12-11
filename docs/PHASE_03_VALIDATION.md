# Phase 03 validation

The verified Phase 02 merge is `3c8759555d7432ce34d8d447227592135834c3e3`. Its Git tree matches the reviewed 149-test revision `803e9e6031430e400ac12e1f370cbe3cc0ce5c80`. The original product vision and Phase 01 and 02 implementation modules remain unchanged.

## Independent numerical and temporal fixtures

| Fixture | Independent result checked |
| --- | --- |
| SMA (10, 20, 30), then seed EMA at 20 | 20; update at 30 with alpha 0.5 yields 25. |
| ROC 100 to 110; price difference 10 to 30 | 10%; +20 price units. |
| RSI with 2-change seed over 10, 20, 30, 20, 30 | Seed 100. After the loss gain and loss averages are both 5 and RSI is 50. After the gain they are 7.5 and 2.5 and RSI is 75. |
| Stochastic RSI over trailing pairs (100, 50), (50, 75) | 0 and 100; two-sample smoothing yields K of 50 and subsequent D of 50 on the test path. |
| EMA(2) and EMA(3), 10, 20, 30, 20 | MACD 5, then 5/3. The two-sample signal is 10/3, so histogram is −5/3. |
| Bollinger on 10,20,30 | Middle 20, population variance 200/3, bands 20 ± 2√(200/3). Percentage B is computed against those independent bounds. |
| Real price gap with high 110, low 100 and prior close 95 | True Range 15. With preceding TR 3, two-bar Wilder ATR seed is 9 and next ATR is 12. |
| Directional test with +DM 13 and 10, TR 15 and 15 | +DI 100×11.5/15, −DI 0, DX 100 and ADX 100 after its two-sample seed. Ties and inside bars contribute zero. |
| OBV volumes 5, 7, 11, 13, 17 on rises then one fall | 0, 7, 18, 5, 22. A flat close leaves the cumulative result unchanged. |
| Two units at 100, one at 130 | Exact trade VWAP 110. With width 10 the control bin begins at 100. The 70% contiguous expansion conserves all three units and ends at the exclusive bound 140. |
| Seven synthetic prices with one missing day | Two independent EMA and rate-of-change warm-ups. A historical conflict or retraction lowers coverage and suppresses a dependent observed series. |
| Two-right-bar pivot and a 100 to 105 bullish gap | The pivot does not exist after the first right-hand close. The gap only exists after the third close. Delayed receipt and logical confirmation are distinct. |
| Repeated 110.5 high, breakout, touch, re-entry | Equal high and reaction zone confirm before break. Retest waits for a later eligible touch, then re-entry emits failed breakout and potential bull trap. The mirrored case confirms a support breakdown and bear trap. A Wyckoff-inspired spring needs established range evidence. |
| Descending swing sequence with a subsequent upward structural break | CHoCH and the opposing-candle order block first appear at the actual confirming close. The order zone is 95–101 in the handcrafted fixture. |
| Untouched gap, partial revisit, full revisit; separate wick excursion | Ordered lifecycle events retain parent IDs. A closing re-entry after wick penetration can qualify as a sweep candidate without BOS. |
| Four complete hourly candles | Exact first open, last close, extrema and summed volume. Forming or not-yet-available higher candle cannot contribute, and incomplete constituent sets create a gap. |

The 50-, 100-, 220- and 364-bar prefixes reproduce all earlier indicator values and event records from the unmodified 365-bar fixture. These prefixes include swings, reaction zones, trendline revisions, Fibonacci anchors, BOS/CHoCH, FVG, sweeps, retests and Wyckoff-inspired outcomes. The targeted order-block fixture also checks the pre-confirmation prefix. A changed historical revision produces removed and new event IDs only after the affected prefix. Tests also exercise invalid volume, duplicate candles, contributor gaps, incompatible trade permissions, insufficient history and an unapproved dataset identity.

## Observed and browser evidence

Chromium at the loopback Streamlit app displayed genuine CoinLore BTC/USD and ETH/USD daily history with 365 of 365 eligible bars each. BTC was read at 16:22 UTC and ETH at 16:28 UTC on December 10, 2026, with last closed daily time at 00:00 UTC. The browser changed RSI to 10, rendered candles and overlays with source and timing, displayed chronological signals, suppressed the 1-hour claim, and reported 51 complete weekly buckets. The derived weekly study uses those complete weeks and leaves long-window indicators unavailable when warm-up fails. BTC chart rendering was checked at a 390px mobile viewport. The synthetic demonstration displayed a distinct warning. The trade-dependent panel remained unavailable with the active data. Synthetic fixtures exercise missing or incompatible volume explicitly.

Reproduce the checks with `uv run --locked pytest -q`, `uv run --locked ruff check src tests app.py` and `uv run --locked ruff format --check src tests app.py`. For locked audit, export with `uv export --locked --no-emit-project --output-file requirements-audit.txt` and run `uv run --locked pip-audit --disable-pip --require-hashes -r requirements-audit.txt`. The draft PR records the latest CI matrix and its commit.

The December 11, 2026 browser rerun at 04:45 UTC confirmed 365/365 daily bars and rendered 51/51 complete weekly bars for both BTC and ETH. The weekly fixture verifies 31 available EMA-21 values and no available EMA-200 values. Intraday remained unavailable and the 390px mobile check passed again.

The portfolio smoke check on the same application reused genuine eligible CoinLore reference prices in an illustrative ledger. At the 16:29:01 UTC provider timestamp it recorded USD 18,213.40 NAV and USD −5.50 realized network-fee accounting. Benchmark comparison, cash-inclusive risk, optimization and seeded scenario simulation rendered. Full C2 was still suppressed at 364/365. An independent browser session started empty and clearing reset the example ledger. The Phase 01 market quote fragment also reported a verified connection.

The final local suite passed all 166 tests, including 149 inherited cases and 17 Phase 03 cases. The locked audit reported no known vulnerabilities.

## Independent review remediation

The preserved baseline contained 166 passing tests, including 149 Phase 01 and Phase 02 cases. The remediation adds 14 focused cases. The complete local suite passed all **180 tests**. Ruff lint and formatting passed. The locked dependency audit reported no known vulnerabilities. [Finding-by-finding evidence](PHASE_03_REMEDIATION.md)

Additional independent checks include the 400-bar rising-price path. Its final close is 499, EMA-200 is 399.5, RSI and ADX are 100, ATR is 1.5, MACD is 7, and its histogram is zero within floating-point tolerance. An anchored bar-VWAP test with initial zero volume then checks 110 and 340/3, and a complete profile fixture conserves exactly 3.123456789123456789 base units. The former intrabar anchor produces an unavailable result. A provisional high-side penetration supersedes on its close-confirmed breakout, then a retest can defend the level before a later close produces exactly one failure and trap candidate. A missing-volume re-entry cannot emit a volume-confirmed sweep.

The extended invariant checks compare stable eligible prefixes across three pivot/indicator configurations, short and long subwindows, two grid gaps, delayed retrieval and simultaneous events. Corrections and retractions keep records strictly before the changed position intact and identify the affected IDs. Rolling-window initialization and full-report eligibility are scoped explicitly.

At 05:44–05:46 UTC on December 11, 2026, Chromium rendered the Binance Vision Spot BTC/USDT and ETH/USDT charts at 15 minutes, 1 hour and 4 hours. The six charts reported 100% completeness over the 90-day UTC window. The CoinLore daily/weekly evidence table rendered and weekly EMA-100 and EMA-200 remained unavailable. The mobile test navigated the intraday feed at a 390px viewport and confirmed the chart fit the viewport. Markers report logical confirmation and original observation, with acquisition listed separately. The scope remains attributed local noncommercial evaluation. [Provider evidence](PHASE_03_DATA_COVERAGE.md)

The same app run preserved the earlier quote and portfolio workflow. At the 05:47:01 UTC CoinLore provider timestamp, the illustrative ledger valued at USD 18,107.11 NAV and USD −5.50 realized network-fee accounting. Benchmark performance and a seeded scenario rendered, C2 remained suppressed at 364/365, browser sessions were isolated, and clearing reset the ledger. This is illustrative accounting on genuine provider prices.
