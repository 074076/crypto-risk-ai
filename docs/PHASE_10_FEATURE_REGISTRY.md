# Historical feature registry

Each calculation references one instrument, USD reference or USDT venue, a decision UTC close, frozen acquisition bound, information mode, previous 31 complete daily closes, actual source receipt, immutable page or archive fingerprint, revisions and release evidence where documented. Series identity is checked before joining. Absence of any required close suppresses the row. Price outcomes remain in separate `Label` objects and enter fits only after model target selection and chronological splitting.

| Feature | Computation |
| --- | --- |
| return_1 | Last close / immediately previous close minus one |
| return_7 | Last close / close seven daily intervals earlier minus one |
| trend_20 | Last close / arithmetic mean of its trailing 20 closes minus one |
| volatility_30 | Sample SD of trailing 30 simple returns × square root of 365 |
| drawdown_30 | Largest Phase 02 peak-to-trough loss within the same path |

The fitted experiment currently uses this price-only family. Authenticated Phase 09 feature snapshots can enter a separate research store through full reconstruction, with methodology hash, universe, exact coverage, missingness, normalized components and source witnesses. Existing asset, derivatives, sentiment, behavioral, on-chain, macro and regime contexts cannot be joined to the full retrospective cohorts as verified point-in-time evidence. No full-model lift is claimed. Alternate families require common timestamps, documented rights, fiscal-release vintages and separately preregistered ablation.

A later observation cannot alter an unchanged fixed prior prefix. Later revisions can legitimately change a latest-revised descriptive snapshot. Recorded and public views conservatively recut source admission for each decision. The current exports do not establish that the archive was possessed or documented as public at each historical close. Frozen snapshots remain subject to permission checks at use.
