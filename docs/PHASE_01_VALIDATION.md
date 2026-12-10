# Phase 01 validation

The Phase 01 evidence is recorded below. The [runbook](PHASE_01_RUNBOOK.md) contains the clean installation and authorized live verification procedure.

## Phase 01 final closure

Independent review confirmed the technical implementation at `dd41b62d40e31537b782a5f48c2fb4dc3cadaa83`. The independently verified [GitHub Actions run 48568480947](https://github.com/074076/crypto-risk-ai/actions/runs/48568480947) completed successfully at that revision.

| Final check | Independently verified result |
| --- | --- |
| Windows Python 3.11 | 97/97 tests passed |
| Ubuntu Python 3.11 | 97/97 tests passed |
| Ubuntu Python 3.12 | 97/97 tests passed |
| Ruff and formatting | Passed |
| Locked dependency audit | No known vulnerabilities reported |

The founder accepts CoinLore's genuine automatically refreshed market prices and historical data as the zero-cost Phase 01 local-use baseline. The [live verification record](LIVE_DATA_VERIFICATION.md#revised-acceptance-decision) shows actual BTC and ETH quote changes and 365/365 eligible daily bars per asset, with zero missing or quarantined bars. Kraken streaming is technically verified and preserved. Applicable third-party application permissions remain unresolved, and unsupported uses stay disabled.

Acceptance is limited to local use. Public deployment, durable data retention, AI processing and authorized real-time streaming remain separate [permission gates](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix). This documentation closure leaves PR #2 open. Neither merge nor Phase 02 may proceed until the founder explicitly authorizes the merge.

## Historical validation records

The earlier results below document the implementation sequence. The final closure table above records the accepted baseline.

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

## Independent review correction evidence

| Check | Result |
| --- | --- |
| Delayed conflicting response | Reproduced at `aeabe12`: 90 replaced 100 even though a later receipt had confirmed 100. The corrected regression retains the accepted event, surfaces 90 as a conflict, and preserves the earlier frozen snapshot. |
| Synthetic multi-batch coverage | 2,001 correctly ordered eligible daily bars, no duplicates or gaps, six acquisition batches, synthetic store only. |
| Local tests and static checks | 64 passed, 0 failed on Linux Python 3.12. Ruff lint and formatting passed. The 49 prior tests remain covered, with conflict assertions updated for preserved quarantine receipts. |
| GitHub Actions | See the [current PR checks](https://github.com/074076/crypto-risk-ai/pull/2/checks) for Ubuntu Python 3.11 and 3.12, Windows Python 3.11 and the hashed dependency audit. |
| Running dashboard | Chromium exercised the default Live-unavailable view and inspected both synthetic charts, coverage wording, a latest-candle confirmation timestamp and the synthetic label. |
| Live C1 | Blocked. Direct API and terms checks for both candidate providers returned a Cloud CONNECT 403. No permissions, production approval or end-to-end live result was confirmed. |

The [remediation map](PHASE_01_REMEDIATION.md) links findings to implementation and tests and identifies the remaining limitations.

## Live integration verification

The independently reviewed baseline had 64 tests. The live changes have 87 regression tests locally, including fixed dataset identity/schema, seven cached candles with only one fresh confirmation, chart display provenance, origin restrictions, strict quote parsing, closed historical data, shared scheduling, Retry-After and stale recovery. See the [live evidence](LIVE_DATA_VERIFICATION.md) and [current PR checks](https://github.com/074076/crypto-risk-ai/pull/2/checks). The default CI tests do not require any live provider or API key.
