# Architectural decisions

The following proposals are recorded in Phase 00 for human review. Supersede a decision with a dated entry when measurements or requirements change it.

| ID | Decision and rationale | Revisit when |
| --- | --- | --- |
| ADR-001 | Use a modular Python 3.11+ application with Streamlit and Plotly for the UI. Keep analytics and data independent of Streamlit so tests and research scripts can call the same logic. Add dependencies when their owning feature requires them. | Measured interaction, accessibility or hosting requirements exceed the selected UI runtime. |
| ADR-002 | Use local DuckDB with a single coordinated writer for the first release of the data layer. Range scans and analytical queries fit the terminal, and the local file avoids operating a service. Keep storage behind an interface and test transactions and migrations. | Multiple processes must write concurrently, or data volume and operational measurements justify separate ingestion and more scalable serving. |
| ADR-003 | Start with reviewed BTC/USD daily spot candles. Evaluate Coinbase Exchange first and Kraken as a source-specific alternate. Market type, venue and quote currency remain part of identity. Same-symbol cross-venue data can be compared with disclosed coverage. | Licensing, geography, endpoint retention or freshness prevents a provider from meeting the first milestone. |
| ADR-004 | Use explicit observation, publication, availability and retrieval times, plus source revisions and methodology versions. Historical cutoffs and immutable evidence references are required for defensible research. | New datasets expose ambiguous time precision or require a conservative dataset-specific policy. |
| ADR-005 | Keep deterministic tests offline and use separate, opt-in live provider checks. The standard test suite should have reproducible data and negative paths regardless of keys or network policy. Live deployment still requires a successful permitted smoke test. | An adapter changes, coverage decays, or a provider changes access or terms. |
| ADR-006 | Use three product origins for research display: observed, hypothetical and unavailable. Keep synthetic test data segregated, including in demo workflows. Degrade visibly on incomplete or stale evidence. | Results need an additional domain-specific quality dimension, which must preserve the origin distinction. |
| ADR-007 | Start with a deterministic evidence narrative. Keep any local model optional, restrict it to provided evidence, and validate source links and output structure. A default installation has no paid API or model requirement. | Phase 11 has evidence that local inference adds reproducible value over the deterministic version. |
| ADR-008 | Keep portfolio data private by default and source rights per dataset. MIT applies to original project code. Raw datasets, derived displays, retention and exports require separate review. | A release changes hosting, logging, collection, license or redistribution assumptions. |
| ADR-009 | Defer scaffolding, automated CI and runtime setup to their implementation phases. Phase 00 preserves the complete vision and defines contracts and gates on its own branch. | Human approval starts Phase 01. |

The complete vision retains its original cross-phase development branch suggestion. The phase-specific execution instruction governs Phase 00 and selects `phase-00/architecture-and-planning`. Use separate review branches for later phases.

## Independent review refinements

| ID | Decision and rationale | Revisit when |
| --- | --- | --- |
| ADR-010 | Refines ADR-004. Revisions are separate historical events with availability and recorded times. Identical normalized content can recur in distinct revisions. Replay uses both a research cutoff and a recorded-time cutoff or frozen snapshot. [Logical model](ARCHITECTURE.md#historical-identities-and-revisions) | Source event identifiers, licensed retention or date precision require a dataset-specific policy. |
| ADR-011 | Refines ADR-003 and ADR-005. Keep the first milestone to one BTC/USD daily feed and gate downstream coverage separately. Provider evidence and rights are independent decisions. [Coverage](ROADMAP.md#data-coverage-gates) · [Provider sign-off](DATA_SOURCES.md#provider-sign-off) | Human review changes the coverage or use case, or provider terms change. |
| ADR-012 | Use input and tail-sample release floors, independent worked examples and method sign-off. Floor compliance is an eligibility check; estimator stability and uncertainty still require review. [Methodology](METHODOLOGY.md#eligibility-accounting-and-release-conventions) | The owning phase justifies and validates a stricter method-specific rule. |
| ADR-013 | Refines ADR-007 and ADR-008. Document trust boundaries and evidence tiers before implementing analytical or hosted features. [Threat model](THREAT_MODEL.md) · [Research framework](RESEARCH_FRAMEWORK.md) | A new public deployment, external dataset, or local-model integration changes those boundaries. |

## Phase 01 implementation decisions

| ID | Decision and rationale | Revisit when |
| --- | --- | --- |
| ADR-014 | Use a single installable `cryptorisk` package with the approved logical boundaries and a locked uv install. Keep the terminal local-first during Phase 01. | Package or deployment growth warrants separate managed services. |
| ADR-015 | Approval separately gates local smoke versus production. Scope-specific database files keep locally verified data and synthetic demo data out of the production market store. Store response fingerprints instead of raw bytes. | A dataset's rights or investigation justify authorized raw collection. |
| ADR-016 | Use a 15-minute refresh cooldown, 30-hour initial candle/refresh freshness allowance, a 365-day maximum request and distinct provider histories. These are operational limits for the first daily dataset. | Live coverage evidence supports refining limits or the project adds another interval. |

| ADR-017 | Extend the recording contract with transactional sequence and immutable commit identity. Preserve v1 evidence with a migration-time frontier because legacy caller times do not establish trusted commits. | Revisit before distributed writers or shared databases. |
| ADR-018 | Confirm unversioned candles against linked acquisitions and keep unresolved conflicts distinct from missing intervals and freshness. Retain evidence while excluding disputed candles. | Revisit when a provider offers independently verified revisions or confirmations. |
| ADR-019 | Separate provider/display limits from historical query limits and use a shared local provider reservation file with persisted Retry-After. | Revisit at multi-machine deployment or when adding provider windows or quotas. |

| ADR-020 | Select CoinLore documented free attributed API for loopback-only, in-memory near-real-time evaluation. Keep current quotes and daily USD reference datasets separate and preserve provider source timestamps. | Revisit after rights review and founder streaming/polling decision. |
| ADR-021 | Use separate endpoint lanes with shared spacing and persistent provider Retry-After. Preserve exact acquisition proof independently of cached grid completeness. | Revisit with long-history or distributed quota designs. |

## Phase 02 implementation decisions

Use account-scoped FIFO, paired transfer rows, UTC daily close flow anchors, Decimal ledger arithmetic and half-even presentation. Suppress risky or undefined outputs when the declared data window, provider, sample floor or denominator fails. Use sample covariance and constrained SLSQP for descriptive optimizer estimates. Use joint daily bootstrap for conditional Monte Carlo. Keep portfolio state in the session and export only user entries. [Methodology](docs/PHASE_02_METHODOLOGY.md)

### Phase 02 independent review follow-up

Phase 02 v2 uses a bounded ACT/365 root search, precise FIFO residual allocation, strict transaction-time resolution, and explicitly retrospective historical valuation. Two-asset analytical optimizer checks and cash-inclusive scenario conventions are documented with their publication limits. [Methodology](docs/PHASE_02_METHODOLOGY.md)

## Phase 03 technical research

Use strict pivots, bar-close confirmation, an immutable prefix fingerprint and explicit event lineage for technical studies. Use SMA-initialized EMA and Wilder smoothing, UTC closed buckets, and cash-independent price research. The active CoinLore feed may only report quote-denominated OBV and relative volume. Trade VWAP and profile are gated.

### Phase 03 review follow-up

A level has one monitored excursion. An eligible close can supersede a preliminary penetration without rewriting its record. An eligible zero ATR is distinct from warm-up absence. The current summary scopes evidence to its contiguous segment.

## Phase 04 research decisions

Use conservative date-only release boundaries, immutable content fingerprints, actual first receipts and strict complete pair paths. Keep registered cohorts, exploratory statistics and cognitive constructs visibly scoped. Use a bounded moving-block bootstrap only on the chronological disjoint-window selection when its sample floors pass. [Methodology](docs/PHASE_04_METHODOLOGY.md)


## Phase 04 research admission and resampling

Use approved observed identities, cutoff-specific bar series, feature revision witnesses and strict entry clocks. Treat disjoint episode resampling as experimental and separate direct authentication from user-attested historical JSON import. [Remediation](docs/PHASE_04_REMEDIATION.md)

## Phase 05 market participation decisions

Use instrument-, quote- and denominator-specific calculations, fixed data routes, explicit research permissions, receipt-cutoff visibility and chronological revision selection. Suppress unsupported position ownership and complete-market claims. Keep official unreleased payloads outside the default application bundle. [Evidence registry](docs/PHASE_05_EVIDENCE_REGISTRY.md)

## Phase 05 research admission and availability decisions

Restricted archives use session-scoped bounded collections and explicit identity checks. Filename-only imports with no row identity require a matching companion checksum, with checksum provenance disclosed. Decision-time features gate every contributing receipt, including revisions. Current descriptive backfill uses a separately named revised snapshot. [Methodology and limits](docs/PHASE_05_METHODOLOGY.md)

## Phase 06 archive boundaries

Use fixed Coin Metrics Community CSV routes and independently verified source pins. Use current scope and receipts for descriptive comparisons. Do not treat a provider completion clock as publication. Keep bridged economic aggregation and similarly named holder or mining metrics behind explicit methodology and completeness gates. [On-chain evidence rules](docs/PHASE_06_EVIDENCE_REGISTRY.md)

## Phase 07 data and timing decisions

Use direct publisher archives for the verified local scope and attested imports for registered official contracts. Use the next publisher-local midnight for date-only action or release bounds and the subsequent eligible market close for event entry. Suppress ambiguous snapshot omissions. Keep published-vintage reconstruction and proof of recorded application receipt separate. [Methodology](docs/PHASE_07_METHODOLOGY.md)

Phase 08 keeps historical mark replay and hypothetical scenario assumptions distinct. It requires exact canonical historical mappings and withholds complete portfolio results if any position remains unmapped. Source receipt clocks are independent of public milestones. [Phase 08 methodology](docs/PHASE_08_METHODOLOGY.md)

Phase 09 uses bounded, versioned rules and past-only calibration. Research snapshots do not contain outcome labels. The assistant is deterministic and read-only until a separately assessed Phase 11 integration. [Evidence contract](docs/AI_EVIDENCE_AND_DECISION_SUPPORT_CONTRACT.md)

Phase 09 explicitly separates date-aware calibration, asset price-risk scope, partial regime matches, frozen conversational answers and future event extension. The founder-approved extension is additive and does not alter the vision baseline. [Event requirements](docs/REAL_TIME_EVENT_INTELLIGENCE_REQUIREMENTS.md)

Phase 10 uses the existing dependency lock and deterministic CPU models. Research distinguishes retrospective conditional rates, backtested archival reference prices and release-grade evidence. [Experiment protocol](docs/PHASE_10_EXPERIMENT_PROTOCOL.md)
