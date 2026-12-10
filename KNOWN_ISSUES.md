# Known issues and risks

This record tracks research and delivery limits identified in Phase 00 and remaining gaps in the Phase 01 implementation.

| Priority | Limitation or risk | Impact and next check |
| --- | --- | --- |
| High | Cloud proxy blocks the candidate live endpoints. | Phase 01 needs a policy-approved host and a successful live response before declaring live market ingestion ready. Confirm access independently of service geography or terms. |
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

- **Live integration blocked.** Current Cloud policy blocks the Coinbase Exchange and Kraken API and documentation/terms probes with CONNECT 403. The selected provider needs authorized outbound access and a signed-off terms record before a live adapter, storage and UI result can be accepted. See the [Windows live procedure](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke).
- The Phase 01 app supports BTC/USD spot daily only. BTC/ETH valuation, multiple timeframes, actions and point-in-time universe coverage have unmet C2–C5 gates.
- The first database has a coordinated single writer. Stop the app before another process uses the same database for backup, restore or smoke testing. Public or multi-user deployment needs a separate review.

### Review correction limits

- Schema v2 carries forward legacy receipts and their evidence. The verified recording frontier for imported v1 receipts starts at migration. Their previous commit order is not independently recoverable. Revalidate ambiguous previously accepted values against an approved source.
- Provider quota coordination covers processes that share one local data directory. Separate directories, computers, or deployments need operational coordination before relying on a shared upstream quota.
- Coverage eligibility describes the integrity of the requested grid. It does not establish live approval, valid statistical samples, point-in-time universe membership or readiness for any Phase 02 metric.

## Current live market evaluation limits

- CoinLore current and historical REST connectivity is working in the selected Cloud. Kraken REST comparison also worked. Tested WebSocket hosts remain denied at the Cloud proxy.
- CoinLore records reference snapshots every few minutes and 365 closed daily bars. Intraday candles, longer VaR-ready samples and streaming are not supported by this evaluation.
- Production sharing, disk retention, publicly served derived outputs and AI data use require rights review. Cache expiry is enforced on access and the process holds no persisted provider values. Hosting, distributed coordination and continuous uptime are unverified.
