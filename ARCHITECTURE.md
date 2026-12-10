# System architecture

This is the Phase 00 design. The terminal is a Python research application with a local data store. Providers supply observations, the data layer checks and records them, analytics compute research results, and Streamlit displays the results and their sources. A researcher can run the same analytics from tests or a script without starting the dashboard.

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
| Storage identity | Logical key includes provider dataset, instrument/series, interval and observation time. Version identity includes the source revision or a normalized payload fingerprint. Keep retrieval receipts separate so identical retries are idempotent and revisions remain queryable. |
| Result and evidence | Value or typed unavailable reason, units, time cutoff, horizon, quality/coverage summary, methodology version and parameters, timestamped references to inputs, and observed or hypothetical origin. Evidence can support or contradict an interpretation. |

Use UTC internally and store original frequency/calendar and timestamp granularity. Use half-open query windows `[start, end)`. Derive a historical availability time from documented publication semantics only. For example, a closed bar cannot be available before its close. Record the basis and any conservative delay. If historical availability cannot be justified, exclude the observation from point-in-time tests or run a clearly labeled descriptive study. Publication-day-only data use a documented conservative time and time zone. For revisions, select the latest version whose availability is at or before the query cutoff. A download made today cannot establish historical availability of the latest revised value.

Separate observation quality from refresh outcome. A rate-limited refresh can leave the previous valid observation available with its actual timestamp and a stale status. Return a gap when coverage or freshness is inadequate. A fallback is eligible only when dataset semantics and terms permit it, and the result preserves the replacement source. Reports never silently splice feeds with differing currencies, methods or venues.

## Runtime, privacy and scaling

Start with one Streamlit process and a local DuckDB file. Coordinate refreshes by dataset and keep writes in one process. Avoid having multiple Streamlit workers open the same writable database. Use versioned migrations, backups before upgrades and atomic writes to the data store. Do not depend on Streamlit's cache for persistence or authorization. Avoid globally caching private sessions, portfolio uploads or secrets. If concurrent users and ingestion exceed this design, move scheduling and writes to a dedicated ingestion process and evaluate a separate read service or multi-writer database against measured load. Use partitioned Parquet or bounded analytical queries if retention and verified workloads warrant them.

Configuration uses nonsecret defaults plus environment overrides. Public provider endpoints are fixed or allowlisted. Limit network response and upload sizes, validate CSV shape and fields, redact credentials in logs, and neutralize formula-like user fields in spreadsheet exports. Display text from external sources safely. Keep portfolio data isolated from shared market data, and avoid persisting user holdings by default. The deterministic assistant consumes vetted evidence and has no network or execution authority. Optional local model output requires source verification and cannot modify data or trigger real trades.

The first deployable milestone is Phase 01 with one reviewed BTC/USD spot daily candle feed (Coinbase candidate, Kraken alternate subject to the same review), a deterministic fixture workflow, persistent storage and a minimal Streamlit page. Broader data coverage, financial libraries and model tooling enter in their owning phases. Release architecture and operational readiness are reviewed in Phase 12.
