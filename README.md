# CryptoRisk AI

CryptoRisk AI is an open-source research project for cryptocurrency market intelligence and portfolio risk. It aims to connect market behaviour, quantitative risk, on-chain activity and macroeconomic evidence in one research terminal.

Phase 01 delivers the first BTC/USD daily candle workspace. The offline demo is functional and displays clearly labeled synthetic prices and volumes. The CoinLore local live evaluation is available. Production data rights and streaming acceptance remain open.

## Get started

### Continuous local research

On Windows, install Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/), then open `start-cryptorisk.cmd` from the checkout. The launcher installs the locked dependencies on first use. On Linux, use the same locked environment and launch the application with `uv run --locked python -m cryptorisk.operations.launch`.

Open **Continuous intelligence → Permissions and alerts** to review the source terms and enable the data you want. Initial acquisition and historical gap backfill proceed automatically. The collector works while the launcher is running even with the browser closed. Closing the launcher or turning the computer off pauses collection. Restart the launcher to resume from saved checkpoints. Collection and alert consent are shared by browser sessions in this single-operator local installation. Private portfolio state remains in its authorized browser session.

The operating lanes cover attributed Alternative.me sentiment, original Solana/Anza client software publications and checksum-verified completed Binance Spot daily closes for BTC, ETH and SOL in USDT. **System health** shows deadlines and failures. **Alert history** shows local consented price notices and withdrawals. **Daily briefing** displays new or revised authorized receipts. [Operating scope and genuine validation](docs/PHASE_12_IMPLEMENTATION.md)

### Dashboard without continuous collection

From the checkout root with Python 3.11 and uv installed:

```sh
uv sync --locked --python 3.11
uv run --locked streamlit run app.py
```

Open the local URL printed by Streamlit and select **Offline demo**. The [Windows runbook](docs/PHASE_01_RUNBOOK.md) includes installation, smoke-test and database backup instructions. See [CONTRIBUTING.md](CONTRIBUTING.md) for development checks.

## Live market evaluation

An opt-in, local-only CoinLore overview shows actual USD quotes and closed BTC/ETH daily history. It polls every three minutes while the page is open. Streaming and production rights review remain open. See the [Windows launch instructions](docs/PHASE_01_RUNBOOK.md#coinlore-local-evaluation-and-streaming-egress) and [live gate evidence](docs/LIVE_DATA_VERIFICATION.md).

## Project documentation

- [Product vision](PRODUCT_VISION.md)
- [Development roadmap](ROADMAP.md) and [requirements traceability](REQUIREMENTS.md)
- [Architecture and component boundaries](ARCHITECTURE.md)
- [Financial methodology](METHODOLOGY.md) and [research framework](RESEARCH_FRAMEWORK.md)
- [Provider evaluation and coverage](DATA_SOURCES.md)
- [Security threat model](THREAT_MODEL.md)
- [Project status](PROJECT_STATUS.md) and [Phase 01 validation](docs/PHASE_01_VALIDATION.md)
- [Engineering instructions](AGENTS.md)
- [Technical decisions](DECISIONS.md), [changelog](CHANGELOG.md) and [known issues](KNOWN_ISSUES.md)

The original project code is licensed under the [MIT License](LICENSE). Third-party datasets and content have their own terms.

## Phase 02 preview

Choose **Portfolio** for manual holdings or a private transaction ledger. With the approved CoinLore local mode enabled, the app can value eligible USD positions and run descriptive BTC and ETH research on shorter eligible windows. The one-year coverage and historical tail gates remain unmet. Follow the [Windows runbook](docs/PHASE_02_RUNBOOK.md) and review [validation](docs/PHASE_02_VALIDATION.md) before relying on the estimates.

## Phase 03 technical research

Choose **Technical Analysis** in the local Streamlit sidebar. Use the synthetic demonstration offline, or enable existing CoinLore authorization for daily BTC and ETH reference history. [Local runbook](docs/PHASE_03_RUNBOOK.md) · [Data coverage](docs/PHASE_03_DATA_COVERAGE.md)

### Phase 03 review follow-up

The local technical workspace offers independently derived CoinLore daily/weekly comparison and opt-in Binance Vision Spot USDT intraday research. Follow the separate provider terms and startup flags in the [runbook](docs/PHASE_03_RUNBOOK.md).

## Investor Psychology

Select **Investor Psychology** to explore published sentiment, explicitly limited behavioural hypotheses and BTC/ETH historical cohort research. Use **Synthetic demonstration** to exercise the workspace offline. Observed sentiment needs a verified, eligible Alternative.me connection. No paid service is required. [Phase 04 runbook](docs/PHASE_04_RUNBOOK.md)

## Market Participation Intelligence

Open the local workspace to inspect scoped BTC and ETH Spot activity and participation evidence. Official futures and CFTC archive import modes and labeled formula fixtures are available. Published data use and coverage depend on the source. [Phase 05 runbook](docs/PHASE_05_RUNBOOK.md)

The local Backtesting Laboratory runs retrospective experiments on BTC/USD, ETH/USD and separately identified Binance Vision SOL/USDT spot. Forecast release remains withheld. [Phase 10 runbook](docs/PHASE_10_RUNBOOK.md)

Phase 10 remediation adds [matched retrospective feature comparisons](docs/PHASE_10_FEATURE_ABLATION.md) and an [opt-in local historical acquisition utility](docs/PHASE_10_DATA_ACQUISITION_UTILITY.md). The permanent BTC, ETH and SOL predictive-release gate remains open.

### Evidence-backed assistant

The local **CryptoRisk AI Assistant** workspace explains market conditions with nine report sections, historical comparisons and traceable source clocks. Select a concise or detailed view. Portfolio stress uses a consented frozen valuation. Core functionality runs without a paid service, external AI model, API key or manual dataset handling. [Phase 11 usage, limitations and validation](docs/PHASE_11_IMPLEMENTATION.md)

### Windows operations and private iOS

Open `start-cryptorisk.cmd` to prepare locked dependencies and open the local terminal. Use `repair-cryptorisk.cmd` if preparation fails. Close the local and mobile windows before using `backup-cryptorisk.cmd` or `update-cryptorisk.cmd`. Updates require an explicitly selected approved commit from official main. Keep the dated backup private.

Review the live Spot and original government publication permissions in **Continuous intelligence**. The optional mobile companion can open on an authorized iPhone or iPad over private Tailscale HTTPS. [Private mobile setup](docs/IOS_ACCESS_GUIDE.md) · [Phase 12A source and operating evidence](docs/PHASE_12A_REMEDIATION.md)
