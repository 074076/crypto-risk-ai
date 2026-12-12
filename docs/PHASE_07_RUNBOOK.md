# Phase 07 local research runbook

Run `uv sync --locked` and `uv run --locked streamlit run app.py --server.address 127.0.0.1`. In either Phase 07 workspace enable attributed noncommercial local research. Use the direct OMB, WDI and GPO routes when reachable. Load Coin Metrics separately for a licensed historical crypto study. Turning off the scope clears the workspace datasets and supplied files from the session. Archived dates and the actual read clock appear separately.

## Founder-assisted downloads

Download only from authorized official links when the local direct route fails. Keep original content, use the filename shown and use **Import multiple official macro series** for up to 20 files totaling 16 MB, or choose the matching series and import it individually. A file you download today remains an attested import received today. For latest FRED data choose the single-series CSV and request the longest source history, preferably beginning January 2000 or earlier to cover prior regimes.

| Priority | Exact official download and filename |
| --- | --- |
| Initial policy bundle | [DFEDTARL.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARL), [DFEDTARU.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU), [EFFR.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=EFFR) |
| Wednesday liquidity | [WALCL.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=WALCL), [WDTGAL.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=WDTGAL), [RRPONTSYD.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=RRPONTSYD) |
| Inflation and jobs | [CPIAUCSL.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL), [CPILFESL.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPILFESL), [PCEPI.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=PCEPI), [PAYEMS.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=PAYEMS), [UNRATE.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=UNRATE) |
| Growth and yields | [GDPC1.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDPC1), [DGS3MO.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO), [DGS2.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2), [DGS10.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10), [DFII10.csv](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10) |
| ECB deposit facility | [ECB_DFR.csv](https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV?format=csvdata), intact dimensions and all source dates. The standard ECB download filename `data.csv` also works when its series key, dimensions and units match. |
| ALFRED original and revised CPI | [Official observations endpoint and parameter documentation](https://fred.stlouisfed.org/docs/api/fred/series_observations.html). Supply a free API key privately to the official request, with `series_id=CPIAUCSL&realtime_start=1776-07-04&realtime_end=9999-12-31&units=lin&output_type=1&file_type=json&limit=30000&sort_order=asc`. Save `CPIAUCSL-vintages.json` as a JSON object with `"series_id": "CPIAUCSL"` and `"response"` containing the untouched API response object. The official response can omit series identity, so this wrapper records the requested series under your attestation. Use one complete response with original levels and every row. A bare response cannot enter the vintage views. Optional other series follow the same convention. Keep the key out of files, issues and logs. |
| Next-source review | [BoJ time series portal](https://www.stat-search.boj.or.jp/index_en.html) and [RBI data portal](https://data.rbi.org.in/DBIE/#/dbie/home) are candidate policy sources, not admitted file contracts. Preserve the series identifiers, publisher methodology and release clocks with any provider exports for review. |

The app requires a matching filename and user attestation for imported data. File names are identity checks in addition to schema and registry validation. They do not establish authenticity alone. Check precise limits on the selected dataset before publication or storage beyond the local session.

## Deterministic verification

```sh
uv run --locked pytest
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file /tmp/cryptorisk-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r /tmp/cryptorisk-audit.txt
git diff --check
```

Opt-in provider and browser checks run separately from CI. Raw datasets stay outside Git.

The final founder bundle completed the CSV rows above for descriptive research. For the next vintage review, start with CPIAUCSL, CPILFESL, PCEPI, PAYEMS, UNRATE and GDPC1. Repeat the ALFRED request settings per series, replacing `series_id`, the wrapper identifier and the filename (for example `GDPC1-vintages.json`). If a series exceeds the bounded complete-response contract, preserve its raw pages and request a pagination contract review before import. [Final coverage](PHASE_07_GENUINE_VALIDATION.md)
