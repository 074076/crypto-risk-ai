# Phase 10A engineering remediation and acquisition

Draft PR #12 continues the reviewed `d64325b3403fa27453dd700b0c36b4a3b79873a3` tree. The original vision, dependency lock, previous results, ten index definitions, seven EVT requirements and predictive-release gates retain their approved scope.

## Finding-by-finding changes

| Review finding | Reproduced behavior and correction | Verification |
| --- | --- | --- |
| Inconsistent receipt boundaries | Base assembly previously clamped public replay receipts to the decision, while expanded reconstruction retained the research receipt. Use one decision boundary for both. Recorded mode bounds actual receipt by the decision. Public mode requires documented publication by the decision and receipt by the frozen research cutoff. Coin Metrics snapshot handling remains conservative and retains its source-specific receipt constraint. Latest mode is explicitly revised retrospective evidence. | Adversarial clock and late revision checks and earlier positive recorded replay fixture |
| SOL/USDT point-in-time gaps | The venue previously rejected strict modes. Validated SOL/USDT receipts now rebuild at each decision. At equal receipt times, conflicting quotes fail closed. Latest-revised outcomes stay on the separate outcome clock. REST closed-bar time does not become a public publication timestamp. | Synthetic correction, public-data rejection and genuine strict replay with no contemporaneous receipts |
| SOL/USDT prospective support | Capture and settlement now preserve SOL/USDT identity and its actual receipt evidence. Settlement rejects missing marks or revoked permissions and cannot use a USD substitute. Old USD journal identities stay compatible. | Synthetic immutable settlement and genuine SOL prospective capture. Genuine outcome remains immature |
| Selection used test availability | Family eligibility is frozen from the prespecified training and validation counts and training label diversity. The combined specification remains frozen when the test cohort is missing. Tiny or absent holdouts still block evaluation as before. | Remove test features while preserving training and validation and observe identical selection |
| Drawdown omitted intratrade losses | An outcome now retains every fee-adjusted daily mark. Research equity compounds cash through gaps and values held positions each day, including entry and exit costs. Overlapping positions cannot be treated as sequential trades. Legacy inputs without daily marks withhold equity drawdown. | A trade that finishes +10% after falling 50% produces a 50% daily-equity drawdown |
| Insufficient regime evaluation | Chronological test metrics use six registered price-regime predicates, their observed states and matched-date baseline Brier. Missing regimes remain explicit. Cells below 20 outcomes or without both classes suppress metrics. Regime groups can overlap, so they are not independent trials. | Explicit sparse and missing regime fixtures |
| Missing multiple-testing controls | An exploratory paired test uses fixed four-observation blocks and seed 17 under a block-sign symmetry assumption. The Bonferroni budget reserves two panel modes, all three assets, six horizons, all registered single-family and combined/leave-one-out contrasts. Unscored hypotheses keep their budget. | Adjustment fixture, no new release claim, original descriptive results retained |

## Local operator workflow

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and double-click `acquire-data.cmd`. It opens the loopback manager. On macOS/Linux use `uv run --locked streamlit run acquisition_app.py --server.address 127.0.0.1 --server.port 8510`.
2. Select the source, assets or economic series, datasets and dates. Review the publisher terms, maximum byte estimate and private folder. Use a folder outside Git. The launcher needs no paid service.
3. Authorize the source and start the batch. Pause stops before the next file. Resume with the same selection checks digests, schemas and publisher checksum companions where available and skips unchanged verified files. A partial file is retried from its start. Bounded transient retries and persisted provider cooldowns apply. Availability and any missing periods appear in the coverage report.
4. For production session admission, open **Backtesting Laboratory → Data acquisition** in the main app. Select the same batch and private folder, resume to find existing files and authorize those files for the research session. Coin Metrics, ALFRED and Binance derivatives use their established importers. Validated SOL daily REST candles enter the separate SOL/USDT spot lane. Other spot archives and BTC/ETH REST files remain verified coverage records on disk in this iteration.
5. For ALFRED, choose the series and enter an optional free FRED key in the local password field. The worker discards it after the batch and excludes it from saved data and error messages. The CLI can read `FRED_API_KEY` from its local environment. The existing importer still requires the complete raw-level vintage response and rejects a partial or oversized publisher result. Use a private local credential and leave it out of Git.

Example aligned monthly batch from Windows Command Prompt:

```bat
acquire-data.cmd binance-vision BTC,ETH,SOL "spot daily REST" --start 2026-11 --end 2026-11 --authorize-local-storage binance-vision
acquire-data.cmd binance-vision BTC,ETH "futures daily,funding,positioning" --start 2026-11-01 --end 2026-11-30 --authorize-local-storage binance-vision
acquire-data.cmd alfred CPIAUCSL,UNRATE,DFII10,WALCL,WDTGAL,RRPONTSYD vintages
```

The ALFRED command above previews the plan. For the actual run, use the password field or an already populated local `FRED_API_KEY` and add `--authorize-local-storage alfred`. The CLI without authorization performs no acquisition. Spot REST and archive ZIPs are separately identified official routes. Geographic or licensing restrictions still apply on the founder's computer.

## Genuine receipts and provider assessment

| Source | Observed result and permitted use |
| --- | --- |
| Binance public Spot REST | Downloaded and parser-verified BTC/USDT, ETH/USDT and SOL/USDT daily OHLCV. Each had **92 of 92** expected dates in October–December 2025 and **30 of 30** in November 2026. Retained raw responses, hash and actual local receipt privately under attributed noncommercial research. All SOL quotes remain labelled USDT. |
| Binance historical futures ZIP | Cloud CONNECT 403, no new archive acquired. Previously permitted founder data revalidated with supplied checksums. BTC and ETH each have **30 futures daily** records with base/quote turnover and taker-side metrics, **90 settled funding** records, and **288 positioning rows** for November 30, 2026. The new spot slice matched all 30 futures close timestamps. Median descriptive perpetual-close premium was −4.8200 bp BTC and −4.7122 bp ETH. These are close comparisons, with no executable spread/depth or dated contract annualized basis. SOL derivatives are outside the approved archive adapter. |
| SOL genuine clock and settlement check | Both newly acquired windows returned zero historical recorded and public quotes at the tested past boundaries. Latest mode separately admitted 92 and 30 closes. Genuine local abstention records retained instrument and evidence; settlement properly blocked before the outcome matured. The settlement-success test uses synthetic quotes. |
| Coin Metrics Community | Genuine BTC CSV returned HTTP 200. The local manager used the existing production parser. CC BY-NC 4.0 with attribution. Reference closes are not Binance venue executions. Earlier BTC/ETH USD and separate on-chain scope retained. |
| ALFRED | Official API connection blocked with Cloud CONNECT 403 before authentication. The environment exposed no configured FRED secret. Exact request, key redaction and vintage admission were verified with a synthetic publisher-response fixture. No new genuine vintages or release labels. Per-series rights apply. |
| CFTC | Official public-reporting endpoint CONNECT 403 before service response. Historical positioning admission remains open with publication and revision mapping. |
| SEC EDGAR | Official submissions endpoint CONNECT 403 before service response. Fair-access compliance and filing provenance stay required. No institutional trade or flow inferred. |
| ETF disclosures | iShares issuer endpoint CONNECT 403 before service response. AUM and holdings are not substitutes for verified net creations/redemptions or net flows. |
| Historical attention, listings, depth, liquidations | No new historical series verified. Kraken official top-of-book/depth probe returned HTTP 200, a current snapshot only. The historical workspace does not infer past order books or liquidation coverage from it. Rights and sampling need separate approval. |

Where the connection received CONNECT 403, Cloud policy blocked TLS establishment to the destination. The probe does not establish upstream authentication, geographic eligibility, rate limits, historical availability or permission. No alternate proxy, credentials or domain workaround was used. The documented publisher scopes still govern storage and downstream research. Raw files, manifests and the prospective journal remained local.

### Deferred prospective collection contract

A future explicitly enabled collector must retain venue, instrument/contract, denomination, API identity, observation/publication/acquisition time, ordinal or sequence, revision, quality and permission scope. An order-book stream requires snapshot/sequence reconciliation and a marked gap upon disconnect. Liquidations remain source-observed and explicitly describe sampling. Listings and delistings need the original announcement and effect date, plus asset continuity evidence. Attention needs rights, query, region, source normalization and original availability. No continuous collector runs as part of this iteration.

## Ten-index readiness before and after

All indices retain registered mandatory components, calibration, weights, freshness and original-coverage rules. All are still withheld for predictive release.

| Index | Before | Acquired inputs and eligible historical coverage | Remaining inputs and permission | After |
| --- | --- | --- | --- | --- |
| IDX-01 Market Risk | Partial genuine price-risk subscore | Latest-revised price-risk evidence retained. New authenticated SOL/USDT daily spot slices can feed the existing venue price core | Broader concentration and eligible optional future overlay remain separate. Actual historical receipts required for strict venue replay | Partial retrospective. No new decision-time or release evidence |
| IDX-02 Euphoria | Blocked | BTC momentum, RSI, sentiment and 90 retained settled November 2026 funding timestamps. New BTC venue OHLCV aligns on 30 closes | Need longer rights-cleared aligned funding, close and BTC sentiment histories with approved common instrument context, publication and calibration coverage | Still blocked |
| IDX-03 Capitulation | Blocked | Price features and BTC sentiment retained. Thirty BTC November futures days contain taker buy/sell and turnover | Need sufficient aligned same-scope sell imbalance and compatible decision evidence. Liquidation remains optional | Still blocked |
| IDX-04 Retail Attention | Blocked | No newly admitted required historical signals | Comparable search and social attention with appropriate rights and clocks. Small-order turnover is optional and cannot establish identity | Still blocked |
| IDX-05 Institutional Flow | Blocked | No newly admitted ETF flow or CFTC history | Verified net ETF flows relative to AUM and eligible CFTC positioning, with release and revisions | Still blocked |
| IDX-06 Leverage Fragility | Blocked | Retained funding, one positioning day and 30 aligned spot/perpetual close pairs per BTC/ETH | Sufficient synchronized funding, quantity and premium plus executable depth under source permissions | Still blocked |
| IDX-07 Macro Risk | Blocked | Existing latest-revised inflation acceleration, real yield, unemployment and liquidity source material retained | Complete calibrated coexistence of mandatory components and published vintages. ALFRED Cloud acquisition blocked | Still blocked |
| IDX-08 Liquidity Stress | Blocked | Earlier peg references retained. Current depth reachability probe only | Synchronized admissible bid/ask, comparable executable depth and peg deviation across required historical windows | Still blocked |
| IDX-09 Market Breadth | Blocked | Three market acquisition lanes validate spot OHLCV | Registered minimum dated universe, reliable listings/delistings, sector participation and price coverage. Three trading pairs are insufficient | Still blocked |
| IDX-10 Sentiment Divergence | Partial genuine BTC retrospective | Existing BTC-oriented sentiment and momentum remain available | Actual as-of evidence on both lanes required. No extrapolation to ETH or SOL | Partial retrospective. No new decision-time or release evidence |

## Next research protocol

`matched-validation-frozen-v3` retains the earlier calendar split, embargo and loss functions. Pin the asset, denomination, venue, horizon, decision mode, permitted source/version set, calibration window, candidate-family budget, support rule and comparison methods before collecting subsequent outcomes. Optimize only inside the training and validation interval. Record missing test windows as blocked rather than exchanging dates or adapting the feature set. Report matched date counts, daily-equity risk and individually supported regime slices, plus the full multiple-test budget. Freeze a separate prospective calendar before accessing new outcomes. No previously viewed cohort is treated as untouched. No new predictive performance result is asserted here.

## Engineering verification

The reviewed head reproduced 477 passing tests. Seven adversarial fixtures reproduced the review findings before the changes. Subsequent fixtures passed for interrupted download and resumption and ALFRED key redaction and production import. Local pytest passed 486 tests with the unchanged dependency lock. The locked dependency audit reported no known vulnerabilities. Exact-head matrix and browser artifacts are recorded with PR #12. Genuine network receipts and synthetic fixtures have separate evidence above.
