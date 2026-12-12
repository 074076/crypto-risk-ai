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

## Remediation measurements

Local CPU, single-threaded numerical libraries, 1,000 successive complete SOL venue windows. Existing Phase 10 latency observations above are retained.

| In-memory feature reconstruction | Median ms | p95 ms | p99 ms |
| --- | ---: | ---: | ---: |
| Five close-only technical features | 0.0583 | 0.1018 | 0.2110 |
| Phase 03 venue OHLCV features | 0.7066 | 1.0116 | 1.2962 |

A genuine complete seven-day packet, including all implemented paired fits, took approximately 4.51 s for BTC, 4.07 s for ETH and 3.53 s for SOL after acquisition. These measurements exclude provider receipt and external event acquisition. Ensemble inference and end-to-end breaking-event performance remain unmeasured.
