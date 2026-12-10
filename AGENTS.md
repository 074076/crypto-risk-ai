# Engineering instructions

CryptoRisk AI is an open-source cryptocurrency research and portfolio risk platform. Read [the complete vision](PRODUCT_VISION.md), [roadmap](ROADMAP.md), and [current status](PROJECT_STATUS.md) before editing. Use [architecture](ARCHITECTURE.md), [methodology](METHODOLOGY.md), [data sources](DATA_SOURCES.md), and [decisions](DECISIONS.md) as the design record. Use the [requirements matrix](REQUIREMENTS.md) for feature acceptance and dependencies, the [research framework](RESEARCH_FRAMEWORK.md) for evidence standards, and the [threat model](THREAT_MODEL.md) for planned security controls.

## Phase workflow

1. Inspect the checkout, existing documentation, Git state and prior phase evidence. Work on one explicitly selected phase. Start from the human-approved predecessor and preserve unrelated user changes.
2. Use a separate branch for each phase. Phase 00 uses `phase-00/architecture-and-planning`. Never work directly on `main`, merge without human approval, or start the next phase without that review.
3. Implement the phase in testable changes. Keep provider adapters, storage, financial calculations, presentation and narrative generation separate. Use type hints, explicit units, meaningful names and small, documented interfaces. Protect established behavior and version any incompatible schema or methodology change.
4. Record test commands, environment, data or fixture versions, outcomes, and limitations. Keep passed, failed, skipped and unrun checks distinct. Update [status](PROJECT_STATUS.md), [roadmap](ROADMAP.md), [changelog](CHANGELOG.md), and [known issues](KNOWN_ISSUES.md); update research and decision records as applicable.
5. Commit the phase and prepare a separate pull request against the approved base for human review. Include scope, tests, provider and methodology evidence, remaining limitations, and the handoff. Address review corrections in the existing phase PR. Leave merging to human approval.

## Research and data rules

- Use free, legally accessible sources. Obtain explicit approval before adding any paid dependency. Use the [provider approval procedure](DATA_SOURCES.md#provider-sign-off) to record dated evidence, permitted uses and production approval per endpoint and dataset. Use approved endpoints and honor rate limits.
- Never fabricate data, events, source citations, sentiment, investor intent or API responses presented as live. Label observed, hypothetical, unavailable and synthetic-test data. Never fill a missing observation with zero by default.
- Record event, publication, availability and retrieval times as applicable. Respect point-in-time versions, delistings and release lags. Review look-ahead, leakage, survivorship, overlapping samples and multiple comparisons.
- Document formulas, input eligibility, units, conventions, uncertainty and failure conditions. Include independent expected values for material calculations. Require qualified human review before treating new or changed methods as release-ready.
- Default to deterministic research and narrative generation. Treat external content and model output as untrusted. Keep portfolio data local by default. Never request exchange trading credentials, private keys, seed phrases or signing permissions.

## Quality gates

- Run relevant deterministic tests, application launch and functional smoke checks once an app exists. In Phase 00, use the [reproducible documentation check](docs/PHASE_00_VALIDATION.md).
- Exercise missing, malformed, duplicate, stale and partial data, API failures, and recovery. Validate permitted provider access with optional live smoke tests. Report blocked sources with the endpoint and reason. Leave default CI independent of live providers.
- Review financial assumptions, dependency and data licences, secure input handling, and compatibility with earlier modules. Report incomplete or unavailable functionality explicitly. Document the reproducible commands and outcomes for reviewers.
