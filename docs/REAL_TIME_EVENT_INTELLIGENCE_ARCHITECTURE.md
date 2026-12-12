# Real-time event intelligence architecture

This design extends the existing deterministic and local-first application. No continuous collector, news classifier, notification queue, deployment or paid service is introduced in Phase 09.

## Phase 10 research contracts

Use one versioned envelope per public observation with `provider_id`, approved endpoint and use scope, signed or content fingerprint when available, provider-scoped raw ID, received and publication times, timezone and precision, source reliability, parsed fact, affected assets and eligible venue identifiers. Every correction records supersession, withdrawal and its own receipt. A normalized event references the original publisher and corroboration. Separate unconfirmed reports, direct quantitative anomalies, verified events, conflicting claims, withdrawn records and corrections. Use actual timestamps to prevent future or backfilled observations from being treated as available.

Declare baselines and outcome windows before evaluating alert families. Feature construction reads immutable cutoff snapshots. Outcome computation happens in a separate path after its required coverage matures. Resample and split by time and event identity. Use purging and an embargo if labels overlap or events are dependent. Compare against seasonal or unconditional baselines, Phase 09 analogues and regime-conditioned controls. Publish precision, recall, false-alarm rate, abstention, calibration, Brier score, net risk-adjusted results after costs, asset and regime stability and detection delay. Withhold forecasts for assets or classes that fail coverage or validation.

## Phase 11 evidence and retrieval

A future local queue carries typed evidence into the deterministic assistant. An approved optional explanation layer may summarize a verified packet without changing numeric results, unconfirmed labels, private consent or source rights. The packet includes event timestamp and confirmation state, original publisher and source reliability, observed market reaction, transmission hypotheses, affected assets and compatible historical comparators, corroboration and contradictions, unknowns and invalidation criteria. Portfolio matching runs locally on an explicitly authorized frozen valuation. Revisions update or withdraw prior alerts. Unavailable validated predictions are omitted. Automated trading remains excluded.

## Phase 12 acquisition and operations

Plan asynchronous pollers for eligible RSS and official APIs, WebSocket consumers only where scope permits, per-provider cooldowns, bounded queues and request budgets, retry-after handling and checkpoint recovery. Normalize into a time-stamped append-only event store where rights permit. Derive a content fingerprint and a stable provider-scoped ID, then use conservative event clustering without counting mirrors as corroboration. A priority worker applies incremental risk and anomaly rules, then reads cached historical features or precomputed analogue representations. Archive permissions are separate from short-lived in-memory processing. Use high-watermarks, idempotent writes, stale indicators and non-spinning retry. Quarantine conflicting or untrusted documents and keep model prompts, network allowlists and user data apart.

Local monitoring works while the machine, application and sources remain available. Optional free hosting requires reliable runtime quotas, explicit terms, healthy reconnection and working notifications. Measure resource costs, including power and hardware. Persist only permissioned checkpoints. Support per-user asset mapping and severity, frequency caps, quiet hours, device notification consent, suppression for stale feeds and an offline status. No service requires a paid data or inference subscription.

| Internal stage after eligible receipt | Engineering target, not observed performance |
| --- | --- |
| Market anomaly detection | Under 1 second |
| Initial event classification | 1–3 seconds |
| Historical analogue retrieval | 1–5 seconds |
| Initial impact assessment | 3–10 seconds |
| Initial research response | 5–15 seconds |

Record first verified public time, provider delivery when known, receipt, parse, verification, queue and calculation completions, and client display acknowledgement. Compute source delay, acquisition delay, queue and processing delay, presentation delay and end-to-end public-to-display delay separately. Missing source clocks leave end-to-end timing unavailable. Use synchronized wall clocks and a monotonic timer for internal holds. Report median, p95 and p99, with sample count, source outages, dropped or deferred events, confidence and alert-state breakdowns. Verification and rights gates take precedence over the latency target.

## Source candidates and eligibility

These are candidate paths. Do not use endpoint access as permission. Publisher terms must be rechecked separately for local display, retention, quantitative derivatives, AI processing and public redistribution. Until verified, those privileges remain closed. No paid plan is mandatory.

| Candidate | Cadence and historical evidence | Pacing and initial rights boundary |
| --- | --- | --- |
| Federal Reserve RSS | Press releases on publisher changes. Retain exact first public time and review historical release pages instead of assuming RSS history is complete. | Conditional GET with conservative interval, follow feed guidance. Federal publication does not clear third-party material. Record source attribution. [Official feeds](https://www.federalreserve.gov/feeds/feeds.htm) |
| SEC EDGAR and announcements | Continuous filing dissemination where available and long historical submissions. Preserve amendments and official accession/acceptance times. | SEC automated access policy, declared user agent and published maximum 10 requests/second. Use a lower application budget. Separate filing data from filer-owned attachments and redistribution. [Official access policy](https://www.sec.gov/about/developer-resources) |
| ECB and central banks | Scheduled decisions and irregular press releases. Historical calendars and release pages vary by institution. | Confirm the institution's reuse, attribution, processing and archival terms; conditional GET for RSS. [ECB feeds](https://www.ecb.europa.eu/rss/press.html) |
| Government regulators | Policy notices, enforcement releases and revisions. Each agency controls access, historical depth and notices. | Source-specific limits. U.S. public-sector content may coexist with third-party submissions. [CFTC official releases](https://www.cftc.gov/PressRoom/PressReleases) |
| GDELT | Project update cadence can be roughly 15 minutes for eligible dataset families. A separately versioned archive is available. | Project/endpoint-specific licence, download and API pacing. Licensing of event metadata does not clear linked publisher text or AI processing. [Project data catalogue](https://www.gdeltproject.org/data.html) |
| USGS earthquake feeds | Official summary feeds are typically updated every minute. Event catalogue revisions and historic ComCat queries are separate. | Respect documented query limits and use summary feeds first. Attribute USGS and inspect partner data restrictions before retention or redistribution. [Official summary feeds](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) |
| GDACS disaster alerts | Irregular situation alerts. Capture alert revisions and distinguish publisher occurrence from underlying emergency reports. | Preserve attribution. Verify terms for the particular event and contributed third-party material, AI use and redistribution. [GDACS RSS](https://www.gdacs.org/xml/rss.xml) |
| Official exchanges and network status | Irregular notices and outages. An RSS/Atom feed may capture status updates with partial archive retention. | Exchange and vendor-specific scope. Prevent announcements and credibility from spilling across venues. [Coinbase status](https://status.coinbase.com/) · [Kraken status](https://status.kraken.com/) · [Solana status](https://status.solana.com/) |
| Public exchange WebSockets | Event streams, snapshot cadence and reconnection requirements differ by venue. Streams need independent historical archives. | Phase 01/05 permissions and documented venue limits apply. Reject use if collection, storage or redistribution rights are unresolved. [Kraken specification](https://docs.kraken.com/api/docs/websocket-v2/ticker/) |
| Public blockchain observations | Block-dependent cadence, chain reorg/finality and historical archive limits. | Apply Phase 06 provider, network and quota gates. Keep addresses separate from inferred owners. [Coin Metrics Community](https://github.com/coinmetrics/data) |
| Authorized news RSS | Dynamic publisher release stream with limited recent articles. | Use explicit licensing for content, excerpts, storage, derivatives, AI and redistribution. Fall back to eligible links/metadata rather than scraping. [BBC feed terms](https://www.bbc.co.uk/usingthebbc/terms/) |
| Public social attention | Platform-dependent cadence and unverified representativeness. Historical archives often limited. | Permit only approved endpoints and validated terms, sampling and privacy practices. No scraping or platform access bypass. [Reddit data API terms](https://redditinc.com/policies/data-api-terms) |

See the [prioritized founder-assisted archive checklist](PHASE_09_RUNBOOK.md#prioritized-founder-assisted-source-checklist) and [extension requirements](REAL_TIME_EVENT_INTELLIGENCE_REQUIREMENTS.md).
