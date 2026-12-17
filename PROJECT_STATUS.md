# Project status

**Completed planning milestone:** Phase 00 — Architecture and research. The phase branch is `phase-00/architecture-and-planning`. Its base is `main` at `cf6174e625d84b68051fbb7e583348e4a6a671d2`, which contained a README, MIT licence and Python-oriented ignore rules.

## Delivered

- Complete original specification in [PRODUCT_VISION.md](PRODUCT_VISION.md).
- Ten permanent project documents, a [13-phase roadmap](ROADMAP.md), documented decisions and a step-by-step Phase 01 handoff.
- Architecture and common contracts for provider ingestion, point-in-time storage, research calculations, visualization and evidence-backed narratives.
- Screening and evidence for candidate datasets, plus Phase 01 access and licence gates. [DATA_SOURCES.md](DATA_SOURCES.md)

## Independent review corrections

The existing Phase 00 PR has a [requirements traceability matrix](REQUIREMENTS.md), expanded data, versioning and methodology gates, a [research framework](RESEARCH_FRAMEWORK.md), and a [security threat model](THREAT_MODEL.md). Review findings and the limits of the corrections are tracked in the [remediation report](docs/PHASE_00_REMEDIATION.md).

## Verification

- Product vision preservation, document links, roadmap and traceability, finance examples, architecture consistency, review diff and a scoped credential scan are covered by the [reproducible Phase 00 procedure and output](docs/PHASE_00_VALIDATION.md).
- Binance repository documentation and Coin Metrics archive structure were inspected in the initial Phase 00 work. Earlier direct provider probes received Cloud CONNECT 403 before reaching the providers. The independent review corrections add a verification procedure and synthetic fixtures. Live approval is unresolved.
- Phase 00 was documentation-only. Phase 01 outcomes and its live integration blocker are recorded below.

## Phase 01 — Core infrastructure

Phase 00 PR #1 was merged into `main` at `e26cb5e` and contains the approved `0362d3b` revision. Phase 01 uses the separate `phase-01/core-infrastructure` branch. The prior verification notes above describe Phase 00.

| Area | Phase 01 status |
| --- | --- |
| Development and CI | Independent review of `dd41b62d40e31537b782a5f48c2fb4dc3cadaa83` confirmed 97/97 tests on Windows Python 3.11, Ubuntu Python 3.11 and Ubuntu Python 3.12. Ruff and formatting passed. The locked dependency audit found no known vulnerabilities. [CI run 48568480947](https://github.com/074076/crypto-risk-ai/actions/runs/48568480947) |
| Market models and DuckDB | Verified offline with transactional commit watermarks, quarantined conflicts, migration from schema v1, revision/retraction replay, backup/restore and a continuous 2,001-bar synthetic query. |
| UI | BTC/USD daily charts, separate freshness, coverage and quality signals, provider availability, latest eligible candle and its confirmation. Offline demo and unapproved-live states verified. |
| C1 and DATA-01 live integration | **Founder accepted for scoped local use.** Genuine, automatically refreshed CoinLore prices and eligible historical data form the zero-cost Phase 01 baseline under its published API terms. Kraken streaming passed technically and its applicable third-party application permissions remain unresolved. |
| C2, C3 and C4 | **Unmet**. BTC/ETH multi-asset/FX coverage, intraday venue coverage and sentiment studies still need eligible source evidence. |
| C5 | **Out of scope for Phase 01 and unmet**. The point-in-time universe and historical simulation workflow await their owning phases. |

## Closure and merge gate

Independent review is complete for the local-use scope. The founder's acceptance covers the attributed CoinLore local workflow and does not grant unrestricted production approval. Public deployment, durable data retention, AI processing and authorized real-time streaming remain separate gates. Unsupported uses stay disabled. The zero-cost policy remains mandatory.

[PR #2](https://github.com/074076/crypto-risk-ai/pull/2) merged at `4e9dcb9baa328ed4a6fc87f54c346290e3ca5aa8`. See the [validation record](docs/PHASE_01_VALIDATION.md#phase-01-final-closure), [live gate assessment](docs/LIVE_DATA_VERIFICATION.md) and [provider permission matrix](docs/LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix).

## Phase 02 local quantitative finance

| Gate | Outcome |
| --- | --- |
| Approved predecessor | Phase 01 closure `2bf2720` is in merged main `4e9dcb9baa328ed4a6fc87f54c346290e3ca5aa8`. |
| Engineering | Local portfolio management and deterministic accounting, performance, risk and research modules implemented. Independent review pending. |
| Observed data | BTC and ETH reference marks and 90-day matched returns verified through the Streamlit workflow using an illustrative ledger. |
| C2 | Full one-year coverage unmet. Shorter eligible USD reports are available. VaR and ES are suppressed on available CoinLore history. |
| Costs and approvals | Zero mandatory subscription cost. Phase 01 provider and deployment gates still apply. This PR requires founder approval before merge. |

[Methodology](docs/PHASE_02_METHODOLOGY.md) · [Validation](docs/PHASE_02_VALIDATION.md) · [Runbook](docs/PHASE_02_RUNBOOK.md) · [Coverage](docs/PHASE_02_DATA_COVERAGE.md)

### Phase 02 independent review follow-up

Independent review required changes against `6788e8f`. The existing PR now includes targeted remediation and remains open for review. The local CoinLore 90-day workflow continues to work. Full C2 and both current empirical historical tails remain unavailable. [Remediation and evidence](docs/PHASE_02_REMEDIATION.md)

## Phase 03 technical research

Phase 02 PR #3 is merged at `3c8759555d7432ce34d8d447227592135834c3e3`. Phase 03 is implemented on its own review branch, with deterministic validation and observed daily browser checks. Full C3 remains unmet. Phase 02 C2 and provider limitations remain separate. [Phase 03 validation](docs/PHASE_03_VALIDATION.md)

### Phase 03 review follow-up

The repository owner merged reviewed Phase 03 PR #4 at `123c9eae4c5b670287476dd26c86ff5a98e62f8b` on December 11, 2026. Main matched the reviewed tree `5ddb70d3fa0e637bce8087e063b07cb8a1b2b465`. Scoped local acceptance covers browser-verified daily and derived weekly CoinLore and opt-in Binance Vision Spot USDT intraday charts. Trade-dependent capabilities, fiat-USD intraday and public release remain gated. [Remediation](docs/PHASE_03_REMEDIATION.md)


## Phase 04 local behavioural research

The review branch contains the local workspace and deterministic research engine. Genuine CoinLore prices passed the local browser check. Alternative.me Cloud access remains blocked and C4 remains unmet. The fixture evidence demonstrates the formulas, availability gates and UI treatment. No live sentiment association, direct psychological measurement or predictive study has been accepted. [Phase 04 validation](docs/PHASE_04_VALIDATION.md)


## Phase 04 independent review remediation

PR #5 now records engine-level timing, provenance, C4 release checks, experimental uncertainty, and the official-response historical import. Published Alternative.me use was independently verified. Direct Cloud acquisition remains blocked and C4 remains unmet. [Remediation](docs/PHASE_04_REMEDIATION.md)

The founder-supplied Safari archive later passed the historical import and genuine retrospective study checks. Automatic sentiment connectivity and full C4 remain open. [Genuine validation](docs/PHASE_04_GENUINE_VALIDATION.md)

## Phase 05 market participation review

The founder merged Phase 04 PR #5 at `9ba2ca3f5a74f73324de1e930d6610611590d0b5`. The Phase 05 review branch adds genuine locally approved Spot research and independently exercised derivatives and disclosure calculations. The initial verification had no genuine archived funding, OI or institutional figures. See the later archival follow-up below. [Phase 05 validation](docs/PHASE_05_VALIDATION.md)

## Phase 05 independent review follow-up

The Phase 05 draft includes the v2 evidence and admission corrections. Genuine BTC/USDT and ETH/USDT Spot observations reached the evidence engine. Independent acceptance remains pending. Cloud CONNECT 403 blocked direct retrieval of the archive candidates, CFTC exports and issuer disclosures. The founder subsequently supplied the derivatives archives. [Phase 05 remediation](docs/PHASE_05_REMEDIATION.md)

## Phase 05 genuine validation and review

PR #6 received a 93/100 conditional engineering assessment at `e81a4fb`. Six founder-supplied archive pairs passed production admission. BTC and ETH each have complete November funding and daily futures candles and one full November 30 positioning day. Genuine aligned Spot and futures activity reached the evidence engine. Scoped final independent review remains pending. [Genuine archive validation](docs/PHASE_05_GENUINE_VALIDATION.md)

## Phase 06 blockchain intelligence

PR #6 merged on the approved Phase 05 tree at `2075dfcb2bed7512fd7650e548d3331d7a4f1127`. Phase 06 verified six official archives, including BTC and ETH network data and Ethereum contract supply. SOL network, attribution, observed DeFi and holder metrics remain gated. Independent Phase 06 acceptance is pending. [Observed sources and validation](docs/PHASE_06_VALIDATION.md)

## Phase 06 independent remediation

Draft PR #7 now reconciles archive omissions, historical study candidates and paths, and exact calendar coverage. All six genuine files were re-fetched. BTC reported hash rate and MVRV now have verified definitions and eligible coverage. Independent final review remains pending. [Review evidence](docs/PHASE_06_REMEDIATION.md)

## Phase 07 draft review

The approved Phase 06 tree is unchanged in the merged base. Phase 07 adds Global Macroeconomics and Government and Geopolitics for attributed local use. Genuine evidence covers historical OMB receipts, WDI nominal GDP, scoped GPO actions and Coin Metrics BTC/ETH price reactions. Central bank, inflation, unique macro release vintages, traditional markets and broader geopolitical feeds remain awaiting genuine production admission. See [Phase 07 verification](docs/PHASE_07_VALIDATION.md) and the [research limits](docs/PHASE_07_DATA_COVERAGE.md). Independent acceptance is pending.

The Phase 07 remediation retains scoped local historical coverage. Policy freshness, witness-based evidence and replacement snapshots are documented in [Phase 07 remediation](docs/PHASE_07_REMEDIATION.md). Four founder-supplied Treasury series and one ECB change-date series now pass retrospective import validation. Genuine Fed policy and vintage coverage still await official files. [Acquisition evidence](docs/PHASE_07_VALIDATION.md#founder-supplied-treasury-and-ecb-archive-validation)

All 17 founder-attested macro CSVs passed production batch import. The local scope now includes retrospective Fed and ECB policy comparisons, Wednesday liquidity, inflation, labour, GDP, Treasury yields and BTC/ETH macro associations. SOL and historical release vintages still fall short. [Phase 07 genuine validation](docs/PHASE_07_GENUINE_VALIDATION.md)

Phase 07 is independently accepted and merged. Phase 08 is available as a scoped draft for independent review. Genuine Terra and GPO milestones, BTC/ETH paths and USDC marks support retrospective evidence. Traditional market outcomes, broader verified chronology and the permanent BTC/ETH/SOL predictive gate remain open. [Phase 08 validation](docs/PHASE_08_VALIDATION.md)

Phase 08 remediation verifies currency-aware frozen stress, independently repeats 19 BTC and ETH outcomes, and rebuilds historical and current comparisons from admitted witnesses. PR #10 awaits scoped independent review. [Remediation](docs/PHASE_08_REMEDIATION.md)

Phase 08 merged at the approved tree. Phase 09 implements covered-universe statistics, ten experimental indices, twelve regime rules and a local evidence-backed chat preview. Observed research remains retrospective at available cutoffs. [Phase 09 coverage](docs/PHASE_09_DATA_COVERAGE.md)

Phase 09 remains in draft PR #11 for cumulative independent review. Historical calibration, assistant context and signed hypothetical stress remediation are in scope. The founder-approved event extension is documented for Phases 10–12. [Remediation](docs/PHASE_09_REMEDIATION.md)

Phase 10 scoped retrospective research is on a draft branch. BTC/USD, ETH/USD and SOL/USDT historical comparisons ran. Model probabilities remain withheld, and full Phase 11 has not started. [Phase 10 validation](docs/PHASE_10_PREDICTIVE_VALIDATION.md)

Phase 10 remediation adds [matched retrospective feature comparisons](docs/PHASE_10_FEATURE_ABLATION.md) and an [opt-in local historical acquisition utility](docs/PHASE_10_DATA_ACQUISITION_UTILITY.md). The permanent BTC, ETH and SOL predictive-release gate remains open.

Phase 10 adds bounded decision-time reconstruction, retrospective index/regime ablation, anomaly coverage, hourly batch acquisition and immutable prospective outcome registration. C5 and predictive release remain gated. [Observed results and outstanding requirements](docs/PHASE_10_DECISION_RESEARCH.md).

Phase 10A adds receipt-consistent SOL research and prospective records, validation-only family selection, daily-equity drawdown, regime and multiple-test diagnostics, and a zero-mandatory-cost local acquisition manager. All existing predictive and index gates remain in force. [Remediation, coverage and acquisition instructions](docs/PHASE_10A_REMEDIATION.md).

## Phase 10A permanent acquisition objective

Draft PR #12 adds session-authorized automatic public acquisition and admission. The zero-manual workflow verified Binance Spot, Coin Metrics and GPO. The acquisition did not release a predictive model or a new proprietary index. [Observed coverage and source limits](docs/PHASE_10A_AUTOMATIC_PUBLIC_DATA.md)

## Phase 10 closure review

Draft PR #12 adds genuine keyless multi-year Spot, stablecoin and official software publication acquisition, with verified compatible fallback and receipt-level revocation. Full index and predictive gates remain in force. [Before-and-after evidence and remaining limitations](docs/PHASE_10_CLOSURE.md)

## Phase 11 implementation review

The Phase 11 branch is based on the founder-merged Phase 10 tree. It adds deterministic nine-section reports, eligible venue Spot research, a publisher event lifecycle, private portfolio scenarios and bounded optional loopback presentation ordering. Predictive release and Phase 12 operations retain their separate approval gates. [Validation and handover](docs/PHASE_11_IMPLEMENTATION.md)

## Phase 11B review

Draft PR #13 now verifies an expanded historical reference cohort and original emergency protocol publications. The existing research assistant exposes eligible private exposure metrics and withholds unrelated event categories. Global derivatives, point-in-time macro, liquidity and other original coverage gaps remain open. [Provider probes and index matrix](docs/PHASE_11B_REMEDIATION.md)

## Phase 11C review

Draft PR #13 adds six automatically admitted Coin Metrics archives, expanding the observed cohort from 15 to 21 reference instruments. The assistant compares named assets on a common calendar in USD reference or Binance Spot USDT scope, compares native network activity, requires verified asset relevance for event category search, and explains consented portfolio drawdown and risk contributions. Eight complete index gates remain open. Predictive release and continuous operations retain independent approval gates. [Results](docs/PHASE_11C_REMEDIATION.md) · [Blocker register](docs/PHASE_11C_BLOCKERS.md)

## Phase 11D review

The approved internet settings reached both newly authorized publishers. The production study revalidated original sentiment and acquired native Binance funding, futures candles and positioning. Two previously blocked BTC index scores were eligible at the archive boundary. Predictive release remains under the permanent independent gate. [Coverage, permissions and verification](docs/PHASE_11D_REMEDIATION.md)

## Phase 11E scoped review

BTC and ETH historical native open interest clear the original 90-day eligibility gate at the archived May boundary. Bitcoin Speculative Euphoria reaches full component coverage there. Six complete index gates remain open. Persistent Coin Metrics export reads, sentiment restart replay, published depth diagnostics and additional consented financial research are documented for independent review. [Closure evidence](docs/PHASE_11E_CLOSURE.md)

## Phase 12 review

The draft introduces a local collector that runs independently of the browser, a durable operations ledger, a research briefing, original Anza publication evidence in the assistant and consented delayed Spot alerts. Broader live acquisition, live EVT timing, public release and predictive validation retain their original gates. [Phase 12 evidence](docs/PHASE_12_IMPLEMENTATION.md)

Phase 12A is under review on draft PR #14. The private local collector now admits live-polled Binance Spot minute candles, attributed sentiment, and publisher-qualified Federal Reserve and BLS notices. The verification report records physical access and independent scientific gates that remain open. [Phase 12A evidence](docs/PHASE_12A_REMEDIATION.md)
