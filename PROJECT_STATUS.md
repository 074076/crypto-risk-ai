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
| Development and CI | Locked Python tooling, reproducible commands and a least-privilege quality/audit workflow. See the [validation record](docs/PHASE_01_VALIDATION.md) for actual results. |
| Market models and DuckDB | Verified offline with transactional commit watermarks, quarantined conflicts, migration from schema v1, revision/retraction replay, backup/restore and a continuous 2,001-bar synthetic query. |
| UI | BTC/USD daily charts, separate freshness, coverage and quality signals, provider availability, latest eligible candle and its confirmation. Offline demo and unapproved-live states verified. |
| C1 and DATA-01 live integration | **Blocked**. Actual, attributed local CoinLore REST quotes and BTC/ETH history are working. Kraken REST is reachable. Kraken WebSocket streaming is verified in the loopback dashboard. Production rights sign-off remains open. |
| C2, C3 and C4 | **Unmet**. BTC/ETH multi-asset/FX coverage, intraday venue coverage and sentiment studies still need eligible source evidence. |
| C5 | **Out of scope for Phase 01 and unmet**. The point-in-time universe and historical simulation workflow await their owning phases. |

## Next gate

The founder requires live-data production gates before Phase 01 approval or Phase 02. PR #2 contains a restricted local CoinLore polling evaluation. CoinLore local live monitoring and historical research can proceed under published API permission. Kraken streaming is technically verified; applicable local third-party app rights remain open. Public deployment, durable retention and AI processing have separate gates. Phase 02 awaits independent review and founder approval. The [review mapping](docs/PHASE_01_REMEDIATION.md) and [test evidence](docs/PHASE_01_VALIDATION.md) describe the correction scope. Use the [authorized local Windows procedure](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke) to produce live evidence when rights and access allow.

See the [live gate assessment](docs/LIVE_DATA_VERIFICATION.md) and [provider selection](docs/LIVE_DATA_PROVIDER_SELECTION.md).
