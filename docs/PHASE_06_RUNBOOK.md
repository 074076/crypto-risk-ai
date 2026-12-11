# Phase 06 local operations

Start the app in its normal loopback mode. Phase 01 CoinLore context is opt-in via the existing environment setting.

```sh
uv sync --locked
CRYPTORISK_COINLORE_LOCAL=1 uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Select **Blockchain Intelligence**, acknowledge attributed local noncommercial research, choose an asset and read the official archive. The session can hold multiple assets or eligible revisions. In **Network**, select the metric and chart history. In **Evidence**, select the UTC boundary and hypothesis to see support, contradictions and missing inputs. In **Historical research**, deliberately start a bounded path assessment. **Provenance** lists dataset URLs, coverage and fingerprints. Scope revocation clears the session. Shared pacing stores only reservation metadata. The provider cache retains normalized rows in bounded memory.

For an approved import, use the original filename and explicit attestation. The official CSV repository did not supply checksum companions for these files. If available, send a SHA-256 and basename companion. A supplied match confirms only the provided pair. [Exact source CSVs](PHASE_06_VALIDATION.md#direct-source-evidence)

## Remaining founder-assisted inputs

The following items would let a reviewer verify the missing schemas and permission scopes. They are distinct from the six already admitted Coin Metrics CSVs. Preserve the complete original response and retrieval date. Do not supply credentials, wallet material or private exports. The app intentionally admits only the verified Coin Metrics CSV scope at present.

| Candidate | Exact source, relevant period and filename |
| --- | --- |
| Solana historical counters | Request Coin Metrics' [SOL daily history candidate](https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=sol&metrics=TxCnt%2CAdrActCnt%2CFeeTotNtv&frequency=1d&start_time=2024-01-01&end_time=2026-05-24&page_size=10000). Save original response as `sol-daily-network-2024-2026.json`. If the provider returns pagination or a structured error, preserve it rather than treating absent rows as zero. Also provide the [Solana RPC official guide](https://solana.com/docs/rpc) if evaluating an alternative official source. |
| Ethereum and Solana DeFi aggregate | Save the official [Ethereum chain TVL](https://api.llama.fi/v2/historicalChainTvl/Ethereum) and [Solana chain TVL](https://api.llama.fi/v2/historicalChainTvl/Solana) as `defillama-ethereum-tvl.json` and `defillama-solana-tvl.json`. Preserve the full returned calendar and review terms separately. |
| Stablecoin bridge and issuer coverage | Save [DefiLlama global stablecoin history](https://stablecoins.llama.fi/stablecoincharts/all) as `defillama-stablecoins-all.json`. Include the relevant contemporaneous issuer reports from [Circle transparency](https://www.circle.com/transparency) and [Tether transparency](https://tether.to/en/transparency/). Aggregate dates and quantities do not supply bridge custody mappings by themselves. |
| Bitcoin block, work and fees | Save a read-only [Esplora historical block list for height 950000](https://blockstream.info/api/blocks/950000) as `bitcoin-blocks-950000.json`, plus its [official endpoint format](https://github.com/Blockstream/esplora/blob/master/API.md#get-blocksstart_height). It verifies a limited sample rather than full hash-rate or UTXO history. |
| Standalone realized cap and difficulty | Save the [BTC realized cap and difficulty history candidate](https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=CapRealUSD%2CDiffMean%2CDiffLast&frequency=1d&start_time=2024-01-01&end_time=2026-05-24&page_size=10000) as `coinmetrics-btc-realized-cap-difficulty.json`. Include applicable licensing and preserve any structured error. Official definitions have already been read. |

Cloud could not verify these candidate responses. No provider checksum schema was established. Subject each candidate to independent data-rights, schema, timing and coverage review before admission. The past availability of a newly acquired file remains unknown.

## Reproduce the local quality checks

```sh
uv run --locked pytest -q
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file /tmp/phase06-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r /tmp/phase06-audit.txt
git diff --check
```
