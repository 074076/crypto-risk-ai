# Project status

**Current milestone:** Phase 00 — Architecture and research. The phase branch is `phase-00/architecture-and-planning`. Its base is `main` at `cf6174e625d84b68051fbb7e583348e4a6a671d2`, which contained a README, MIT licence and Python-oriented ignore rules.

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
- Application launch, automated application tests, runtime security validation and provider integration tests await implementation. Phase 01 is pending human review of the corrections.

## Next gate

Human review of the Phase 00 pull request. Phase 01 needs a branch from the approved baseline, a reproducible install, tested storage and validation contracts, and documented permitted access to a first live BTC/USD daily-candle source. See the [handoff](ROADMAP.md#phase-01-handoff).
