# Phase 09 validation

GitHub confirms Phase 08 PR #10 merged at `85f6cac9cf07b533b830d492381b38a4aef77162`. The merge has the same tree as the independently approved revision `4e734b9ae575a6c1186bced0a78963b0cd8647a5`. The inherited locked suite passed 404 tests. The Phase 09 suite covers 21 additional regressions.

## Genuine coverage and independent calculations

Six admitted Coin Metrics archives were read directly on December 12, 2026 UTC. These are the same approved datasets and fingerprints as the preceding source records. The Alternative.me route used the founder's Phase 04 Safari-derived file with 3,232 readings and four missing days. Its SHA-256 was `284355b7ee98db510930e6e73a9f1a64347c780b021a005b4b687cfbc09d4e2c`. It was re-admitted at 11:18:09 UTC. Source permissions and the actual acquisition remain separate from data dates. [Earlier Coin Metrics evidence](PHASE_08_REMEDIATION.md#genuine-outcomes) · [Earlier stablecoin archive receipts](PHASE_06_VALIDATION.md)

| Scope at 2026-05-24 00:00 UTC | Actual result |
| --- | --- |
| BTC, ETH, SOL, DAI, Ethereum USDC and Ethereum USDT | 5/6 cap pairs. SOL lacked eligible same-period supply. |
| Covered market capitalization proxy | USD 1,946,537,820,749.77. BTC 78.8557% and ETH 13.2329% of that denominator. |
| Concentration and breadth | HHI 0.642551, effective asset count 1.5563. 4 advancing, 2 declining, 0 unchanged. Net breadth +33.3333 percentage points. |
| BTC/ETH 7-day reference returns | BTC −1.9761%, ETH about −2.95%. |
| BTC and ETH regimes | Low-volatility compression supported for both. BTC bearish/consolidation predicates were mixed. ETH bearish contraction supported. Seven SOL closes did not support a regime. |

The 90-day asset-risk score uses directed recorded price components with 80% original weight. BTC percentile components were 3.333333 for volatility, 39.444444 for drawdown, and 18.888889 for downside. Independent tie-aware rank counts and rational weighted arithmetic yielded **20.763889/100**. The ±20% single-weight perturbations spanned **19.249249–22.177177**. ETH components were 3.333333, 61.111111 and 3.333333, giving **25.000000/100**, with sensitivity **22.072072–27.519380**.

For BTC sentiment divergence, the seven-day return of −1.976125678% ranked 28.888889 against 90 past returns. The admitted published-scale sentiment reading was 28. The signed gap and magnitude were **+0.888889** and **0.888889/100**, respectively. ETH and SOL cannot substitute this Bitcoin-oriented evidence. Other index availability is listed per requirement. [Coverage matrix](PHASE_09_DATA_COVERAGE.md)

The BTC 14-day analogue run evaluated 351 eligible dates. Five selected nonoverlapping forward returns were +11.50%, +2.70%, −0.66%, +7.11%, and −22.45%. The chronological unconditional baseline contained 26 episodes and averaged −1.0394%. The momentum-sign matched sample contained 21 and averaged −0.7089%. The selected historical returns vary widely. Comparison to simple baselines remains descriptive. Genuine vintage, broad universe, executable cost and independently held-out coverage are insufficient for an incremental predictive claim.

## Assistant exercise

| Question topic | Observed response |
| --- | --- |
| Bullish or bearish | BTC low-volatility compression, with mixed bearish and consolidation predicates at the reference date. |
| Market Risk Index | Component weights and 80% original coverage. Uses the chat's stated default 180-day calibration, yielding 16.42 points for BTC. |
| Market capitalization | The covered USD 1.9465 trillion mark and its 5/6 denominator. |
| ETH versus BTC | The exact same-window seven-day USD returns. |
| Terra | BTC −17.11% and 21.18% within-window drawdown from the approved Phase 08 series. |
| 2008 comparison | BTC is ineligible at the crisis-window start. |
| BTC falls 30% | Hypothetical USD 88,000 stressed NAV and USD 12,000 loss for a separate USD 100,000 fixture with USD 40,000 BTC exposure. |
| SOL outlook | Validated return and event forecasts are unavailable. |
| Invest now or wait | Asks for horizon, risk capacity and exposure and explains remaining alternatives. |
| Institutional accumulation | Insufficient eligible direct evidence of ownership or intent. |
| Market Sentiment Divergence | With the admitted sentiment file, the default 180-day window yielded 6.44 points for BTC. |

## Traceability and preservation review

- MKT-02/MKT-03/DATA-03 use `universe.py` and the Phase 06 research adapter. Independent fixtures cover prior-weight averaging, $1 trillion reconciliation, stablecoin shares, breadth, HHI, wrapped/currency rules, revision reversal, receipt time, delisting and absent cap.
- IDX-01–10 use `indices.py` and `research.py`. Independent component direction fixtures exercise each formula and missing core inputs. Additional tests cover exact midrank ties, coverage, configuration and witnesses, source revocation and forged snapshots.
- REG-01 uses `regimes.py`. Tests cover simultaneous states, missing evidence, nonoverlap and complete return paths.
- AIM foundation uses `assistant.py` and `dashboard.py`. Tests cover deterministic routing, unavailable models, quantitative hypothetical reconciliation, prompt-injection strings, local session isolation and reset.
- Phase 00 architecture and original vision, Phase 01 provider scope, Phase 02 frozen accounting, Phase 03 deterministic indicators, Phase 04 dated source semantics, Phase 05 contract conventions, Phase 06 archive revisions, Phase 07 vintages and Phase 08 stress/crisis behavior remain independent of the new engine. The current upstream constraints on historical institution and liquidation evidence, representative markets, SOL and vintage data remain unresolved.
- Phase 10 projected data eligibility is explicitly disabled. No predictions, training, automated trading, API-key requirement, raw provider files, lock change or product-vision edit are part of this phase.

Local quality commands are in the [runbook](PHASE_09_RUNBOOK.md). The same pushed revision is checked on Windows Python 3.11 and Ubuntu Python 3.11/3.12 in the draft PR checks. CI runs offline with synthetic fixtures for coverage gates and approved source shapes. Genuine receipts and UI smoke tests run separately.

This validation record retains the original `indices-v1` and `regimes-v1` outputs. The corrected methodology, archived replication, expanded dialogues and hosted checks are in the [remediation report](PHASE_09_REMEDIATION.md).
