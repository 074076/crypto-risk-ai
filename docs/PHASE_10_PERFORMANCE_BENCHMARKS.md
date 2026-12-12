# Local processing performance

The timed run used an AMD EPYC 9V74 Cloud instance with five available virtual CPUs, Python 3.12.14 and a single BLAS thread. Sampled with a high-resolution monotonic clock after loading the authenticated BTC reference path. Times are local processing milliseconds and the memory column is Python-traced peak KiB on a separate single call with source data already in memory. It excludes total process, native library, Streamlit, network and provider costs.

| Component | Trials | Median ms | p95 ms | p99 ms | Python peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single feature reconstruction | 160 | 0.1044 | 0.1423 | 0.2542 | 4.65 |
| Single eligible 90-day rolling anomaly tail | 120 | 2.1435 | 2.4250 | 2.6049 | 36.53 |
| Selected model on one price vector | 250 | 0.0046 | 0.0053 | 0.0192 | 1.88 |
| Complete 365-day reference trend ledger | 25 | 2.7043 | 2.9748 | 2.9863 | 110.97 |
| BTC fit and evaluation after feature prep | 5 | 735.0646 | 814.1025 | 828.3031 | 7,355.98 |

Observed combined preparation and seven-day experiment wall time in the later validation run was 3.223 seconds BTC, 3.201 seconds ETH and 0.957 seconds SOL. These are single-run observations under Cloud load. Event acquisition, confirmation, news extraction, live market anomaly streaming, AI explanation and end-to-end response budgets remain engineering targets for later phases.
