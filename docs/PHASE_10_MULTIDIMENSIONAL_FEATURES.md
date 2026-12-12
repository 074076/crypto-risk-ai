# Multidimensional predictive features

`predictive.panels.build_panel` reconstructs the admitted price path and outcomes before joining any additional features. Each defined feature retains its family, versioned panel identity, value, unit and all contributing source witnesses. Joins require exact observation dates and a frozen receipt boundary. Any duplicate feature for the same family, name and decision is rejected. Forward paths begin one daily close after the decision. Latest-revised values can arrive well after their measurement dates. They are eligible for this retrospective experiment only.

| Family | Construction | Limits |
| --- | --- | --- |
| Price | Existing five features and unchanged outcome conventions | Original reviewed results remain separate |
| Technical | Bounded 31-close Wilder RSI (14), EMA difference (12/26) scaled by close, 20-close Bollinger width, 14-day return and difference between sequential seven-day returns | Window reset is part of the method. No invented OHLCV |
| SOL venue OHLCV | Phase 03 normalized ATR, ADX and relative base volume, all with complete 31-bar SOL/USDT paths | Assigned to the same venue close and full response fingerprint |
| Sentiment | Bitcoin-oriented Alternative.me level and exact seven-day change in index points | Missing dates excluded, conservative date-only UTC availability, no ETH or SOL attribution |
| Blockchain | Coin Metrics transaction and active-address seven-day changes, same asset, no denominator substitutions | Native network activity conveys no ownership or intent. Eligible metrics are absent in admitted SOL archive |
| Macro | DFII10 inflation-indexed real yield, exact dated observation in percent | Latest-revised only, no weekend or holiday filling, no daily repetition of monthly vintages |
| Derivatives | Phase 05 settled daily funding inputs, exact day, retained instrument, settlement and receipt evidence | Existing BTC and ETH archives fall after the admitted USD reference history. SOL remains separately gated |
| Indices and regimes | Historical Phase 09 snapshots at user-chosen ordered dates, up to 24 at a time, with the full calibration window and witness revisions | The model panel does not yet fit these features. Index composition and coverage rules remain unchanged |
| Events | Stable client publication metadata and existing crisis records for matched descriptive daily outcomes | Independent event-family coverage and intraday timing are inadequate for learning |

The source consent in the laboratory stays local. Coin Metrics and Binance attribution and noncommercial use restrictions carry through. Reconstructed public and recorded-acquisition views do not run this latest-revised multi-family protocol. Technical and network features share price or market-state influences with other evidence. Their agreement supplies no independent confirmation by itself.

Independent genuine historical BTC snapshots on 2026-04-23 and 2026-05-24 used 212 source revisions at each boundary. IDX-01 changed from 21.4931 to 16.4236 with 80% component coverage. IDX-10 changed from 53.5556 to 6.4444 with full component coverage. The same methodology and a 180-day window were used at each boundary. SOL's 2,314 genuine daily OHLCV bars cover 2020-08-12 to 2026-12-12 UTC with three response fingerprints retained in the existing genuine validation report.
