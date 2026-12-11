# Phase 04 runbook

Run locally using the existing lockfile and a loopback listener.

```sh
uv sync --locked
uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Choose **Investor Psychology**, then **Synthetic demonstration** for an offline walkthrough. The warning remains visible in the workspace. Open **Cohorts** and select seven days in the published Extreme Fear fixture cohort to exercise both the full and the disjoint samples. Change the horizon or additional publication delay to check a different eligibility result. Use the recorded-acquisition option to see backfill restrictions. Cohort uncertainty runs on request.

For eligible observed local use, review the provider's published API guidance, confirm that both official domains are reachable from the environment, and use the existing CoinLore scope. Set `CRYPTORISK_COINLORE_LOCAL=1` and `CRYPTORISK_ALTERNATIVE_ME_LOCAL=1` in the Streamlit process before launch. Use the existing cache check to refresh after the shared cooldown. When the network is unavailable, the workspace explicitly reports status or unavailable studies. Keep the application on loopback. [Provider terms and attribution](https://alternative.me/crypto/fear-and-greed-index/#api)

Compare the displayed history fingerprint, count, date span, latest provider date, index, class, retrieval and lag with the official response. Review withheld cohorts and the price-path exclusions. Do not log or redistribute the complete provider payload as part of the smoke test.

Standard engineering checks:

```sh
uv run --locked pytest -q
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file requirements-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r requirements-audit.txt
git diff --check
```

In Chromium at desktop and 390 CSS pixels, check sidebar selection, sentiment chart, evidence registry, date and acquisition labels, cohort controls, coverage table and source badge. Return to Portfolio and Technical Analysis for regression smoke checks. Use the observed and fixture flows separately. [Coverage evidence](PHASE_04_DATA_COVERAGE.md)


## Independent review follow-up

On loopback, choose **Official response import** to supply an official JSON response saved from the index API. Select the provenance acknowledgement. The parser records the local time and validates the bytes without contacting the provider. Uploaded data stay in the local session, and recorded-acquisition mode is unavailable for the historical import. A stale upload cannot establish current sentiment. [Official API terms](https://alternative.me/crypto/fear-and-greed-index/#api)

The direct source option requires a permitted connection to `api.alternative.me`. A denied Cloud CONNECT can be addressed through the running Codex environment's allowed-host settings. Keep existing policy and TLS verification. For live smoke checks use the base URL, `?limit=1`, `?limit=0` and `?limit=0&format=json`, and record proxy and origin status separately. Source permission remains distinct from connectivity.

In the Cohorts tab, verify that delivered counts reconcile. Change publication delay and recorded timing and compare the exact available candidate grid. Open the resampling sensitivity only after the gates pass. In the Evidence tab, expand all 12 cycle rows and inspect their contrary and missing inputs. Use the 390 CSS pixel viewport to check these controls.

The historical dashboard labels an uploaded reading as **Archived index**. If either CoinLore reference is unavailable, use **Retry CoinLore price histories** after the shared request cooldown. The upload remains in the local session. [Genuine validation](PHASE_04_GENUINE_VALIDATION.md)
