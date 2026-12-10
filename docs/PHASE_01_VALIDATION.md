# Phase 01 validation

The Phase 01 evidence is recorded below. The [runbook](PHASE_01_RUNBOOK.md) contains the clean installation and authorized live verification procedure.

| Check | Outcome |
| --- | --- |
| Clean installation and local pytest | Linux CPython 3.11.18 and 3.12.14 installed from clean Git archives. Both runs passed all 49 tests and the Ruff checks. Covers synthetic provider tests, security boundaries, revision replay, retraction, rollback, cache preservation, backup/restore and both UI data modes. |
| Chromium UI | Passed against a running Streamlit process. Confirmed the unavailable Live view, selected Offline demo, and rendered the labeled candlesticks and volume. |
| GitHub Actions | The first runs passed both Linux jobs and the dependency audit. Windows identified an exclusive-file-lock failure during backup. The backup now closes the checkpointed connection while copying and the test verifies it reopens successfully, including after a failed copy. See [the PR checks](https://github.com/074076/crypto-risk-ai/pull/2/checks) for the current result. |
| Dependency and security checks | Local hashed dependency audit reported no known vulnerabilities. Tests exercise route/redirect restrictions, bounds, redaction, approval, cache isolation, restore and SQL parameter use in the persistence path. |
| Documentation and scope | 54 links and anchors verified. The product vision matches the approved main revision byte for byte. |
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
