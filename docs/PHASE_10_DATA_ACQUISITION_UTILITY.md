# Local data acquisition

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and open Command Prompt in the CryptoRisk AI folder. Double-click `acquire-data.cmd` for examples. Running a command without source authorization only shows the planned official URLs, file count, terms and maximum payload. It requires no provider connection.

```bat
acquire-data.cmd coin-metrics BTC community
acquire-data.cmd binance-vision ETH funding --start 2026-09 --end 2026-11
```

After reviewing the displayed terms, repeat a command with the explicit source name in the local storage grant.

```bat
acquire-data.cmd coin-metrics BTC community --authorize-local-storage coin-metrics
acquire-data.cmd binance-vision ETH funding --start 2026-09 --end 2026-11 --authorize-local-storage binance-vision
```

The equivalent macOS/Linux command starts with `uv run --locked python -m cryptorisk.predictive.acquisition`. By default files go under `CryptoRisk-Data` in the user home directory. Use `--folder` to select a different location outside Git. A single run is capped at 120 requests before checksum requests. Choose `"futures daily"` for monthly candles and `positioning` for completed UTC dates in YYYY-MM-DD format. BTC and ETH derivatives use the existing instrument registry. SOL Community snapshots use USD reference conventions. SOL derivatives archives require a separate instrument review.

Completed files are rehashed and revalidated on rerun. Interruptions within a file retry that entire file. Existing completed files are skipped. HTTPS uses certificate validation and fixed host/routes. Redirects and credential parameters are rejected. Source-specific time and size budgets, publisher checksum checks when delivered, archive expansion and member checks, atomic payload and manifest replacement and persistent Retry-After cooldown protect the acquisition. A validation failure leaves no new eligible manifest. Imported files still go through the Phase 05 or Phase 06 production import screen. The ZIP checksum companion remains separate. The manifest records actual receipt and content fingerprint. It does not confer machine-learning, AI-processing or redistribution rights.

The Coin Metrics official endpoint served genuine reference data to the existing production importer and browser during this remediation. The utility passed an offline interruption, retry, verified-existing and oversize simulation. Binance ZIP requests from Cloud encountered CONNECT 403 before a provider response. The dry run generated three exact ETH funding URLs with a 12 MB bound. New persisted acquisition requires a source grant in the local command, and the Windows launcher was reviewed as text in Cloud.

## Ordered data gaps

| Dataset | Needed for | Next eligible route |
| --- | --- | --- |
| BTC and ETH funding and futures candles across 2019–present | Derivatives experiments, IDX-02/03/06 | Choose allowed periods under the Binance Vision local scope. Positioning is day-specific and must additionally pass exact OI boundary and feed coverage checks |
| SOL historical USD OHLCV, USD reference and contract-vintage metadata | Independent denomination research and SOL derivatives | Preserve SOL/USDT. Review officially published SOL contractual specifications and archive rights before enabling downloads. No approved generic SOL derivative mapping |
| ALFRED release vintages and release clocks | Historical macro decisions and IDX-07 | Use Phase 07 attested ALFRED import only after series/vintage and storage review. Latest-revised CSVs retained locally, no repeated request |
| Official depth/spread snapshots and verified liquidations | IDX-06/08, trade execution and matched anomaly studies | Seek legitimate historical access or prospectively record eligible coverage. Aggregate funding and candles cannot fill this gap |
| Dated universe, listing/delisting and historical sector membership | IDX-09, survivorship-resistant tests | Acquire publisher notices and retain effective dates. Separately establish usable history and fitting rights |
| Search/social activity, issuer flows and CFTC positions | IDX-04/05 | Source terms, matched populations and publication clocks remain required. No generic scraping route |
| Verified official event releases, routine control dates and synchronized intraday prices | Event families and rapid-reaction evaluation | Use official releases listed in [event expansion](PHASE_10_HISTORICAL_INCIDENT_EXPANSION.md). A comprehensive independently labeled set remains unavailable |

All planned provider families outside the fixed registry require route, schema, coverage and usage review. The roadmap does not assume historical storage, fitting or redistribution rights from public accessibility.

Use `acquire-data.cmd binance-vision SOL "spot daily" --start 2025-01 --end 2026-11` to preview completed monthly SOL/USDT Spot OHLCV ZIPs. The validator handles the official milliseconds-to-microseconds transition and applies the existing OHLCV checks. These files receive a private manifest and coverage review. The existing SOL laboratory still obtains its admitted model observations from the validated REST route. Genuine Spot ZIP access from Cloud remains unverified.

A genuine authorized CLI smoke on 2026-12-12 at 16:03:39 UTC downloaded BTC Community CSV (2,482,497 bytes, 6,351 supplied dates from 2009-01-03 to 2026-05-24, SHA-256 `06495ff8e643432e6948b7b4686ce44fc106217287dabdc1b38351d9ddec46c3`). The rerun verified and skipped the existing file. The restricted source bytes and manifest remain outside Git.
