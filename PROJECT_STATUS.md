# Project status

**Current milestone:** Phase 00 — Architecture and research. The phase branch is `phase-00/architecture-and-planning`. Its base is `main` at `cf6174e625d84b68051fbb7e583348e4a6a671d2`, which contained a README, MIT licence and Python-oriented ignore rules.

## Delivered

- Complete original specification in [PRODUCT_VISION.md](PRODUCT_VISION.md).
- Ten permanent project documents, a [13-phase roadmap](ROADMAP.md), documented decisions and a step-by-step Phase 01 handoff.
- Architecture and common contracts for provider ingestion, point-in-time storage, research calculations, visualization and evidence-backed narratives.
- Screening and evidence for candidate datasets, plus Phase 01 access and licence gates. [DATA_SOURCES.md](DATA_SOURCES.md)

## Verification

- Git base matched the selected GitHub `main` revision at inspection.
- Official Binance repository documentation and Coin Metrics archive structure were inspected. The direct live provider probes were blocked by Cloud CONNECT 403 before reaching the provider.
- Phase 00 checks passed for byte-for-byte vision preservation, all 13 phase rows, 31 relative document links and anchors, the compounding/drawdown/VaR/Expected Shortfall examples, and documentation-only Git diff hygiene.
- Application launch, automated application tests, runtime security and provider integration tests await implementation. The application, database, financial engines, dashboard and deployment are all planned work.

Reproduce the core checkout and text checks from the phase branch. Set `vision_attachment` to the original master vision file.

```sh
git diff --check origin/main...HEAD
git diff --name-only origin/main...HEAD
cmp PRODUCT_VISION.md "$vision_attachment"
awk '/^\| \*\*[0-9][0-9] — / { count++ } END { print count; exit(count != 13) }' ROADMAP.md
```

## Next gate

Human review of the Phase 00 pull request. Phase 01 needs a branch from the approved baseline, a reproducible install, tested storage and validation contracts, and documented permitted access to a first live BTC/USD daily-candle source. See the [handoff](ROADMAP.md#phase-01-handoff).
