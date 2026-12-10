# Phase 01 development and operator runbook

## Windows installation

Use Windows PowerShell. Install Git, Python 3.11 and uv if needed. Open a new PowerShell window after the installations so its PATH is refreshed. If Windows prompts for package agreements, review them before accepting.

```powershell
winget install --id Git.Git --exact
winget install --id Python.Python.3.11 --exact
py -3.11 -m pip install uv==0.13.9
```

Clone the review branch and launch from the repository root. If it is already cloned, switch to the branch in your existing checkout.

```powershell
git clone --branch phase-01/core-infrastructure https://github.com/074076/crypto-risk-ai.git
cd crypto-risk-ai
py -3.11 -m uv sync --locked --python 3.11
py -3.11 -m uv run --locked --python 3.11 streamlit run app.py
```

Open the local address printed by Streamlit, normally `http://localhost:8501`. Select **Offline demo** to view the synthetic BTC/USD candles, volume, and one or more missing days. Use **Date range** to change the visible period. Press Ctrl+C in PowerShell when done. The default Live view displays its approval status and does not request data until a recorded approval is present and you click **Refresh market data**.

```powershell
py -3.11 -m uv run --locked --python 3.11 pytest -q
py -3.11 -m uv run --locked --python 3.11 ruff check src tests app.py
py -3.11 -m uv run --locked --python 3.11 ruff format --check src tests app.py
```

On Linux or macOS, use `uv sync --locked --python 3.11` and `uv run --locked streamlit run app.py` from the root with the same uv version. The uv lock records versions and artifact hashes. The initial application binds to loopback for local use. See the [dependency inventory](DEPENDENCIES.md).

## Authorized Windows live smoke

1. Review the [candidate endpoints, current evidence, and approval specification](../DATA_SOURCES.md#phase-01-provider-verification). Confirm a lawful route in your region and terms for retrieval and local validation, including applicable storage, display and derived-use rights and attribution. Do not proceed without the relevant rights or use a different network to bypass a restriction. Coinbase is the first candidate. If you approve Kraken instead, use its corresponding endpoint, provider value and query. Public Phase 01 routes require no credentials.
2. From an authorized Windows network, check the Coinbase endpoint with a bounded read-only request. Review the returned HTTP status and eligibility against the provider record. For Kraken, substitute `https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440`.

```powershell
curl.exe --fail --show-error --silent --max-time 20 -o NUL -w '%{http_code}\n' 'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400'
```

3. Create an ignored local record with the shape below. Fill the review ID, your jurisdiction, reviewer, exact terms citation/version, attribution, actual review/expiry dates and reviewed per-second rate. Set each rights field true only where the terms or applicable permission supports it. `local_smoke` permits bounded local verification in a separate store and does not imply production approval. `reachable` and `schema_verified` can remain false until verified. Keep `production_approved` false in this scope. Approval records are operator attestations, not legal certifications by the application.

```json
{
  "scope": "local_smoke",
  "review_id": "replace-with-your-review-id",
  "provider": "coinbase",
  "endpoint": "https://api.exchange.coinbase.com/products/BTC-USD/candles",
  "region": "replace with reviewed region",
  "reviewer": "replace with accountable reviewer",
  "terms_reference": "replace with exact terms URL and version",
  "reviewed_on": "YYYY-MM-DD",
  "expires_on": "YYYY-MM-DD",
  "attribution": "replace with required display attribution",
  "reachable": false,
  "schema_verified": false,
  "terms_reviewed": false,
  "storage_permitted": false,
  "display_permitted": false,
  "derived_analytics_permitted": false,
  "redistribution_permitted": false,
  "production_approved": false,
  "requests_per_second": 1
}
```

Save as `local-provider-approval.json`. From a PowerShell window in the checkout set the environment, ensure Streamlit is stopped, and run the smoke command:

```powershell
$env:CRYPTORISK_PROVIDER = 'coinbase'
$env:CRYPTORISK_APPROVAL_FILE = (Resolve-Path .\local-provider-approval.json).Path
$env:CRYPTORISK_DATA_DIR = (Join-Path $PWD.Path '.cryptorisk')
py -3.11 -m uv run --locked --python 3.11 python -m cryptorisk.cli smoke
```

A successful check requires all seven requested daily bars to be eligible, current and free of unresolved quarantine. It prints closed-candle coverage, missing intervals and the persisted refresh timestamp. Partial, stale or conflicted data leaves the smoke check incomplete. The CLI requires a fresh retrieval, validated/persisted candles with a recent close, and a receipt hash. It reopens DuckDB before checking the stored result. Capture the nonsecret output plus request status and UTC time. Repeat after the 15-minute refresh cooldown to verify no duplicate closed observations are introduced by polling. Compare coverage for the same date window as well as any justified revisions. Record rights and approved display scope before using any real data in a public report.

4. Start Streamlit from the same PowerShell session, leave **Live** selected, and choose **7 days**. Check that the provider, refresh time, candle count, gap count, charts and latest candle agree with the recorded smoke output for that window. An end-to-end gate needs both the CLI and this UI check, plus applicable rights and documented review evidence.

```powershell
py -3.11 -m uv run --locked --python 3.11 streamlit run app.py
```

When finished, stop Streamlit and clear the shell-local settings with `Remove-Item Env:CRYPTORISK_PROVIDER, Env:CRYPTORISK_APPROVAL_FILE, Env:CRYPTORISK_DATA_DIR`. If the request or rights check is blocked, record the blocker and use **Offline demo**. To seek a Cloud recheck, an environment owner can add only the chosen API hostname to the approved HTTPS destinations, preserve existing settings, and rerun the authorized read. The app does not grant network permissions.

## Database backup and restore

Stop Streamlit and other processes using the file. These commands are from the root. Replace paths with your existing database, a new destination, and the matching origin. Retain provider data only as allowed by the dataset approval. The CLI validates schema and origin for restore and requires a new destination. It does not replace an existing store.

```powershell
py -3.11 -m uv run --locked python -m cryptorisk.cli backup .cryptorisk/demo.duckdb .cryptorisk/demo-backup.duckdb --origin synthetic-test
py -3.11 -m uv run --locked python -m cryptorisk.cli restore .cryptorisk/demo-backup.duckdb .cryptorisk/demo-restored.duckdb --origin synthetic-test
```

For observed or local-smoke databases use `--origin observed`. Keep the restored file and original separate while inspecting the contents. Move a restored file into the configured database path only after stopping all consumers and confirming the desired recovery point.

### C1 operator sign-off

- Record the chosen venue, HTTPS endpoint, effective terms version, jurisdiction, provider eligibility and data retention, storage, attribution, display and derived-use rights. Confirm that each planned use is permitted and the local attestation matches it. Keep the evidence secure.
- Record the bounded request status, verified response schema and units, UTC acquisition timestamp, expected and observed candle dates, missing or quarantined intervals, and applicable quotas. For a rate limit, wait until the recorded provider-wide deadline. Switching date ranges cannot bypass it.
- Compare the successful CLI result, persisted receipt and approved UI reading, then repeat after the permitted cooldown. A provider response or local attestation alone does not complete C1.
- Review the resulting evidence independently and record the sign-off in the provider registry. If any check fails or is blocked, keep C1 open and use the offline demo for local testing.

Keep one shared data directory for local CLI and app use so both respect the same provider schedule. Stop the app before backup or restore. Backup copies validate SHA-256 integrity. Retain copies only within the approved dataset retention terms.

## CoinLore local evaluation and streaming egress

On Windows with Git and Python 3.11 installed, clone the Phase 01 branch or open PowerShell in its checkout. Review the [limited local provider scope](LIVE_DATA_PROVIDER_SELECTION.md) before enabling it.

```powershell
py -3.11 -m pip install uv==0.13.9
git clone --branch phase-01/core-infrastructure https://github.com/074076/crypto-risk-ai.git
cd crypto-risk-ai
py -3.11 -m uv sync --locked --python 3.11
$env:CRYPTORISK_COINLORE_LOCAL = '1'
py -3.11 -m uv run --locked --python 3.11 streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit and keep **CoinLore live evaluation** open. It automatically requests a new shared quote batch every three minutes. Select BTC or ETH in **Historical asset**. The first two history requests can wait for shared request pacing. **Check quotes** respects the same budget. The optional `CRYPTORISK_COINLORE_SPACING_SECONDS` setting increases the default two-second provider-wide start spacing, within two to sixty seconds. No API credentials are required. The local-only view uses process memory for market data; persistent files contain quota deadlines only. Run one app process per data directory.

For permitted endpoint verification independent of the UI:

```powershell
$env:CRYPTORISK_COINLORE_LOCAL = '1'
py -3.11 -m uv run --locked python -m cryptorisk.live_check
```

This waits for three distinct provider snapshot timestamps with changing quotes, verifies both daily histories and reports PASSED, FAILED or BLOCKED. Run it where authorized and avoid parallel repeats. The separate Actions workflow is opt-in and requires authorization in the runner jurisdiction. It does not apply production rights or bypass the Cloud policy.

### Kraken streaming evaluation

The Kraken WebSocket host is already reachable from the selected Cloud environment. Enable the mode only after confirming that the terms applicable to your jurisdiction and use permit your evaluation. In PowerShell from the repository root:

```powershell
$env:CRYPTORISK_KRAKEN_LOCAL = '1'
py -3.11 -m uv run --locked --python 3.11 streamlit run app.py --server.address 127.0.0.1
```

Open Streamlit’s local URL and select **Kraken streaming evaluation**. The shared public ticker connects without credentials. **Reconnect ticker** closes the active connection and exercises the automatic recovery path. Inactive or disputed prices are marked stale. After eight consecutive unsuccessful connection attempts, choose **Reconnect ticker** to resume. Use Ctrl+C to stop the evaluation. Review the [provider matrix and unresolved scope](LIVE_DATA_PROVIDER_SELECTION.md#revised-provider-permission-matrix) before enabling other uses. CoinLore’s express API grant does not require individual approval for the covered use.

The CoinLore history smoke check defaults to 365 days. Use `--days 7|30|90|365` to request a different period. It requires a complete, fresh, unquarantined acquisition for the selected window. A local restart may wait up to five minutes after the last history request, or longer if the provider sent Retry-After. The 24-hour history cache lifetime is now process-local.
