# Security threat model

Phase 00 design for a local-first research application. The owning phase implements and verifies each control. Reassess severity and operational assumptions before enabling hosting, shared access, an external provider or a local model. Assets include portfolios, credentials, research inputs and results, the database and repository automation. Trust boundaries include browser to app, session to shared process/storage, app to provider, evidence to narrative, and GitHub event to workflow/token. Assume user files, external responses, links and source text can contain hostile or erroneous content.

| Threat | Severity and potential impact | Proposed mitigation | Owning phase | Required validation |
| --- | --- | --- | --- | --- |
| Portfolio privacy | High. Positions, cost basis and wealth could be disclosed. | Keep portfolios local by default, collect only required fields, require explicit consent for persistent storage, redact logs and exclude private data from telemetry, global caches and exports from other sessions. | 02, 12 | Inspect logs and storage after import and deletion, and confirm public export contains only explicitly selected data. |
| Multi-user session isolation | High. Cross-user access to holdings or cached results. | Keep private state scoped to authenticated user/session in hosted deployments, bind exports to owner and verify authorization at read/write boundaries. | 02, 12 | Exercise two independent simultaneous sessions and assert each sees only its own data. |
| API credential exposure | High. Credential abuse, quotas or paid access. | Use approved secure bindings, least-privilege read-only credentials, redaction, no credentials in examples, tests, URLs or reports where header support exists. Never request private keys, seed phrases, trading permissions or wallet signatures. | 01, 12 | Scan staged content and CI artifacts; simulate failed requests with test tokens and verify redaction. Review supported auth and credential handling. |
| Malicious CSV upload | High. Resource exhaustion, invalid holdings or unsafe execution. | Enforce byte, row, column and field limits, validate schema and encoding, parse as data, reject unsupported types and avoid evaluation or file writes based on supplied paths. | 02 | Verify size/type boundaries, malformed headers, invalid numbers, wrong encodings and safe failure without partial updates. |
| CSV formula injection | High. Interactive export may execute spreadsheet formulas or expose data. | Neutralize formula-like user-controlled text fields with a documented spreadsheet-safe export serializer and keep numeric fields typed. | 02, 12 | Export synthetic leading formula markers and whitespace, inspect serialized output and verify harmless spreadsheet rendering. |
| SQL injection | High. Disclosure or corruption of local data. | Bind data parameters, allowlist identifiers, and avoid raw query construction from UI fields. Separate analytical reads and ingestion permissions where applicable. | 01 | Verify malicious-looking text is treated only as data and cannot broaden query scope or change schema. |
| Unsafe external URLs | High. Browser redirection, unsafe schemes or unsafe content inclusion. | Parse and validate URLs, restrict display hyperlinks to approved HTTPS targets, treat untrusted content as plain text and validate redirects for fetched resources. | 07, 11 | Exercise invalid schemes, lookalike hosts and disallowed redirects with harmless fixtures. |
| Server-side request forgery | Critical. Access to local services, metadata or restricted networks. | Use fixed provider base URLs, separately allowlist exact destinations and ports, enforce safe DNS/IP and redirect policy at egress, and disable arbitrary URL fetching. | 01, 07, 12 | Test denial of private/loopback and disallowed destinations and redirects using controlled fixtures; verify the dedicated client still reaches the approved endpoint. |
| Malicious news or source content | High. Misleading claims, unsafe markup or exposure through rendered content. | Sanitize presentation, separate externally supplied content from application actions, corroborate official sources and surface ingestion corrections. | 07, 11 | Render inert hostile-content examples and require published claims to have valid primary-source evidence where claimed. |
| AI prompt injection | High. Fabricated citations, unsafe actions or disclosures. | Deterministic core, structured evidence and validated citations, strip tool authority and secrets from optional local inference, validate output and fall back on failure. | 11 | Use harmless instruction-like source text and confirm it cannot change policy, trigger actions, or leak unrelated data. |
| Dependency supply chain | High. Compromised code in app or CI. | Reproducible resolution, approved registries, integrity verification and review, tracked licence/security inventory and pinned third-party workflow actions. | 01, 12 | Reproduce resolution, record licence/vulnerability review and verify CI rejects unauthorized permissions or references. |
| Data poisoning | High. Incorrect research, alerts or risk estimates. | Validate invariants, preserve source/revision evidence and independently compare high-impact discrepancies. Quarantine suspicious rows, support retractions and label gaps. | 01, 07, 10 | Exercise timestamp skew, invalid candles, corrupt payloads, manipulated spikes and corrected releases; ensure known good observations persist. |
| Resource exhaustion | High. Failed refreshes, saturated UI or excessive cost. | Bound HTTP payloads, retries, concurrency, query windows, file sizes, storage and model work. Keep refresh failures isolated from prior reads. | 01, 02, 11, 12 | Exercise quotas and payload/timeout budgets and check expected errors and unaffected reads under bounded load. |
| Logging and secret redaction | High. Credentials, URLs or holdings retained in diagnostics. | Use structured event allowlists, redact access tokens and portfolio content, restrict retention and operator access, avoid raw bodies by default. | 01, 02, 12 | Trigger expected provider and upload failures and verify redacted logs, status and artifacts with synthetic markers. |
| Database corruption and recovery | High. Data loss, invalid results, or impossible replay. | Single writer, transactional updates, tested migrations, integrity checks and backups subject to data rights. Validate restore before resuming research, record snapshot identity and coverage. | 01, 12 | Interrupt a synthetic import; restore from backup and reconcile row and revision identity, freshness and coverage. |
| GitHub Actions permissions | High. Repository or secret compromise. | Default to read-only workflow tokens, avoid privileged jobs using untrusted PR content, restrict secrets to reviewed workflows and isolate release approvals. | 01, 12 | Review workflow triggers, permissions and action pins; verify fork PR jobs do not receive secrets or write tokens. |

Residual risks include unreliable data, lawful but misleading evidence, and operator misconfiguration. Track open controls and actual verification in [known issues](KNOWN_ISSUES.md) and the owning phase PR. Planned controls require implementation and test evidence before a release claim.

## Phase 01 control evidence

The [Phase 01 validation record](docs/PHASE_01_VALIDATION.md) covers the fixed routes, redirect and payload restrictions, typed error redaction, approval checks, data separation, storage rollback/restore and locked dependency audit. The CI workflow runs with read-only contents permission and does not persist checkout credentials. Live deployment, hosted isolation and later phase controls retain their review gates.

### Phase 01 review control verification

| Control | Evidence and remaining deployment boundary |
| --- | --- |
| Destination, redirects and TLS | Exact HTTPS hosts and paths are bound to adapter code and matching dated approval. Redirect, wrong endpoint and proxy-denial tests prohibit a second outbound request. The HTTP client verifies TLS with system trust. It inherits configured DNS and proxy settings. Address policy, network-level DNS/IP enforcement and private-network isolation depend on the authorized host/egress deployment and have not been certified by a live test. |
| Malformed input and resource bounds | Tests exercise malformed schema, oversized bytes/rows, timeout, request/row budgets, cooldown and Retry-After. The 55-second cooperative request budget is checked around I/O and normalization, with socket timeouts on active operations. Distributed limits and hostile-route testing are outside this local scope. |
| Query safety and logs | SQL data uses bound parameters. Local DuckDB disables external access. Proxy and timeout regression cases show typed error names without raw request or response details. Review diagnostics and operator files for secrets before sharing. |
| Backup and recovery | Test checkpointed copies, SHA-256 comparison, corrupt-copy rejection, verified origin, migrations, rollback and re-opening the original database after backup. The checksum verifies copy integrity and is not a signature of external backup files. |
| Origin and credential boundaries | Synthetic and observed databases reject mismatched origins. Live use requires an exact-endpoint operator attestation. The attestation does not prove legal rights. There is no collection of trading credentials, keys or seed phrases. |
| Dependency and CI | Locked hashes, Ruff and dependency audit are in the workflow, which grants read-only contents and uses pinned actions without persisted checkout credentials. Independent public deployment review and hardening remain open. |

## CoinLore local integration controls

The local preview requires an explicit operator flag and a loopback Streamlit listener. It uses fixed HTTPS routes, system TLS trust, no redirects, byte/row bounds and typed errors. Provider quote and daily payloads are external inputs; Decimal, identity, currency, timestamp and OHLC validation are required before display. Durable storage contains scheduler metadata only. No API key, model ingestion, export or public hosting is enabled. Commercial/retention/derived use attestations are scoped to future authorization and are not generated by the application. No backend fallback silently changes venue or quote currency.

## Phase 02 local portfolio controls

Streamlit binds to loopback and the portfolio rejects non-loopback server configuration. Holdings, user assumptions and ledger data reside in browser-associated server sessions. The public data service sees only preconfigured provider requests. No private cache, trading credentials, private keys, model calls or shared portfolio data channels are introduced. Uploads are bounded and parsed as data, errors omit unrestricted field values, and exports neutralize spreadsheet formulas. Confirmation reconciles CSV changes before committing session state. Local export files and any reverse proxy are controlled by the operator. Public multi-user deployment requires separate authentication and security verification. [Runbook](docs/PHASE_02_RUNBOOK.md)

### Phase 02 independent review follow-up

Dated assumptions share the same session isolation and clearing behavior as private holdings and current marks. They are exact-timestamp user inputs, kept out of provider requests and excluded from exported transaction records. Provider retrieval and availability stay attached to retrospective evidence. An independently observed quote update reused the shared quota and cache. [Remediation](docs/PHASE_02_REMEDIATION.md)

## Phase 03 technical research

The technical workspace reads the approved public reference cache with inherited provider timeouts, authorization and quota. Its bounded memory cache is keyed by dataset, snapshot, cutoff, methodology and parameters. Signal metadata references selected observations. No input path sends portfolios or orders to providers.

### Phase 03 review follow-up

The opt-in Binance Vision adapter uses loopback UI access, a fixed public market-data endpoint, fixed instrument/interval choices, bounded requests, provider backoff and a memory-only candle cache. It requires no account credentials and accepts no trading instructions.

## Phase 04 sentiment boundary

Restrict index requests to a fixed HTTPS endpoint with bounded transport, schema validation, provider-wide cooldown and loopback opt-in. The shared memory cache accepts public index and aggregate price data only. Durable scheduler metadata excludes values, provider payloads and financial histories. Individual decision data and external model integrations are outside the research path. [Runbook](docs/PHASE_04_RUNBOOK.md)

## Phase 05 scope and provenance controls

The new API routes are fixed, bounded and rate-controlled. Archive parsing requires one expected ZIP member with size checks and never extracts to disk. User imports require local opt-in and record actual acquisition and content fingerprints. Historical release labels, unverified identity and execution coverage are treated as data-integrity boundaries. [Runbook](docs/PHASE_05_RUNBOOK.md)

## Phase 05 archive, revision and scope controls

Bounded research collections retain source fingerprints and member identity. Overlapping conflicting observations are withheld. Actual receipt clocks exclude late revisions from decision-time cutoffs. Scope revocation clears restricted session and corresponding local source caches. Cumulative forced-order data without eligibility and continuity evidence cannot release verified execution features. [Remediation controls](docs/PHASE_05_REMEDIATION.md)

## Phase 06 ingestion and revision boundaries

On-chain ingestion uses known fixed URLs, bounded CSV streams and shared quota metadata. Restricted observations remain in bounded memory with local opt-in. Duplicate or incompatible revisions are rejected. Address ownership remains unassigned without verified historical attribution, and no wallet access or transaction signing exists. [On-chain methodology](docs/PHASE_06_METHODOLOGY.md)

## Phase 07 external input and research integrity

Fixed route allowlists, no redirect follow, bounded payloads and schema/identity validation limit external ingestion. XML document declarations and entity definitions are rejected. Receipts retain digest, origin, rights and acquisition. Opt-in local use and revocation apply. Scope and raw inputs stay out of Git. Earlier gates remain in force. [Provider assessment](docs/PHASE_07_PROVIDER_ASSESSMENT.md)

Phase 08 uses fixed publisher metadata and approved bounded archive routes. Stress data stay in-session, with explicit frozen-valuation export and clearing on workflow revocation. Missing or spoofed market inputs fail closed. [Provider assessment](docs/PHASE_08_PROVIDER_ASSESSMENT.md)

Phase 09 treats chat and reference material as untrusted text. There are no arbitrary tools or network providers in the answer path. Portfolio access requires an isolated local opt-in. Source privileges and snapshot authenticity are rechecked on reconstruction. [Assistant evidence contract](docs/AI_EVIDENCE_AND_DECISION_SUPPORT_CONTRACT.md)

Chat history retains original answer scopes and per-turn private consent. Revocation or a changed source receipt suppresses dependent historical answers. Future event acquisition needs publisher allowlists, queue bounds, separate original/corrected evidence and no arbitrary tools or execution authority. [Event design](docs/REAL_TIME_EVENT_INTELLIGENCE_ARCHITECTURE.md)

Phase 10 bounds lookback, model candidates and locally admitted venue pages. It does not deserialize external models or expose predictive probabilities. Private scenarios consume only an opted-in frozen local portfolio. [Model lifecycle](docs/PHASE_10_MODEL_REGISTRY.md)
