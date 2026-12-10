# Phase 01 validation

The Phase 01 evidence is recorded below. The [runbook](PHASE_01_RUNBOOK.md) contains the clean installation and authorized live verification procedure.

| Check | Outcome |
| --- | --- |
| Local pytest | 49 passed on Linux CPython 3.12.14. Covers synthetic provider tests, security boundaries, revision replay, retraction, rollback, cache preservation, backup/restore and both UI data modes. |
| Chromium UI | Passed against a running Streamlit process. Confirmed the unavailable Live view, selected Offline demo, and rendered the labeled candlesticks and volume. |
| Live provider smoke | Blocked. Coinbase and Kraken returned Cloud CONNECT 403 before any provider response; production approval is pending. |
| Planned financial and later phase tests | Skipped. The Phase 01 terminal handles closed bars and coverage. |

For local verification from the repository root:

```sh
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file requirements-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r requirements-audit.txt
git diff --check origin/main...HEAD
```
