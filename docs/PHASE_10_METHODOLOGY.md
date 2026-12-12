# Phase 10 scoped predictive research

The approved Phase 09 head `5852f9c4a63ade33706dbc5573c8d90a9d08bde0` is an ancestor of GitHub's actual PR #11 merge `4786738dbc93ba3b85b0f98273ffc19d367b600e`. Their Git trees are identical. This is the base for Phase 10. Its inherited suite passed 444 tests. The product vision, permanent predictive-validation gate, EVT contracts and Python lock are unchanged.

## Requirement traceability

| ID | Scope delivered | Implementation and verification |
| --- | --- | --- |
| MLR-01 | Retrospective price technical features, benchmarked logistic and ridge, historical calibration and selective abstention | `predictive/history.py`, `evaluate.py` and `dashboard.py`. Independent Brier, classification, abstention, cohort, leakage and source-rights fixtures in `tests/test_predictive.py`. |
| BKT-01 | Same-capital deployment studies and explicit hypothetical, cost-aware single-asset next-close strategies | `predictive/backtest.py`. Independent fee ledger, forced next-close execution, information boundaries, gaps and same-cash-flow comparisons. |
| EVT-01 | Historical source eligibility and reuse of admitted published events | `predictive/events.py` and provider records. Continuous ingestion remains later. |
| EVT-02 | Historical rolling robust price anomaly screening | `predictive/events.py`. Past-only baseline, noncausal event-family matching and unclassified alerts. |
| EVT-03 | Independent dated incidents with retained original publication and actual receipt | Reuses `crisis/catalogue.py` immutable milestones. Tests verify revision timing, separate families and thin comparison withholding. |
| EVT-04 | Descriptive event impacts with compatible control windows, and a documented event-model admission test | Historical BTC/ETH event exercise. Two admitted families are insufficient to fit and judge incremental event information. |
| EVT-05–07 | Preserve original future event explanation, alerts and deployment | Withheld typed packet and written handoff. No full assistant, live feeds or deployment. |

No model is eligible for predictive release. A signal must survive independent instrument, clocks, liquidity, venue rights, regime and cost evidence and review. The application renders past evaluation scores and never turns an index, anomaly or score into a forecast. [Approved permanent research gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md)
