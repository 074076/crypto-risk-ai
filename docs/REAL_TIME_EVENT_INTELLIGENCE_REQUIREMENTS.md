# Real-time event intelligence extension

The founder approved this additive scope in Phase 09 remediation. The original product vision and requirement IDs remain the baseline. The following IDs are additive and scheduled for Phases 10–12. Phase 09 provides the design and review gates.

| ID | Phase | Requirement | Acceptance evidence |
| --- | --- | --- | --- |
| EVT-01 | 10–12 | Detect eligible original public economic, regulatory, geopolitical, environmental, exchange, network and market disclosures. | Publisher-identified release, first verified public time, receipt, revisions and explicit rights for each measure and usage surface. Simulated outages, delayed reports and retractions. |
| EVT-02 | 10–11 | Detect price, volume, execution-liquidity, order-book, stablecoin, funding, open-interest, eligible on-chain, withdrawal, network and cross-asset anomalies. | Reproducible historical baselines, fresh complete inputs, bounded alert rates, validation across different regimes and an explicit insufficient-evidence state. |
| EVT-03 | 10 | Learn from genuine incidents, ordinary announcements, non-events and false alarms. | Point-in-time, chronological event data with deduplicated event families, pre-event information, outcome horizons, conditions, labels and correction history. |
| EVT-04 | 10 | Evaluate event-conditioned returns, uncertainty, downside and spillovers. | Chronological train/validation/untouched test, purging and embargo where needed, independent calibration, economic evaluation with costs, benchmark attribution and per-asset abstention under the permanent BTC/ETH/SOL gate. |
| EVT-05 | 11 | Explain eligible breaking events in chat and reassess when evidence changes. | Deterministic first evidence packet, source reliability and uncertainty, asset and exposure mapping, supporting and contradictory signals, qualified forecasts only when independently validated. |
| EVT-06 | 12 | Support local continuous monitoring, optional sustainable free hosting, health and user-configured portfolio alerts. | Resumption after restart, backpressure, rate limits, deduplication, quiet hours, stale/outage disclosure, false-alarm controls and session isolation. |
| EVT-07 | 12 | Publish latency and resource results for each approved deployment. | Source-to-display and internal latency quantiles, receipt and clock evidence, coverage and data-quality metrics, load profiles and reconnect results. |

An anomaly is an observation of unusual activity. A reported explanation is a separate claim. Large transfers do not establish institutional buying, withdrawals do not establish insolvency, and a falling price does not establish an exploit. Track possible contagion versus supported financial linkage. Never present a rumor or tentative mechanism as a verified event.

## Historical incident design

Begin with the agreed case-study set spanning the global financial crisis, COVID-19, Mt. Gox, Chinese restrictions, Terra, Celsius, Three Arrows Capital, FTX, SVB, USDC depegging, Bitcoin spot ETF announcements, unexpected Federal Reserve decisions, verified exchange exploits, blockchain outages, geopolitical shocks and major regulatory announcements. Collect ordinary announcements, comparable quiet windows and market anomalies with no verified cause. Sample without selecting only large realized losses.

For each event retain original and revised claims, first public and actual acquisition timestamp, verification state, immutable publication evidence, market information available before the event, affected assets, pre-event regime, expected announcement context, initial market reaction, later returns, volume/liquidity/volatility, contagion and recovery. Record overlapping events, confounders, timing uncertainty, licensing and missing outcomes. Feature identities and outcome definitions remain separate. A later explanation cannot enter an earlier decision snapshot.

Evaluate event identity and anomaly precision, recall, false alarms, abstention coverage, probability calibration and Brier score, regime and asset breakdowns, net economic results with transaction costs, detection delay, and robustness on events unlike earlier training cases. Reserve the final chronological test for one preregistered evaluation. Historical returns are descriptive until the relevant Phase 10 gate is approved. [Permanent predictive gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md)
