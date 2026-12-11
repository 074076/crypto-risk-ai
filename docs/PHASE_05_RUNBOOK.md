# Phase 05 local runbook

Install only the locked existing dependencies and launch on loopback.

```sh
uv sync --locked
uv run --locked streamlit run app.py --server.address=127.0.0.1
```

Open **Market Participation Intelligence**, choose BTC or ETH, then choose a research workspace. **Retail** loads a current bounded Spot execution sample. Select the quote-notional threshold after fetching. **Participation comparison** loads the daily Spot turnover and signed taker fields. Both require the attributed noncommercial scope acknowledgement. **Derivatives** offers the fixed historical archive routes. Choose settled funding, five-minute OI/positioning or daily futures activity and a completed period, then choose direct acquisition or upload the selected official ZIP. The exact source link appears beside the control.

**Institutional** shows product candidate links and accepts a BTC futures-only CFTC public-export JSON through the official source attestation. Uploads use local receipt time and content fingerprints. Historical publication instants and live updates remain distinct. Use **Synthetic demonstration** for labeled formula and evidence examples.

A Cloud CONNECT 403 means access is blocked at the configured network boundary. Only approved provider domains are appropriate for environment allowlist changes. Local operation and official imports need no paid subscription or trading credentials. Network grants remain separate from provider rights.

```sh
uv run --locked pytest -q
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file /tmp/phase05-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r /tmp/phase05-audit.txt
git diff --check
```

Normal CI uses deterministic fixtures and has no provider dependency. Smoke evidence is recorded separately. [Validation](PHASE_05_VALIDATION.md)
