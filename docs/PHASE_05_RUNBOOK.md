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

## Founder-assisted official files

If the Cloud network lacks the official hosts, open these candidate URLs from Safari in a location where the providers permit access. Save the original responses and attach them as files. This Cloud run could not confirm their existence. Keep each ZIP's original filename and include its companion checksum when the provider supplies one. Funding and candle rows do not identify the instrument independently, so admit imports only with a matching companion and stated official provenance. Use the same month for funding and futures candles, and include daily positioning files for both endpoints of the comparison and the matching Spot period. Loading these inputs creates a historical research snapshot.

| Input | BTC | ETH |
| --- | --- | --- |
| November 2026 settled funding | [ZIP](https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip.CHECKSUM) | [ZIP](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2026-11.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2026-11.zip.CHECKSUM) |
| December 9, 2026 OI and positioning | [ZIP](https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-12-09.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-12-09.zip.CHECKSUM) | [ZIP](https://data.binance.vision/data/futures/um/daily/metrics/ETHUSDT/ETHUSDT-metrics-2026-12-09.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/daily/metrics/ETHUSDT/ETHUSDT-metrics-2026-12-09.zip.CHECKSUM) |
| November 2026 daily futures candles | [ZIP](https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-11.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-11.zip.CHECKSUM) | [ZIP](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1d/ETHUSDT-1d-2026-11.zip) · [CHECKSUM](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1d/ETHUSDT-1d-2026-11.zip.CHECKSUM) |

Save the response from the [scoped CFTC JSON candidate](https://publicreporting.cftc.gov/resource/gpe5-46if.json?cftc_contract_market_code=133741&%24limit=500&%24order=report_date_as_yyyy_mm_dd%20DESC). Include the official [TFF Futures Only dataset page](https://publicreporting.cftc.gov/Financial-Data/Traders-in-Financial-Futures-Futures-Only/gpe5-46if) and any actual [COT release calendar](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm) evidence available. Preserve the raw report-type and report-ID fields. Do not populate missing report fields. These URLs were blocked by Cloud before an upstream response.

In Derivatives, select **Official response import**, the period and the matching metric. Load each source separately into the same collection. The coverage and feature panels show which clocks align. Choose a common close or a native frequency. Revoking the Binance Vision scope or clearing the collection removes retained samples from the session.
