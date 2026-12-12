# Phase 09 local runbook

Start `uv run --locked streamlit run app.py --server.address 127.0.0.1`. Select Global Market Overview, Market Regime Analysis, Research Indices or CryptoRisk AI Assistant. Enable attributed local noncommercial archive research and explicitly read each named eligible archive. If the Blockchain Intelligence workspace already holds the shared collection, use that workspace to load or revoke it. Existing optional CoinLore settings enable a separate named quote subset. Choose the asset, the information view and the UTC close. Use the latest admitted close option for retrospective studies. The visible archive date may lag the current date.

To include Alternative.me Bitcoin-oriented sentiment, admit the official founder response in Investor Psychology and then select **Include admitted Bitcoin-oriented sentiment**. To add private risk context, freeze a valuation under Portfolio and enable the assistant's portfolio toggle. Reset clears the conversation. No preview requires a subscription or key.

## Prioritized founder-assisted source checklist

Keep original bytes outside Git. Record the download time, original series and terms. The following are candidate sources. Existing approved paths can be reacquired in the app. Review permission before adding any new endpoint.

| Priority | Publisher and requested historical scope | Official link and filename |
| --- | --- | --- |
| 1 | Coin Metrics SOL community archive. Need continuous eligible USD daily returns across the Phase 10 evaluation, beyond the seven available closes. | [sol.csv](https://raw.githubusercontent.com/coinmetrics/data/master/csv/sol.csv) |
| 2 | Binance Vision SOL spot instrument. Obtain original daily USDT archive and companion checksums for a distinct venue instrument, including completed periods from verified listing onward. This cannot fill a USD reference series. | [SOLUSDT-1d-2026-05.zip](https://data.binance.vision/data/spot/monthly/klines/SOLUSDT/1d/SOLUSDT-1d-2026-05.zip) and [SOLUSDT-1d-2026-05.zip.CHECKSUM](https://data.binance.vision/data/spot/monthly/klines/SOLUSDT/1d/SOLUSDT-1d-2026-05.zip.CHECKSUM) |
| 3 | Coin Metrics catalog route candidate. Need listing, delisting, market identity and historical timestamps, including failed instruments. Maintain original JSON and usage approval. | [coin-metrics-catalog-markets.json](https://community-api.coinmetrics.io/v4/catalog/markets) |
| 4 | ALFRED founder export. Preserve publication and revision vintages for a 2015–present study where available. Supply each originally delivered format. | [CPIAUCSL vintages](https://alfred.stlouisfed.org/series?seid=CPIAUCSL), [UNRATE vintages](https://alfred.stlouisfed.org/series?seid=UNRATE), [WALCL vintages](https://alfred.stlouisfed.org/series?seid=WALCL) |
| 5 | CFTC long-run market-identity and release research. Preserve report dates, provenance and corrections. | [CFTC TFF Futures Only](https://publicreporting.cftc.gov/Financial-Data/Traders-in-Financial-Futures-Futures-Only/gpe5-46if) |
| 6 | Retail attention and traditional benchmarks. Use original search exports with geographic and sampling context and consult the earlier crisis rights matrix. | [Google Trends](https://trends.google.com/trends/) · [Phase 08 official sources](PHASE_08_RUNBOOK.md#founder-assisted-download-checklist) |

Run `uv run --locked pytest`, `uv run --locked ruff check src tests app.py` and `uv run --locked ruff format --check src tests app.py` for offline review. Use the locked export and `pip-audit --require-hashes --disable-pip` for dependency validation.
