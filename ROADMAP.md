# Development roadmap

The [product vision](PRODUCT_VISION.md) defines the full scope. The [requirements matrix](REQUIREMENTS.md) maps each capability to its owning phase, inputs, and tests. Deliver one reviewed development phase at a time. The dependencies below describe which software or data contracts a phase consumes. Human approval of the preceding phase is required before the next phase begins. Live capability requires a permitted provider, measured coverage, and a documented successful smoke check. If access or rights block a capability, mark it unavailable and record the exception for human review.

## Milestones and acceptance gates

| Phase | Milestone and dependencies | Acceptance evidence |
| --- | --- | --- |
| **00 — Architecture and research** | Reviewable design baseline from the initial checkout. | Preserve the original vision byte for byte. Create the ten permanent project documents. Define module and temporal contracts, source screening and limitations, financial conventions and all gates below. Validate traceability, document links, scope, formula examples, provider evidence and a clean branch diff with the [Phase 00 validation procedure](docs/PHASE_00_VALIDATION.md). Commit on `phase-00/architecture-and-planning` and submit a PR to `main` for human review. |
| **01 — Core infrastructure** | Installable Python app, data registry, storage, refresh and minimal market page. Uses Phase 00 design. | From a clean checkout, install documented dependencies, run deterministic Pytest/CI and launch Streamlit. Persist and read closed BTC/USD candles through the real provider adapter and DuckDB, then display values, source and freshness. Verify one permitted live request and record coverage. Test a separately labeled offline fixture route, repeated ingestion, invalid/duplicate timestamps, partial and closed bars, rate limits, timeout, bad schema, retry exhaustion, rollback, stale cache and unavailable states. Record licensing and any alternate feed decision. |
| **02 — Quantitative finance** | Portfolio accounting, performance and risk. Consumes Phase 01 instrument/price contracts. | Manual entry and valid CSV import produce reconciled quantity, cost basis, cash, allocation and benchmark reports. Reject malformed files. Test all portfolio and risk formulas against independent examples including TWR/MWR, attribution, VaR/ES, risk contributions, missing marks, zero denominators, fees, cash flows, calendar alignment and currencies. Verify optimizer constraints and seeded scenario reproducibility for efficient frontier, min variance, risk parity, max Sharpe and Monte Carlo. |
| **03 — Technical analysis and price action** | Chart indicators and configurable market structure. Consumes Phase 01 normalized bars; trade-dependent metrics need approved trade data. | Display selectable candles and indicators with disclosed settings and warm-up. Compare numerical indicators to references. Test synthetic pattern boundaries and confirmation times with future data appended. Verify no repainting in historical signals, and make trade-dependent measures unavailable when required coverage is absent. |
| **04 — Investor psychology** | Fear and Greed research, behavioral proxies and cycle interpretations. Consumes Phase 01 price history and optional Phase 03 features. | Validate published sentiment data and attribution, latest classifications, historical changes, BTC/ETH divergence and extreme durations. Verify the 7/30/90/180-day cohorts, lag alignment, sample size, return and drawdown statistics, overlap treatment and uncertainty. Display evidence for and against each defensible behavioral proxy; label unsupported phenomena as unavailable. |
| **05 — Retail and institutional intelligence** | Derivatives, fund flows and participant proxies. Consumes Phase 01 provider/time contracts and Phase 04 evidence conventions. | Verify permitted candidate endpoints and exact retained coverage for funding, OI, ratios, basis, ETF and filing data. Verify publication lag and contract multiplier conversions on fixtures. Reconcile fund-flow methods against disclosed examples, distinguish AUM from flows, and test divergence and restricted/missing-source cases. Keep unsupported leverage distributions and liquidation statistics unavailable. |
| **06 — Blockchain intelligence** | On-chain, mining, stablecoin and DeFi research. Consumes Phase 01 contracts. | Verify approved coverage and units for each integrated dataset, timestamps, deduplication, stale data, revisions or chain reorganizations where relevant. Check cross-chain stablecoin treatment and lockup/liquidity definitions. Disclose address, wallet attribution and holder metric limitations. |
| **07 — Global macroeconomics and geopolitics** | Vintages, cross-asset comparisons and verified event timelines. Consumes Phase 01 data contracts and Phase 02 alignment conventions. | Confirm release/vintage joins with revised fixtures. Run cross-calendar correlation and regression checks against independently calculated cases. Validate event chronology, primary citations, pre/post windows, contradictory and unconfirmed evidence, and absent vintage outcomes. Publish cross-asset coverage and usage rights. |
| **08 — Crisis intelligence** | Verified crisis catalogue and historical/hypothetical stress analysis. Consumes Phase 02 portfolio exposures and relevant price/macro data from Phases 01 and 07. | Check primary citations, chronology, asset existence, declines, recovery windows and mapped shocks. Test portfolio loss decompositions for specified crypto, depeg, rate and broad stress scenarios. Label historical versus hypothetical results and show missing exposures. |
| **09 — Research indices and market regimes** | Transparent research definitions for the ten indices and regime classification. Uses inputs from Phases 01 and 03–08 with coverage per index. | Publish input provenance, calibration windows, weights, coverage floors and sensitivity. Test bounds, deterministic point-in-time outputs, sparse data behavior and competing regimes. Compare to simple benchmarks on held-out periods and explicitly disclose any inconclusive result. |
| **10 — ML and backtesting** | Research lab for hypothesis tests and out-of-sample models. Consumes point-in-time features from Phases 01–09. | Verify chronological splits, overlapping-label purging, fit boundaries and no future fills/signals with adversarial timing tests. Test accounting and fees, slippage, funding and entry/exit timing. Produce an auditable walk-forward report including benchmark, sample sizes, calibration, uncertainty, drift and false positives. Show unavailable probabilities if evaluation is inadequate. |
| **11 — Explainable AI assistant** | Deterministic evidence reports and optional local inference. Consumes released result/evidence interfaces from previous phases. | For representative questions, verify all nine report sections and trace each claimed observation to dated evidence. Tests cover contradictions, unavailable inputs, hypothetical outcomes, citation integrity, malicious source text and correct fallback. Core reports run without a model or paid credentials. |
| **12 — Integration and public release** | Cohesive terminal, operations and release assets. Integrates all approved phases. | Build and launch from a fresh environment, pass unit/integration and end-to-end suite, check access and upload security, privacy, dependency licences and export rights, and document reproducible performance measurements and accessibility checks. Include install, contribution, code of conduct, security, source attribution, issue and PR templates, and release notes. Exercise each supported page and its missing-data view under production configuration. Map all 16 navigation areas from the vision to verified capabilities or documented release exclusions. Record the test hardware, workload, latency, memory and agreed release thresholds. Obtain explicit human release approval. |

For phase completion, record commands and actual outcomes, review relevant calculation assumptions, exercise missing data and provider errors where applicable, check compatibility and security, and document residual limitations. No runnable app or financial test suite exists in Phase 00, so the documentation and research checks are the applicable verification for this milestone.

## Data coverage gates

Phase 01 begins with one approved closed BTC/USD daily feed. Before Phase 01 handoff, report each downstream gate as passed, blocked, or out of the implementation scope for that milestone. A workstream that depends on an unmet gate stays blocked until the required data is approved and verified. Other work must stay inside the authorized phase. These are proposed minimum design gates. At release, apply the stricter of this table and the metric-specific thresholds in [methodology](METHODOLOGY.md). Review any waiver as a documented scope change.

| Gate | Applies before | Minimum coverage and verification |
| --- | --- | --- |
| C1 | Phase 01 first live path | One rights-approved venue, instrument and currency mapping for BTC/USD, daily UTC closed OHLCV. Verify recent requested dates, with gaps identified, and a live read following the provider procedure. |
| C2 | Phase 02 multi-asset calculations | BTC and ETH valuation histories in the selected base currency, or timestamped FX for each quote. Verify at least 365 overlapping daily returns for a one-year multi-asset report and at least 30 matched returns for short-window dispersion/beta reports. Apply separate tail sample floors. Publish at least 95% eligible expected dates in the declared report window, with no implicit forward fill or zero returns. Additional configurable assets pass the same per-instrument and FX checks. Support narrower single-asset or shorter eligible reports when breadth or history is lacking. |
| C3 | Phase 03 timeframe claims | Approve BTC and ETH OHLCV for the claimed venues and intervals. Target daily, 1h and 15m. Require at least 365 closed daily bars or 90 calendar days of intraday coverage per claimed interval, minimum 95% eligible expected bars across the selected window, and enough contiguous lookback for each indicator. Validate the UTC grid, missing-bar behavior, venue units and aggregation, with eligible trade-level data for volume profile. Keep unsupported timeframes and instruments unavailable. |
| C4 | Phase 04 BTC/ETH and sentiment research | Approve dated Alternative.me releases and BTC and ETH daily marks. For each 7/30/90/180-day study declare the eligible historical window, keep complete forward paths, use a common BTC/ETH comparison window and publish coverage. Minimum 30 eligible events per reported cohort plus 10 nonoverlapping observations as an initial floor for inferential comparisons. Report descriptive counts or insufficient evidence for thinner cohorts, and test the impact of date-only release timestamps. |
| C5 | Phase 10 historical simulation or predictive release | Validate dated listing/delisting and asset-action history, including failed projects and only eligible point-in-time universe membership. Require at least one documented chronological train/validation/test timeline and at least three nonoverlapping out-of-sample folds for a walk-forward claim. Require at least 95% eligible expected observations per published strategy window, eligible execution marks and enough independent outcomes for the selected inference. Pre-register power/event thresholds and use the stricter metric gates. Suppress claims if coverage or sample size fails. |

Maintain a mapping of assets to venue instruments with quote type (fiat, stablecoin or other), market type, tick/volume units, listing status, and effective and known dates. USD and USDT remain different denominations. Stablecoin parity requires observed conversion data. Retain delisted assets and failed projects in historical universes when evidence permits. Apply approved token actions and ratios at effective times, retaining predecessor/successor identity and offsets. Verify redenominations, migrations, symbol reuse, venue differences and unsupported gaps with fixtures before capabilities depend on them. Test actual intraday cadence and coverage, including partial bars and outages. Preserve original bars and use only eligible intervals when deriving larger ones.

## Open-source readiness milestones

| Owner | Delivery milestone and verification |
| --- | --- |
| Phase 01 maintainer | Reproducible install, Python support range, pinned dependency resolution and CI from a clean checkout. Deliver contributor setup, initial issue/PR templates and a dependency licence inventory. |
| Each phase maintainer | Update source attribution and rights at first use. Add reproducible research examples and seek an independent reviewer for new financial methods. Record assumptions, independent expected results and outstanding review decisions in the phase PR. |
| Phase 12 release maintainer | Publish final contribution guidelines, code of conduct with reporting path, security disclosure policy and maintained issue/PR templates. Re-audit dependency and dataset licences/attribution, assign and document a version/tag and release notes, and verify installation and reviewer evidence from a fresh checkout. Publish only verified community or adoption claims. |

## Vision coverage

| Original sections | Where to follow the work |
| --- | --- |
| 1–3, 22–26 | Phase 00 establishes governance and design. Phase 01 establishes build and test tooling. Phase 12 completes integration and community/release requirements. |
| 4, 20 | Phase 01 establishes the market view and provider layer. Expand breadth and aggregate coverage as datasets pass review, especially in Phases 05, 06 and 09. |
| 5, 6, 8 | Phase 03 technicals; Phase 04 investor psychology and sentiment studies. |
| 7, 9, 10 | Phase 05 retail/institutional and derivatives; Phase 06 on-chain. |
| 11–14 | Phase 02 portfolio and risk; Phase 07 macro and geopolitics; Phase 08 crisis catalogue and portfolio stress research. |
| 15–19, 21 | Phases 09–11 regimes, experimental indices, backtesting, ML and assistant. UI grows with working modules and is completed in Phase 12. |

## Phase status

Phase 00 was approved and merged in PR #1. Phase 01 is independently verified and founder-accepted for scoped local use with genuine, automatically refreshed CoinLore prices and eligible historical data. The [closure record](docs/PHASE_01_VALIDATION.md#phase-01-final-closure) records 97/97 passing tests on Windows Python 3.11, Ubuntu Python 3.11 and Ubuntu Python 3.12 at `dd41b62d40e31537b782a5f48c2fb4dc3cadaa83` in CI run 48568480947. C2–C5 retain their original coverage requirements. PR #2 has merged. Coverage remains a separate gate for each Phase 02 output.

## Phase 01 handoff

This is the original handoff sequence from the approved planning baseline. See [project status](PROJECT_STATUS.md#phase-01--core-infrastructure) for Phase 01 outcomes.

1. Add a `pyproject.toml` with Python 3.11+ and Phase 01 dependencies, a reproducible dependency install, `.env.example` for supported settings without secrets, and documented clean-environment launch and test commands.
2. Implement shared asset, instrument, observation and dataset models with the versioning contract. Add validated candle parsing, DuckDB storage and migrations, idempotent ingestion, and source/freshness queries. Test the storage contract with temporary databases.
3. Review Coinbase Exchange BTC/USD daily-candle access and terms, authorize only the required endpoint host, and verify a live request. If this fails, apply the same gate to Kraken. Document limits, freshness, attribution, and export rights. Implement bounded timeouts and retries, cache policy, typed failures and source-specific provenance.
4. Record subsequent BTC/ETH, timeframe and historical data coverage against C2–C5. Create the minimal Streamlit market page using the real data path with freshness and unavailable display states. Provide a separately labeled deterministic fixture workflow. Add offline CI, optional live smoke checks, and verify a functional launch.
5. Record accepted and blocked results in the permanent docs and submit the Phase 01 branch for review. Phase 02 requires explicit founder authorization to merge and the applicable portfolio coverage gate.

Release and later analytical milestones retain their individual acceptance gates. See [project status](PROJECT_STATUS.md) for current evidence and [known issues](KNOWN_ISSUES.md) for explicit blockers.

### Phase 01 review gate

Offline review includes delayed acquisitions, same-time conflicts, frozen replay, quarantined revalidation, provider-wide cooldown and reconstruction of 2,001 synthetic daily prices across multiple receipts. The C1 scoped local-use baseline is accepted. The [remediation report](docs/PHASE_01_REMEDIATION.md) documents the prior review evidence. Production permissions remain separately gated. C2–C5 retain their original coverage requirements.

### Scoped local acceptance and separate gates

The mandatory zero-cost policy remains in force. The founder accepts the CoinLore local REST baseline with genuine automatic updates and verified BTC/ETH historical coverage. Kraken streaming is technically verified and will be preserved. Applicable third-party application permissions remain unresolved, so unsupported uses stay disabled.

Public deployment, durable data retention, AI processing and authorized real-time streaming remain separately tracked in the [provider permission matrix](docs/LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix). The [shared daily intelligence supplement](docs/DAILY_INTELLIGENCE_VISION.md) preserves the existing phase order.

## Phase 02 review gate

Phase 02 starts from the merged Phase 01 baseline `4e9dcb9baa328ed4a6fc87f54c346290e3ca5aa8`. Accounting, statistical calculations and the local portfolio workspace are in independent review. Genuine short-window data works. Full one-year C2 and historical tail floors remain unmet. Phase 03 awaits founder approval and its own prerequisites. [Phase 02 coverage](docs/PHASE_02_DATA_COVERAGE.md)

### Phase 02 independent review follow-up

The Phase 02 PR is in independent re-review after the v2 corrections. The data gate remains separate. CoinLore lacks one adjacent daily return for full C2 and does not support the approved historical tail floors. Founder approval remains required before merge or further phases. [Coverage](docs/PHASE_02_DATA_COVERAGE.md)

## Phase 03 technical research

Phase 03 implements and tests the Phase 03 research workspace against the merged Phase 02 predecessor. Verified BTC/ETH daily observations meet the daily C3 subgate. Intraday history and trade-level volume research remain unfulfilled. Observed weekly aggregation uses only complete weeks and applies each indicator warm-up. Acceptance requires independent review. Phase 04 remains pending.

### Phase 03 review follow-up

Phase 03 independent-review remediation verifies the intraday C3 subgates for the scoped Binance Vision Spot USDT pairs. Fiat-USD intraday, trade-derived volume profile and release rights remain separate. [Coverage](docs/PHASE_03_DATA_COVERAGE.md)

## Phase 04 investor psychology and sentiment research

Phase 04 starts after the repository owner merged PR #4 at `123c9eae4c5b670287476dd26c86ff5a98e62f8b`. The preceding technical acceptance covers scoped local CoinLore daily/weekly and opt-in Binance Vision Spot USDT research. The Phase 04 review branch implements the research and enforces C4. Direct sentiment acquisition, full C4 and formal inference remain gated. The later historical import evidence is recorded below. Phase 05 remains pending. [Phase 04 coverage](docs/PHASE_04_DATA_COVERAGE.md)


## Phase 04 review follow-up

Review corrections preserve the 30 eligible outcome and 10 nonoverlapping outcome floors and distinguish observed episodes from experimental interval assumptions. Genuine source and archive timing gates remain open. Phase 05 is pending. [Remediation](docs/PHASE_04_REMEDIATION.md)

Genuine historical validation is now documented for the founder-supplied Alternative.me archive. Partial retrospective eligibility does not close the live, longer-horizon or formal-inference gates. [Genuine validation](docs/PHASE_04_GENUINE_VALIDATION.md)

## Phase 05 scoped review

The owner-merged Phase 04 tree is the approved baseline. Phase 05 validates research calculations and releases scoped local Spot activity. Observed derivatives and institutional claims remain gated by source access, permissions and coverage. Earlier C1–C4 statuses retain their original scope. Phase 06 remains pending. [Phase 05 coverage](docs/PHASE_05_DATA_COVERAGE.md)

## Phase 05 remediation and downstream validation

Phase 05 is ready for a fresh independent technical review when its remediation checks complete. Observed derivatives, CFTC and ETF validation remain open. Phase 10 and final release require the BTC, ETH and SOL evidence and evaluation specified in the permanent validation record. [Phase 05 remediation](docs/PHASE_05_REMEDIATION.md) · [Predictive validation requirements](docs/BTC_ETH_SOL_PREDICTIVE_VALIDATION.md)

## Phase 05 genuine historical follow-up

Founder-supplied BTC and ETH derivatives archives and matching direct Spot coverage passed scoped historical validation. Institutional disclosures, daily OI boundaries and real-time derivatives remain open. BTC, ETH and SOL predictive validation remains a Phase 10 and final-release gate. [Genuine archive validation](docs/PHASE_05_GENUINE_VALIDATION.md)

## Phase 06 scoped review

Phase 06 adds historical on-chain network and fee intelligence, Ethereum stablecoin contract research and connected retrospective evidence. Coverage and rights remain specific to each metric. The BTC, ETH and SOL predictive test remains a Phase 10 and final-release gate. [Phase 06 coverage](docs/PHASE_06_DATA_COVERAGE.md) · [Predictive readiness requirements](docs/BTC_ETH_SOL_PREDICTIVE_VALIDATION.md)

## Phase 06 independent review follow-up

Remediation adds point-in-time archive replacement, a reconciled retrospective benchmark and per-metric calendar coverage. Observed BTC hash rate and MVRV advance the historical scope. Independent review and the Phase 10 predictive validation gate remain open. [Review evidence](docs/PHASE_06_REMEDIATION.md)

## Phase 07 local research milestone

The Phase 07 review scope covers verified historical fiscal and economic growth workspaces, US legislative records, retrospective BTC and ETH reaction research, and vintage-aware calculators with deterministic validation. Full global policy, release-vintage and traditional-market acceptance is pending. Earlier gates and the [BTC, ETH and SOL predictive-validation requirement](docs/BTC_ETH_SOL_PREDICTIVE_VALIDATION.md) still apply. Phase 08 requires separate approval.

Phase 07 scoped historical macro validation is available for independent review. Point-in-time release evidence, SOL sample depth and wider provider coverage remain open. [Phase 07 genuine validation](docs/PHASE_07_GENUINE_VALIDATION.md)

Phase 08 is in scoped independent review after the merged Phase 07 baseline. The local lab supplies crisis records, retrospective price paths and explicit frozen-value stress. Wider primary source and traditional-market coverage are pending. Phase 09 requires separate approval. [Phase 08 validation](docs/PHASE_08_VALIDATION.md)

Phase 08 is accepted and merged. Phase 09 enters scoped review with market aggregation, indices, regimes and a local conversational preview. Market-wide, decision-time and predictive gates remain separate. [Phase 09 validation](docs/PHASE_09_VALIDATION.md)

The founder-approved event intelligence extension adds Phase 10 incident and anomaly research, Phase 11 evidence-backed event explanation and Phase 12 continuous monitoring and alert operations. Existing phases and acceptance gates remain in force. [Event requirements](docs/REAL_TIME_EVENT_INTELLIGENCE_REQUIREMENTS.md)

Phase 09 is merged at the approved tree. Phase 10 implements scoped retrospective prediction research, reference-price investment comparisons and historical incident and anomaly diagnostics. C5 and the permanent per-asset release requirements remain in force. [Phase 10 methodology](docs/PHASE_10_METHODOLOGY.md)

Phase 10 remediation adds [matched retrospective feature comparisons](docs/PHASE_10_FEATURE_ABLATION.md) and an [opt-in local historical acquisition utility](docs/PHASE_10_DATA_ACQUISITION_UTILITY.md). The permanent BTC, ETH and SOL predictive-release gate remains open.

Phase 10 adds bounded decision-time reconstruction, retrospective index/regime ablation, anomaly coverage, hourly batch acquisition and immutable prospective outcome registration. C5 and predictive release remain gated. [Observed results and outstanding requirements](docs/PHASE_10_DECISION_RESEARCH.md).

Phase 10A adds receipt-consistent SOL research and prospective records, validation-only family selection, daily-equity drawdown, regime and multiple-test diagnostics, and a zero-mandatory-cost local acquisition manager. All existing predictive and index gates remain in force. [Remediation, coverage and acquisition instructions](docs/PHASE_10A_REMEDIATION.md).

## Automated data acquisition

Phase 10A introduces a keyless, publisher-approved acquisition workflow in the local app. Maintain provider attribution and admission policy, expand compatible keyless histories first, and carry remaining vintage, depth, liquidation, and demographic coverage gaps into their approved research and prospective collection phases. None requires a founder-operated download. [Genuine evidence and gaps](docs/PHASE_10A_AUTOMATIC_PUBLIC_DATA.md)

Phase 10 closure provides a versioned evidence packet and automatic capability reassessment for the active research view. Phase 11 consumes the authorized observations and missing-input contract after approval. Phase 12 retains prospective depth and continuous monitoring. [Phase 10 closure and dependencies](docs/PHASE_10_CLOSURE.md)

Phase 11 adds local evidence-backed financial briefings, documented publisher event review and permission-aware report rendering. Phase 12 retains always-on collection, notifications, independent operational latency validation and deployment. [Phase 11 evidence and boundaries](docs/PHASE_11_IMPLEMENTATION.md)

Phase 11C extends the approved archive lane and adds matched multi-asset price and network research, event relevance and portfolio replay attribution. Phase 12 retains permissioned original publisher feeds, executable depth with sequence integrity, alerts and continuous event timing validation. [Scope and handover](docs/PHASE_11C_REMEDIATION.md)

Phase 11D adds verified automatic sentiment and derivatives history and private receipt-indexed archive queries. Original publication vintages, executable depth, independently eligible event and predictive cohorts, and continuous production monitoring retain separate gates. [Phase 11D handover](docs/PHASE_11D_REMEDIATION.md)

Phase 11E retains the original EVT and predictive gates and documents the remaining independently verifiable publisher, data rights, liquidity and real-time operational work. [Scoped completion and Phase 12 boundary](docs/PHASE_11E_CLOSURE.md)

### Phase 12 operating review

Review the independent local collector, five source lanes, alert lifecycle and daily briefing in the Phase 12 draft. Complete live-source, independent operational, licensing and scientific gates against the unchanged register. [Phase 12 operating evidence](docs/PHASE_12_IMPLEMENTATION.md)

The Phase 12A review adds an optional private mobile companion and local operational repairs. Device validation on an authorized tailnet, executable liquidity coverage, and independent data and event performance gates remain in the Phase 12 register. [Private iOS guide](docs/IOS_ACCESS_GUIDE.md) · [Fixed register](docs/PHASE_11C_BLOCKERS.md#phase-12a-disposition)
