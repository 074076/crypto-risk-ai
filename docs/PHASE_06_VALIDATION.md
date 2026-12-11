# Phase 06 validation

## Prerequisite and scope

GitHub reported founder-merged PR #6 at `2075dfcb2bed7512fd7650e548d3331d7a4f1127`. Its tree is identical to independently approved `4500f127eb9861c0f6b930c95745b7a757860141`. The untouched Phase 05 base passed 302 tests. This review branch preserves PRODUCT_VISION.md, dependencies and earlier financial and provider gates. [Phase 05 merge](https://github.com/074076/crypto-risk-ai/pull/6)

## Direct source evidence

All six source files returned HTTP 200 via the production fixed-route client. Direct reads were validated against independent CSV reads. The SHA-256 values also matched the official pinned GitHub revision `f1a36afb962731c387bb03982758ab0103063da5`. These are historical archives, retrieved on December 11, 2026. Some later dates have market fields without network fields. Actual release and per-block finality remain unverified. [Pinned official archive](https://github.com/coinmetrics/data/tree/f1a36afb962731c387bb03982758ab0103063da5/csv) · [Licence](https://github.com/coinmetrics/data/blob/master/LICENSE)

| Exact production route | Receipt UTC | CSV rows / calendar grid | SHA-256 |
| --- | --- | ---: | --- |
| [BTC](https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv) | 16:59:57.397894 | 6,351 / 6,351 | `06495ff8e643432e6948b7b4686ce44fc106217287dabdc1b38351d9ddec46c3` |
| [ETH](https://raw.githubusercontent.com/coinmetrics/data/master/csv/eth.csv) | 16:59:59.291387 | 3,952 / 3,952 | `46b18f3df967405374b1f6ee8a3d11ee1b7a5b176ac9fb4342caf6bf8648f2cc` |
| [SOL](https://raw.githubusercontent.com/coinmetrics/data/master/csv/sol.csv) | 17:00:01.278485 | 2,235 / 2,235 | `dd07271f4be3451b1b4ab7b8eb7f78e244cc40e4c45508051901cf34ee6c5948` |
| [Ethereum USDT](https://raw.githubusercontent.com/coinmetrics/data/master/csv/usdt_eth.csv) | 17:00:03.309404 | 3,099 / 3,099 | `700d5db4d59aec51a421a1f5dab47da61b38799e5ea6dff55ee1e9a17117e058` |
| [Ethereum USDC](https://raw.githubusercontent.com/coinmetrics/data/master/csv/usdc_eth.csv) | 17:00:05.511810 | 2,851 / 2,851 | `e08a8607cd78e4b5fbf17c0ee2f3cd4be2f55f3722da092d54fb1647508a34ce` |
| [Ethereum DAI](https://raw.githubusercontent.com/coinmetrics/data/master/csv/dai.csv) | 17:00:07.552631 | 2,713 / 2,713 | `9c2620fdeb8be72768b519ba338b3d1506aadcd6eaf605204f34e8fc41ae2444` |

The file grids have zero absent dates and duplicates. Metric nonavailability within the surrounding file is left blank. ETH has 3,951 operational days and BTC 6,350. SOL has seven usable USD marks and zero network observations. DAI excludes dates before its supported contract-era scope. [Per-field coverage](PHASE_06_DATA_COVERAGE.md)

## Independent observed results

| Measurement on 2026-05-23 UTC | Independent CSV or arithmetic result | Engine result |
| --- | --- | --- |
| BTC transactions / active addresses / fees | 729,353 / 573,855 / 2.37316732 BTC | Equal |
| ETH transactions / active addresses / fees | 2,673,568 / 820,999 / 117.445207477211485901 ETH | Equal |
| BTC reported issuance and potential revenue | 164 × 3.125 = 512.5 BTC. Add 2.37316732 BTC fees for 514.87316732 BTC. Fee share 0.4609227%. | Equal |
| Ethereum contract USDT supply / peg deviation | 97,071,875,962.55352 USDT / −0.1269940% | Equal |
| Ethereum contract USDC supply / peg deviation | 52,719,221,091.408107 USDC / −0.0332588% | Equal |
| Ethereum contract DAI supply / peg deviation | 4,350,726,339.278257591465594038 DAI / −0.0283936% | Equal |

The BTC evidence window ending 2026-05-11 00:00 UTC supported activity expansion. Independently recomputed seven-day-to-seven-day changes were +18.9587465% transactions and +9.1768303% active addresses. ETH at the 2026-05-02 00:00 UTC boundary supported expansion at +52.0124316% and +8.1723853%. Each input side carried 14 distinct daily revisions. The latest BTC and ETH windows contradicted the stated thresholds. Freezing the decision cutoff at the actual May observation boundaries withheld December-acquired rows.

The desktop BTC seven-day study, anchored May 11, found 80 complete outcomes, 21 chronological nonoverlap windows, and zero exclusions in that selected cohort. The matching Phase 01 CoinLore context contained 30 aligned daily transaction changes and USD returns and displayed correlation −0.111 and Phase 03 RSI 68.72 points. Correlation is descriptive. No observed historical Phase 05 or portfolio context was available for that May window.

## Independent reference and safety tests

The offline fixture suite reproduces atomic conversion, exact parent lineage and replacement, union of duplicate sender/receiver addresses, delayed account-chain finality, BTC change exclusion, Solana vote and success scope, 0.00063 ETH execution expense, 75% block-weight utilization, and inclusive large transfers totaling 350,000 quote units. It independently checks +40 BTC covered exchange net flows with 500 BTC internal, supply 115 million, 100 million deduplicated bridge outstanding, −3% peg deviation, 20,000 USD pure TVL appreciation, 3.375 BTC block revenue and about 7,158,279 hashes/s at difficulty one. It verifies realized cap 40,000 USD, realized price 26,666.67 USD/BTC, MVRV 1.875, SOPR 1.125, the 155-day holder split and 60 BTC-days. None of the UTXO reference results is a market-wide estimate.

Adversarial cases cover foreign chain and source, synthetic mixing, malformed or oversized rows, identity and checksum mismatch, cooldown, missing periods, later receipts, same-time conflicts, incomplete paths, scope revocation, unknown bridge inventory, unsupported account-based UTXOs and an obsolete branch's transactions disappearing from rebuilt metrics.

## Engineering and browser

The complete local suite passed 338 tests, including the 302 inherited tests. Ruff linting, formatting, Git diff checks and the hash-locked vulnerability audit passed. The audit reported no known vulnerabilities. Observed-source checks run separately from deterministic CI. The Chrome desktop check used the actual local Streamlit app, direct BTC, ETH, SOL and USDC archives, BTC network and fee charts, mining and evidence, the cohort calculation, and CoinLore context. At 390 CSS pixels the BTC chart measured 358 CSS pixels. The mobile run exercised the evidence panel and user-attested DAI CSV import through the same parser. Scope revocation cleared the loaded datasets and a second session opened empty. The educational MVRV fixture is visibly separate. Latest CI and browser verification are linked from the draft PR.
