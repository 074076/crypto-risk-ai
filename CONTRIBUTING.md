# Contributing

Read the [roadmap](ROADMAP.md), [requirements](REQUIREMENTS.md) and [current status](PROJECT_STATUS.md). Start on a feature or phase branch from the reviewed baseline. Describe intended behavior, evidence and gaps in a separate pull request. Human review precedes merging or starting the next phase.

Use the [installation instructions](README.md#get-started) for Python and uv. From the repository root run:

```sh
uv sync --locked
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv run --locked pytest -q
```

Use the deterministic synthetic fixture cases for tests and disclose any new data rights, source timing assumptions and missing values. The default suite needs no provider permissions. Use the [authorized provider procedure](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke) when a change requires genuine live evidence. Review the [threat model](THREAT_MODEL.md) before adding a route, dependency, storage change or data input. Avoid posting portfolio data or potential credentials in Issues or PRs.
