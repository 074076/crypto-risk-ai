# Known issues and risks

This record tracks research and delivery limits identified in Phase 00 and remaining gaps in the Phase 01 implementation.

| Priority | Limitation or risk | Impact and next check |
| --- | --- | --- |
| High | Cloud proxy restrictions still apply to additional provider endpoints. | CoinLore REST and Kraken WebSocket connectivity were verified. Confirm connectivity and applicable terms separately before enabling any other endpoint. |
| High | Public access, zero cost and redistribution have separate requirements. | Review each dataset's storage, display, derivative and export rights before use. Coin Metrics archive data is noncommercial under its stated terms. Keep unapproved data out of the repo and UI. |
| High | Long-run coverage varies by venue and market. | Verify closed bars, pricing currencies, outages, contract specifications, history depth, rate limits and delistings. Keep source and partial coverage visible. |
| High | Expensive or incomplete institutional, liquidation and holder datasets. | Evaluate disclosure- and contract-specific coverage. Leave unavailable fields explicit. Avoid interpreting whale transfers, fund AUM or venue-specific proxies as definitive behavior. |
| High | Point-in-time data can be lost in backfills or revisions. | Preserve versions and evidence timestamps. Exclude unsupported vintages from historical simulations. Test joins across chronological boundaries, incomplete periods and confirmation delays. |
| High | Portfolio data and file uploads require isolation and validation. | Plan size limits, redaction, approved schemas, CSV export safety and independent session storage before accepting user uploads. Review public multi-user hosting in Phase 12. |
| Medium | Overlapping observations, multiple comparisons and nonstationary markets. | Define research windows ahead of time, use dependence-aware estimates and compare out of sample with simple baselines. |
| Medium | DuckDB single-writer assumption limits deployment shapes. | Test contention and transaction boundaries in Phase 01. Reassess operational design using measured usage before multi-worker deployment. |
| Medium | Coverage gaps for Nifty 50, tradable macro benchmarks, official holdings and some historical crises. | Verify legally usable, timestamped series and primary sources during their owning phases. Keep gaps visible when the zero-cost constraint rules out a reliable source. |

Review follow-ups remain open until their owning phase supplies evidence. Verify approved downstream data coverage, candidate rights and sample floors before exposing dependent features. Test revision replay, retractions and correction ordering before relying on historical snapshots. Validate research hypotheses and severity-ranked controls before public deployment. [Coverage gates](ROADMAP.md#data-coverage-gates) · [Research framework](RESEARCH_FRAMEWORK.md) · [Threat model](THREAT_MODEL.md)

See [provider evidence](DATA_SOURCES.md) and [research assumptions](METHODOLOGY.md).

## Phase 01 verification limits

- **Scoped local closure.** The founder accepts genuine, automatically refreshed CoinLore quotes and historical data as the zero-cost local baseline. Independent review at `dd41b62d40e31537b782a5f48c2fb4dc3cadaa83` confirmed [CI run 48568480947](https://github.com/074076/crypto-risk-ai/actions/runs/48568480947) with 97/97 tests on all three environments, passing Ruff and format checks, and no known vulnerabilities reported by the locked audit. Kraken streaming is technically verified, with third-party app permissions still unresolved. See the [Windows live procedure](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke).
- The Phase 01 app supports BTC/USD spot daily only. BTC/ETH valuation, multiple timeframes, actions and point-in-time universe coverage have unmet C2–C5 gates.
- The first database has a coordinated single writer. Stop the app before another process uses the same database for backup, restore or smoke testing. Public or multi-user deployment needs a separate review.

### Review correction limits

- Schema v2 carries forward legacy receipts and their evidence. The verified recording frontier for imported v1 receipts starts at migration. Their previous commit order is not independently recoverable. Revalidate ambiguous previously accepted values against an approved source.
- Provider quota coordination covers processes that share one local data directory. Separate directories, computers, or deployments need operational coordination before relying on a shared upstream quota.
- Coverage eligibility describes the integrity of the requested grid. It does not establish live approval, valid statistical samples, point-in-time universe membership or readiness for any Phase 02 metric.

## Current live market evaluation limits

- CoinLore current and historical REST connectivity is working in the selected Cloud. Kraken REST comparison also worked. Kraken WebSocket streaming passed on the new allowlist. The earlier Binance WebSocket probe was denied.
- CoinLore records reference snapshots every few minutes and 365 closed daily bars. Intraday candles, longer VaR-ready samples and streaming are not supported by this evaluation.
- Public deployment, durable retention, AI processing and authorized real-time streaming remain separate gates. Unsupported uses stay disabled. PR #2 remains open, and merge and Phase 02 await explicit founder authorization to merge. Cache expiry is enforced on access and the process holds no persisted provider values. Hosting, distributed coordination and continuous uptime are unverified.

## Phase 02

- Full C2 needs 365 overlapping returns. CoinLore's 365-bar ceiling yields at most 364. Both empirical tail levels are currently unavailable on observed history.
- Local UI benchmarks are BTC and ETH. Arbitrary benchmarks or broader observed asset history need a vetted data input and catalog. Historical FX and intraday flow anchors have no approved local source.
- Session portfolio data is temporary unless the user explicitly exports a ledger CSV. A public account system and its security review remain separate.
- Current assumptions cannot reconstruct a prior fee mark or FX conversion. Historical third-asset fees and non-USD settlements require an eligible transaction-time close or a separately entered dated assumption.
- SLSQP estimates depend on sample means and covariance. Joint daily resampling omits serial dependence. The local reference feed supports retrospective research.
- Phase 02 independent financial review is pending. [Coverage](docs/PHASE_02_DATA_COVERAGE.md) · [Validation](docs/PHASE_02_VALIDATION.md)

### Phase 02 independent review follow-up

The workspace now accepts exact-timestamp historical assumptions and can replay eligible observed BTC and ETH closes for transaction reconciliation. Observed historical FX, intraday performance anchors, additional eligible assets, benchmark-relative attribution and configurable benchmarks outside BTC/ETH remain unavailable. Multi-asset Sharpe beyond the two-asset analytical case is a qualified candidate. The Coin Metrics archive meets structural length thresholds but its use and methodology remain separate from approved app data. [Remediation](docs/PHASE_02_REMEDIATION.md)

## Phase 03 technical research

The active CoinLore feed supplies neither approved 90-day intraday data nor trades. Latest observed daily coverage yielded 51 complete weeks. Weekly indicators with longer warm-up remain unavailable. Retrospective provider receipts do not establish historic execution opportunity. Market-structure and liquidity labels describe price geometry. [Data coverage](docs/PHASE_03_DATA_COVERAGE.md)

### Phase 03 review follow-up

C3 intraday coverage is scoped to the opt-in Binance Vision local noncommercial Spot USDT series. No fiat-USD intraday or eligible trade feed is configured. A rolling start can reseed indicators and make prior signal IDs inapplicable to the new study window.

## Phase 04 behavioural research

Cloud provider access blocks genuine sentiment validation. CoinLore permits 365 daily marks in this workflow and cannot satisfy the disjoint-window floor at 90 or 180 days. Direct behavioural measurements, verified historical execution and held-out predictive claims remain unavailable. [Coverage](docs/PHASE_04_DATA_COVERAGE.md)


## Phase 04 follow-up

Cloud denies the Alternative.me API before the provider sees the request. Imported data carries user-attested historical provenance. Coin Metrics dated price archive sampling and release semantics remain unverified for Phase 04 studies. [Remediation](docs/PHASE_04_REMEDIATION.md)

## Phase 05 limits

Cloud denies the tested futures and institutional data hosts before reaching the providers. The Spot sample covers one venue and two USDT instruments. Current trade samples do not establish retail populations. Forced-order coverage, actual leverage, independently comparable ETF flows and institutional publication histories remain unverified. [Coverage](docs/PHASE_05_DATA_COVERAGE.md)

## Phase 05 remaining observed-data limitations

Broader Binance funding and OI coverage, CFTC vintage release clocks, ETF and treasury disclosures, verified liquidation continuity, independent retail attention and SOL-specific metadata remain unverified. The runbook lists the official candidate archives and CFTC export for a founder-assisted import. [Founder-assisted source downloads](docs/PHASE_05_RUNBOOK.md#founder-assisted-official-files)

## Phase 05 boundaries after archive import

November funding and futures candles and November 30 positioning are verified for the supplied BTC and ETH scope. Adjacent OI archive dates, compatible marks, CFTC source and release evidence, ETF and treasury disclosures, verified liquidation continuity and SOL-specific metadata remain open. [Additional official inputs](docs/PHASE_05_RUNBOOK.md#additional-inputs-for-daily-oi-and-cftc)

## Phase 06 unavailable observations

The delivered SOL Community file lacks network quantities. DeFi and issuer data, complete large-transfer and exchange labels, per-chain utilization, BTC work history and complete UTXO references need additional permission and coverage. None of these gaps resolves the Phase 05 institutional, funding access or daily OI limitations. [Exact founder-assisted source checklist](docs/PHASE_06_RUNBOOK.md#remaining-founder-assisted-inputs)

## Phase 06 remaining provider gaps

Coin Metrics now has verified source definitions for reported BTC hash rate and MVRV. Direct difficulty and standalone realized cap fields are absent. SOL network, economic stablecoin aggregation, DeFi TVL permissions and actual endpoint payloads remain separate acceptance gates. [Review evidence](docs/PHASE_06_REMEDIATION.md)

## Phase 07 coverage limitations

Cloud proxy denies the tested official endpoints for policy rates, CPI, economic vintages and many traditional and geopolitical sources. Founder-supplied Treasury yields and ECB change dates support retrospective description. Their historical publication clocks remain unverified. Verified legislative coverage is limited to three US bills. A single WDI release archive cannot establish historical release vintages. The SOL reference archive contains seven closes. Cross-asset and benchmark comparisons are descriptive. [Coverage and founder imports](docs/PHASE_07_RUNBOOK.md)

See the [remediation coverage and import checklist](docs/PHASE_07_REMEDIATION.md) for the current Phase 07 blocked sources and the limits on credit, risk-off and regulatory conclusions.

Phase 07 latest-revised CSVs are withheld from point-in-time research. Sparse SOL, vintage coverage, BoJ, RBI, credit, traditional market prices and wider geopolitical data remain unresolved. [Phase 07 genuine validation](docs/PHASE_07_GENUINE_VALIDATION.md)

Phase 08 wider crisis chronology, traditional-market prices, historical credit exposures, synchronized benchmark recovery and SOL paths remain unavailable. Where founders can retrieve official documents, the exact source checklist is recorded. [Phase 08 coverage](docs/PHASE_08_DATA_COVERAGE.md) · [Runbook](docs/PHASE_08_RUNBOOK.md)

Phase 09 broad historical listings, representative global coverage, extended SOL paths, official institutional flows, retail attention, synchronized depth and release vintages remain limited. The local preview answers only supported routes. [Phase 09 coverage](docs/PHASE_09_DATA_COVERAGE.md)

Genuine broad listings, continuous SOL history, compatible derivatives overlap, institutional and retail evidence, execution liquidity, macro vintages and public event source licensing still gate coverage. [Prioritized source checklist](docs/PHASE_09_RUNBOOK.md#prioritized-founder-assisted-source-checklist)

Phase 10 release remains blocked by historical vintages and listing coverage, execution rights and liquidity, broader event-family and confounder coverage, and independent asset-specific review. [Phase 10 data coverage](docs/PHASE_10_DATA_COVERAGE.md)

## Automatic acquisition coverage gaps

Cloud CONNECT denials still affect Binance derivatives archives, Alternative.me and the official FRED graph routes. No demonstrated compatible keyless alternative provides equivalent current research input for these blocked lanes. ALFRED vintage coverage, institutional flow, attention, executable depth, and dated asset universes remain incomplete. Scheduled prospective data collection requires the owning phase and documented publisher terms. These gaps do not require a founder-operated import. [Current coverage](docs/PHASE_10A_AUTOMATIC_PUBLIC_DATA.md)

The Phase 10 closure audit distinguishes automatic intake and scoped historical validation from blocked original inputs, validation gates and planned continuous operations. [Exact limits and endpoint diagnostics](docs/PHASE_10_CLOSURE.md)

## Phase 11C outstanding gates

The Cloud runtime applies a restricted outbound policy. Kraken OHLC is reachable with unresolved application permissions. Twenty-one genuine reference histories provide descriptive coverage, while breadth still requires dated, survivorship-qualified membership and sector data. The documented two-host settings change enables the next automatic attempt on already approved lanes. [Source results](docs/PHASE_11C_REMEDIATION.md) · [Blocker register](docs/PHASE_11C_BLOCKERS.md)

## Phase 11D limits

The original sentiment API and Binance Vision archive host are reachable in the active Cloud environment. Broad venue coverage, original macro release clocks, executable depth, verified institutional disclosures and scientifically eligible decision-time experiments remain open. [Current evidence and scope](docs/PHASE_11D_REMEDIATION.md)

Phase 11E verifies a native 90-day OI component and archived liquidity distance bands. A synchronized executable book, SOL derivatives specification, qualified macro and institutional vintages, and dated breadth remain unverified. [Exact limits and minimum authorized hosts](docs/PHASE_11E_CLOSURE.md)

## Phase 12 operating limits

The continuous archive and sentiment routes observe publisher schedules. Archive bars are delayed and publication time is unknown. Original Anza release metadata tracks client software publication. Supported in-app alerts cover user-selected delayed daily Spot returns. Live executable depth, derivatives, expanded verified public events, matured independent prospective cohorts and stage-by-stage live timing retain their original evidence gates. A local installation pauses when the collector or machine stops. [Detailed acceptance evidence](docs/PHASE_12_IMPLEMENTATION.md)

The Phase 12A Spot feed uses paced public REST polling and completed minute bars. Binance USD-M returned publisher HTTP 451. Observed government bulletins carry original RSS timestamps, while series vintage clocks and wider event relevance need further evidence. Device-level mobile validation remains open. [Phase 12A evidence](docs/PHASE_12A_REMEDIATION.md)
