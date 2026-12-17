# System architecture

This document records the design and its Phase 01 implementation mapping. The terminal is a Python research application with a local data store. Providers supply observations, the data layer checks and records them, analytics compute research results, and Streamlit displays the results and their sources. A researcher can run the same analytics from tests or a script without starting the dashboard.

## Component boundaries

| Path | Responsibility | May depend on |
| --- | --- | --- |
| `app.py`, `pages/` | Streamlit entry point and navigation. Select assets and time ranges, show data freshness and handle user actions. Show pages as their capabilities become available. | Research services, visualisation |
| `src/data/providers/` | Dataset registry and adapters for provider requests, parsing, rate limits and provider-specific metadata. | Shared models, configuration, HTTP client |
| `src/data/storage/` | Schema migrations, observation history, refresh state and local queries. | Shared models, DuckDB |
| `src/data/` orchestration | Acquire, validate, cache, merge and expose datasets with provenance and availability. | Provider and storage interfaces, shared models |
| `src/models/` | Validated domain contracts for instruments, observations, transactions, events, results and evidence. | Standard library and Pydantic |
| `src/analytics/` | Independent modules for market structure, portfolio and risk, psychology, institutional and derivatives, on-chain, macro, crises, indices, regimes and backtesting. Calculations take explicit inputs and time cutoffs. | Shared models, appropriate numerical libraries |
| `src/intelligence/` | Assemble evidence, apply deterministic narrative rules and report uncertainty and source references. | Shared models and published analytics results |
| `src/visualisation/` | Plotly figures, tables and accessible formatting. | Shared models and Plotly |
| `tests/`, `examples/`, `docs/`, `config/` | Test fixtures, reproducible research, extended documentation and nonsecret settings. | Component interfaces |
| `.github/workflows/` | Deterministic CI with optional, separately triggered provider probes. | Documented project commands |

Use small orchestration services at the interface between the UI and data or analytics. Analysis functions receive validated series or transactions and never fetch data as a side effect. Keep provider quirks inside adapters. Define plain Python interfaces for reads and writes so tests can use an in-memory or temporary store. Introduce folders with their first real feature.

## Data from source to research result

1. The registry resolves a request against dataset capabilities, exchange and market type, instrument mapping, quote currency, interval and time range.
2. An adapter fetches from an approved endpoint using explicit connection and read timeouts, bounded retries for transient failures, per-host concurrency limits and a rate budget. Honor `Retry-After` within the retry budget, pause on a ban or policy denial, and avoid retrying invalid credentials, invalid input and incompatible schemas.
3. Normalize to shared contracts. Reject or quarantine invalid prices, timestamp units, impossible OHLC bounds and unknown identifiers. Record the gap. Keep unclosed bars out of closed-bar analytics.
4. A single writer commits validated observations and ingestion metadata in a transaction. Record the last successful coverage and refresh attempt separately. Failed writes leave existing usable data intact. Read from the same committed snapshot for a calculation.
5. Analytics query using an explicit information cutoff. Store or export input versions, parameters and methodology version with each result. Render data status, units and coverage in the UI and include these in research exports when the dataset permits export.

## Data and result contracts

| Contract | Required design |
| --- | --- |
| Instrument | Stable internal asset and instrument IDs, provider symbol, venue, market type, base/quote, quote units and validity interval. Distinguish BTC/USD from BTC/USDT and spot from derivatives. |
| Dataset | Provider, dataset and schema versions, host, authentication mode, market coverage, cadence, freshness budget, quality checks, terms, attribution and approved uses. |
| Observation | Dataset/instrument (or economic series), observation time or interval, source publication time where available, information availability time and its basis, retrieval time, value and unit, quality state and nullable source reference/revision. Preserve source precision. |
| Storage identity | Keep observation identity, revision event identity and content fingerprints separate. A hash identifies content and can recur in distinct source events. See the logical model below. |
| Result and evidence | Value or typed unavailable reason, units, time cutoff, horizon, quality/coverage summary, methodology version and parameters, timestamped references to inputs, and observed or hypothetical origin. Evidence can support or contradict an interpretation. |

Use UTC internally and store original frequency/calendar and timestamp granularity. Use half-open query windows `[start, end)`. Derive a historical availability time from documented publication semantics only. For example, a closed bar cannot be available before its close. Record the basis and any conservative delay. If historical availability cannot be justified, exclude the observation from point-in-time tests or run a clearly labeled descriptive study. Publication-day-only data use a documented conservative time and time zone. For revisions, select the latest version whose availability is at or before the query cutoff. A download made today cannot establish historical availability of the latest revised value.

Separate observation quality from refresh outcome. A rate-limited refresh can leave the previous valid observation available with its actual timestamp and a stale status. Return a gap when coverage or freshness is inadequate. Apply the [coverage gates](ROADMAP.md#data-coverage-gates) before exposing dependent analytics. A fallback is eligible only when dataset semantics and terms permit it, and the result preserves the replacement source. Reports never silently splice feeds with differing currencies, methods or venues.

## Historical identities and revisions

The examples below are logical relations, independent of the physical schema. Use opaque stable IDs and enforce foreign keys or equivalent checks at ingestion. Dataset schema versions describe input/output shape and units. Methodology versions describe calculations, parameters and conventions and are independent of dataset schema versions.

| Relation | Representative fields and key |
| --- | --- |
| Asset | `asset_id` primary key, namespace/network, contract or native-unit identity, display aliases and effective intervals. Token replacement with materially different units or identity uses a related new asset ID. |
| Asset action | `action_event_id`, prior/successor asset IDs, action type, unit ratio, effective interval, publication/availability and source evidence. Fiat/stablecoin identity and listing history remain explicit. |
| Instrument | `instrument_id`, asset and quote IDs, venue, market type, denomination, contract multiplier, listing/retirement intervals. Provider symbol aliases include validity and knowledge intervals, allowing reuse without merging instruments. |
| Dataset | `dataset_id`, provider, exact route, coverage and units, rights and calendar/time semantics. `(dataset_id, dataset_schema_version)` refers to an immutable contract and normalization rules. |
| Observation | `observation_id`, unique logical key `(dataset_id, instrument_or_series_id, measure, interval, observation_start)`, plus observation end. Schema changes compatible with the logical measure retain identity. Semantic changes such as units or basis require an explicit migration or new measure. |
| Revision event | `event_id`, `observation_id`, source revision identifier or source sequence when present, event kind (publish, correct, retract), source publication time and precision, information availability time and basis, recorded/commit time, schema version, normalized hash, value/units, prior/superseded event and evidence. Retraction events carry no usable value. |
| Ingestion receipt | `receipt_id`, idempotency key for the specific acquisition attempt, endpoint and redacted request identity, retrieval time, response/schema status, raw hash, permitted blob reference or metadata, and event links. One acquisition can link many events. |
| Research run | `run_id`, methodology version, parameters, information cutoff, recorded-time cutoff or immutable snapshot ID, event references and output classification. Preserve the specific dataset schema versions used through the event references. |

### Event ordering and read semantics

- Hash raw permitted bytes separately from canonical normalized content (including schema version, unit and precision). Record both with the hash algorithm. Hashes support comparisons and reproducibility. Retention and access to raw bytes depend on provider rights. Store pointers and fingerprints only where permitted.
- With a stable source event/revision identifier, enforce uniqueness within the observation. Repeat acquisitions link receipts to the existing event. Reuse of the identifier with conflicting content is a quarantined anomaly. A new authoritative event that republishes an earlier value still gets a new event ID even when its normalized hash matches the earlier value.
- For unversioned live feeds, process observations serially per logical key or with a transaction that guards the comparison. Compare with the currently accepted state, rather than all hashes ever seen. A documented newer source snapshot can produce a distinct A → B → A transition. Without historical release evidence, observed changes become available no earlier than acquisition. Ambiguous out-of-order or conflicting snapshots are quarantined or handled as availability-unknown descriptive evidence. Never infer a historical reversal merely from a late download.
- Acquire stable receipt IDs before retrying persistence. Use one transaction for identity checks, revision/receipt links and successful coverage updates. Reprocessing the same attempt is idempotent. A new poll of the same unchanged state is a new receipt referencing the existing event. Aborted writes do not advance coverage or revision state.
- Use eligible events with `availability_time <= information_cutoff`. For replay, additionally require records committed by the stored recorded-time cutoff, or use the immutable snapshot. Order eligible events by authoritative source revision semantics where available, using the documented availability/sequence rule and rejecting unresolved ties. A late historical receipt with trusted vintage evidence may enrich a later research snapshot. It cannot alter the inputs of a recorded prior run. Current retrieval time is acquisition evidence, not proof an updated value could have been known at the original observation date.
- Apply a correction or retraction only from its own availability time. If the latest eligible event retracts the value, return a retracted/unavailable state. A subsequent reissue requires a new event. A failed request, provider outage, or malformed row is refresh/quality evidence and cannot retract a previously valid observation by itself.

### Temporal acceptance examples

Illustrative synthetic events for one observation have trusted, day-precision release timing mapped to the end of each release day under its dataset rule. Event E1 publishes value 100 on June 2, E2 corrects it to 90 on June 4, and E3 restores 100 on June 6. After those close-of-day cutoffs, the expected values are 100, 90 and 100, and E1 and E3 are distinct. An E4 retraction on June 8 makes the observation unavailable as of that release cutoff.

| Edge case | Required Phase 01 storage or later owning-phase test |
| --- | --- |
| A → B → A, with retries | Expect three distinct events, preserving authoritative timestamps. Replay E3 and retain one E3 event. Independent identical polls produce distinct receipts. |
| Reorder and correction | Receive E3 before E2. With authoritative version order, a cutoff covering both sees E3 while a cutoff between their availability times sees E2. A replay pinned before E2 was ingested does not include E2. |
| Retraction and later reissue | Before the E4 cutoff retain E3; after it return unavailable; a later valid reissue creates a new event. Simulate a network failure and prove it does not create a retraction. |
| Unknown vintage | Download a revised historical macro value without a release time. Exclude it from cutoffs earlier than defensible availability; expose only an explicitly qualified descriptive value where allowed. |
| Raw/normalized change | JSON field ordering changes the raw hash while canonical normalization yields the same hash. A changed schema or scale cannot be silently merged as an unchanged observation. |
| Same time, identity conflict | Reject ambiguous event order or reused source revision IDs with conflicting content. Test equal-time source sequence, DST/date-only release bounds, delisted symbol reuse and a migration effective at the exact cutoff. |
| Interrupted write | Simulate failure after parsing and before commit. No partial revision/success state survives. Retry the same receipt and verify one committed outcome. |

See [the security threat model](THREAT_MODEL.md) for the corresponding trust boundaries and safeguards.

## Runtime, privacy and scaling

Start with one Streamlit process and a local DuckDB file. Coordinate refreshes by dataset and keep writes in one process. Avoid having multiple Streamlit workers open the same writable database. Use versioned migrations, backups before upgrades and atomic writes to the data store. Do not depend on Streamlit's cache for persistence or authorization. Avoid globally caching private sessions, portfolio uploads or secrets. If concurrent users and ingestion exceed this design, move scheduling and writes to a dedicated ingestion process and evaluate a separate read service or multi-writer database against measured load. Use partitioned Parquet or bounded analytical queries if retention and verified workloads warrant them.

Configuration uses nonsecret defaults plus environment overrides. Public provider endpoints are fixed or allowlisted. Limit network response and upload sizes, validate CSV shape and fields, redact credentials in logs, and neutralize formula-like user fields in spreadsheet exports. Display text from external sources safely. Keep portfolio data isolated from shared market data, and avoid persisting user holdings by default. The deterministic assistant consumes vetted evidence and has no network or execution authority. Optional local model output requires source verification and cannot modify data or trigger real trades.

The first deployable milestone is Phase 01 with one reviewed BTC/USD spot daily candle feed (Coinbase candidate, Kraken alternate subject to the same review), a deterministic fixture workflow, persistent storage and a minimal Streamlit page. Broader data coverage, financial libraries and model tooling enter in their owning phases. Release architecture and operational readiness are reviewed in Phase 12.

## Phase 01 implementation mapping

The first installable package uses `src/cryptorisk/`. It keeps the planned boundaries in `models.py`, `providers.py`, `store.py`, `market.py`, `settings.py` and `cli.py`, with Streamlit in root `app.py`. As the codebase grows, split components at these boundaries.

DuckDB stores a dataset contract, observation keys, independent events, links to receipt records and the observed/synthetic database origin. The logical absence of a candle payload records a retraction event. Authoritative events are ordered by availability and explicit source sequence when necessary. Snapshots resolve state using information availability and a database recording frontier. Details and migration rules follow below. Unversioned live changes use local retrieval as the first defensible availability time. Write provenance includes per-response SHA-256 digests where available. Raw provider payload bytes are not retained.

Public live requests are operator-triggered. Two fixed HTTPS adapters are implemented, with Coinbase first and a separately reviewed Kraken alternate. The app requires a current approval record, keeps local verification, production observations and synthetic data in distinct files, and disables unapproved live use. The first-stage app starts on loopback. See the [runbook](docs/PHASE_01_RUNBOOK.md) for local verification and backups.

## Phase 01 review refinements

### Observation confirmation and quarantine

For unversioned data, compare new values with the latest **accepted acquisition** linked to the current event. An unchanged later acquisition advances confirmation without creating a revision. A delayed conflicting value or conflicting equal-time value records a quarantine entry tied to the incoming receipt and leaves the stored event intact. An equal-time repeat does not resolve that ambiguity. A later accepted acquisition of the selected event, after the quarantine in commit order and acquisition time, resolves it. Authoritative sources continue to use publication and evidenced sequence, with explicit retractions. An unavailable or failed refresh does not synthesize retractions.

A snapshot exposes preserved revision evidence and a separate set of eligible candles. Completeness counts the expected and eligible UTC grid, while missing intervals and quarantined intervals are reported separately and can overlap. Conflicting observations are a classified subset of quarantine. The last successful acquisition can include some eligible candles from a partial response. Confirmation for the newest eligible market timestamp is separately reported and requires a receipt linked to that event.

### Recording and frozen research reads

Schema v2 records an application-owned UTC timestamp taken inside the database transaction, a strictly increasing committed sequence and a unique commit ID per receipt. The same transaction commits observations, links and quality issues. Callers cannot choose the recording clock through receipt payloads. Tests can inject a deterministic store clock. The store floors its clock to the previous recording time when needed. A time cutoff selects a recording frontier. Persist the exact returned token together with query parameters when replay fidelity matters. The token identifies the store and committed prefix, including a unique commit identity that distinguishes diverging copies. The information cutoff still limits eligible events to their evidenced availability. Later authoritative backfills can affect a new analysis and cannot alter a read pinned to an earlier token.

Migrated schema-v1 receipts are assigned the migration recording time, or a later floor if required by existing retrieval timestamps. Existing caller timestamps are not presented as independently verified commit times. Legacy receipt identities, fingerprints and recorded quarantine dates remain available.

### Windows, coordination and recovery

Provider requests and interactive display are limited to 365 days; individual endpoints can be stricter. Storage and historical read windows allow up to 10,000 days and 10,000 grid intervals per query. Use the provider-window iterator for larger historical retrieval plans. Each chunk is a separate committed acquisition, and coverage is verified on the combined grid. Incomplete chunks yield missing or quarantined intervals. Default demo storage remains isolated from market observations.

The provider scheduler persists reservations and Retry-After deadlines in a small SQLite file shared by local processes using the same data directory. It serializes reservation decisions without holding a transaction across HTTP calls. It respects multiple sessions, distinct provider quotas and changes in display date range. Local market databases still follow the single-writer model. Checkpointed copy and restore verify byte-for-byte SHA-256 integrity and refuse an existing destination. See [security evidence](THREAT_MODEL.md#phase-01-review-control-verification).

## Local live market evaluation

CoinLore quotes use a separately validated batched reference schema. Their source timestamp is the upstream snapshot timestamp and their retrieval time is a separate local observation. They are neither venue trades nor candles. Global statistics and provisional candles are outside this integration. Closed aggregate BTC/USD and ETH/USD use separate `reference` dataset IDs, distinct from spot venues or stablecoin denominations, and retain normal receipts and quality history inside a bounded in-memory DuckDB store. The local evaluation retains only a quote batch and a one-day history-acquisition cache per supported instrument. It has no durable provider-data store.

Streamlit fragments drive a shared process-level service while a browser is active. Endpoint reservations in the existing provider-wide SQLite coordinator separate periodic quote and daily history budgets while honoring shared pacing and Retry-After. SQLite keeps only budget metadata. The legacy Coinbase/Kraken application path remains gated by its existing approval record. Targets for actual streaming and wider rights are pending. [Provider comparison](docs/LIVE_DATA_PROVIDER_SELECTION.md)

### Phase 02 portfolio workspace

`cryptorisk.quant` separates the validated Decimal ledger and mark book, bounded CSV adapter, return and eligibility functions, ledger replay, research solvers, and the Streamlit presentation. Its CoinLore bridge consumes Phase 01 validated snapshots; it does not change provider adapters, market storage, the point-in-time contract or provider permissions. Only public market references may be shared by the app service. Portfolio state is session-scoped. See the [Phase 02 methodology](docs/PHASE_02_METHODOLOGY.md).

## Phase 03 technical research

The technical package separates closed-grid eligibility and aggregation, indicators, structural events, trade-volume analysis, evidence summaries and Streamlit display. The CoinLore bridge consumes the already approved read-only snapshot and shared local cache. Cache entries are bounded in memory. Existing portfolio data remains session-scoped.

### Phase 03 review follow-up

The intraday technical workspace has a separate Binance Vision Spot USDT adapter using bounded pages, shared rate-limit metadata and scoped memory snapshots. It never supplies portfolio marks. Summary and projection consumers use the same terminal and superseding event interpretation.

## Phase 04 behavioural research

`cryptorisk.behaviour` separates provider admission and caching, descriptive sentiment, common-grid path studies, typed evidence, and the Streamlit workspace. Public research inputs alone can enter bounded memory caches. The existing CoinLore bridge and Phase 03 technical functions supply eligible reference features. [Phase 04 methodology](docs/PHASE_04_METHODOLOGY.md)

## Phase 05 participant research architecture

The `participation` package separates instrument and receipt contracts, derivative arithmetic, institutional filing and flow logic, trade observations, provider acquisition, evidence hypotheses and Streamlit presentation. The workspace reuses the provider quota and does not exchange private portfolio records with public sources. [Methodology](docs/PHASE_05_METHODOLOGY.md)

## Phase 05 participation evidence flow

The participation collection enforces bounded source and revision admission. The feature builder joins exact eligible windows and passes typed observations with witness revisions to the evidence engine. Streamlit uses that same pipeline for the Derivatives and Participation views. [Phase 05 methodology](docs/PHASE_05_METHODOLOGY.md)

## Phase 06 on-chain boundaries

The on-chain package separates exact identity and observation contracts, fixed archive I/O, canonical and financial references, versioned hypotheses, earlier-phase context and Streamlit presentation. Dataset permission and clock eligibility are carried through the feature builder. [Architecture and financial methods](docs/PHASE_06_METHODOLOGY.md)

## Phase 07 package

The `cryptorisk.macro` package separates series registration, receipts and vintages, official ingestion, evidence calculations, events, market alignment and presentation. Macroeconomic and legislative data stays in bounded opt-in research sessions on loopback. [Phase 07 methodology](docs/PHASE_07_METHODOLOGY.md)

Phase 08 isolates the crisis registry, complete-price and recovery engines, portfolio stress, documented and assumed exposure graphs, and reconstructed evidence. Phase 02 exposes a session-local frozen valuation and Phase 06/07 supply approved scopes and clocks. [Phase 08 validation](docs/PHASE_08_VALIDATION.md)

The Phase 09 `cryptorisk.intelligence` package reconstructs market snapshots and immutable features from admitted Phase 04–07 sources, applies experimental indices and regime rules, and allows a deterministic read-only assistant to reuse Phase 02 and 08 calculations. The private UI state stays session-local. [Phase 09 methodology](docs/PHASE_09_METHODOLOGY.md)

The Phase 09 remediation preserves requested and effective cutoffs, historical calibration witnesses and question-time consent. The Phase 10–12 event extension proposes scoped asynchronous collection, local queues and deterministic evidence before optional explanation. [Event architecture](docs/REAL_TIME_EVENT_INTELLIGENCE_ARCHITECTURE.md)

The local predictive package separates observed source admission, features, future outcomes, purged folds, model metadata, policy packets, the reference ledger and prospective event evidence. No arbitrary model artifact loading or new live event service exists. [Phase 10 model registry](docs/PHASE_10_MODEL_REGISTRY.md)

Phase 10 feature research reconstructs observations, labels and model claims through separate admission, panel and fitting interfaces. The local acquisition utility is a separate explicit storage workflow with an immutable provider registry and manifest handoff. It does not grant predictive rights or alter the live application provider policies. See the [Phase 10 remediation](docs/PHASE_10_REMEDIATION.md).

Phase 10 closure separates automatic dataset receipts from independently authorized collections. Research views combine permitted inputs at read time. The evidence packet links calibrated features, index scores and regime findings to shared observation witnesses. A scoped denial propagates to descendants, and active views refresh when an eligible receipt changes. [Engineering closure and handoff](docs/PHASE_10_CLOSURE.md)

Phase 11 composes local financial briefings from the deterministic assistant, authenticated snapshots, publisher event admissions, quote-specific venue studies and frozen private valuations. Claims point to admitted witnesses and exports preserve the nine report sections. Publisher corrections and retractions are versioned separately from market observations. Optional loopback ordering cannot edit claims and receives only position identifiers. [Phase 11 implementation and handover](docs/PHASE_11_IMPLEMENTATION.md)

Phase 11B describes acquisition by financial measurement, native instrument and quote, with route compatibility checked against the registered request. Archive-only native histories feed descriptive research without becoming exchange listings. Portfolio historical reports use the established quantitative methods and retain their private valuation scope. [Phase 11B verification](docs/PHASE_11B_REMEDIATION.md)

## Phase 11C comparison path

The assistant preserves an ordered asset set and a bounded calendar before selecting admitted native network, USD reference or Binance Spot USDT observations. Financial claims retain exact input witnesses and inherit the cutoff. The existing authorization generation invalidates rendered reports upon revocation. Category-based event lookup requires asset-qualified records. Private replay reuses Phase 02 covariance and drawdown engines. [Integration evidence](docs/PHASE_11C_REMEDIATION.md)

## Phase 11D local derivatives partitions

Checksum-verified automatic derivatives receipts enter a private SQLite partition store before they are used by financial research. The partition index keys asset, feed, period and receipt clock. The active session holds references and queries scoped historical windows on demand. Earlier admitted versions stay available for receipt-cutoff queries. The original byte and observation safety gates and the manual portfolio and source boundaries remain separate. [Verification](docs/PHASE_11D_REMEDIATION.md)

Coin Metrics automatic caches can now migrate to immutable asset-indexed SQLite receipts. Reads verify exact bytes and load requested asset/date windows. Alternative.me persists complete immutable receipts and replays eligible corrections after restart. Both preserve source and session boundaries. [Benchmarks and recovery scope](docs/PHASE_11E_CLOSURE.md#storage-assistant-and-research-controls)

## Phase 12 local operation

The local launcher supervises Streamlit and a separate asynchronous collection loop. The dashboard is a read and consent surface for a private SQLite ledger. Source tasks have independent schedules, restart-safe reservations, host allowlists and bounded request budgets. Authorization generations invalidate in-flight writes, assistant publication evidence and dependent alerts. See [collection scope and evidence contracts](docs/PHASE_12_IMPLEMENTATION.md).
