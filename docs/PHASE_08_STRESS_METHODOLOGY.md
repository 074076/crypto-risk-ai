# Phase 08 portfolio stress methodology

The existing Phase 02 ledger resolves holdings, account, quantity, cash, mark availability, price basis and timestamped FX before Phase 08 runs. The user freezes that valuation in the current browser session. Synthetic demonstration uses its own isolated valuation. Missing prices or FX remain visible; mapped partial exposure cannot become a total ending NAV or full portfolio loss. The starting valuation and reconciliations use exact Decimal arithmetic.

1. Apply user-specified asset changes sequentially to the mark. Two consecutive 20% losses produce a 36% loss. An absolute stressed mark in the base currency is an alternative to sequential changes and requires a supplied quantity and eligible initial mark.
2. Apply custodian impairment to the named affected share of the post-price exposure. The unaffected share retains its market-shocked value. Where an accessible recovery is delayed, the recoverable claim remains an economic value but is excluded from immediately executable value. Recovery delay is disclosed and no present-value discount or guaranteed eventual receipt is assumed.
3. Apply explicit spread, slippage and market impact assumptions as an execution cost on accessible remaining exposure. The reference calculator does not assert executable historical prices or market depth.
4. Reconcile market, custody and execution loss to the ending portfolio mark. Cash stays fixed against asset price shocks. Cash specifically assigned to an affected custody account can take custody impairment.

Named stress scenarios include BTC −10/20/30/50, altcoin crash, depeg, exchange failure, rates, liquidity contraction, inflation surprise, recession, global risk-off and combined stress. The macro labels require explicit changes per asset. No beta is silently applied to crypto. Historical replay has an exact asset and USD match and does not impute an unmapped shock. Correlation stress measures volatility separately from portfolio loss.

## Separate reference calculators

Fixed-income loss is starting value × modified duration × yield change in basis points / 10,000. It excludes convexity, spread and default effects. Linear signed exposure uses quantity × quote price × contract multiplier. Equity changes by the linear mark move minus explicitly supplied funding cost and collateral impairment. No liquidation estimate, unverified inverse instrument or venue-specific margin simulation is implied. User input can model assumed execution costs, but no actual transaction is submitted.

The correlation calculator requires a bounded square symmetric matrix, exact unit diagonal, valid coefficients and positive semidefiniteness. It uses a numerical tolerance of 1e-10 at the eigenvalue and scalar variance boundaries, with no matrix repair. With weights \(w\), volatilities \(v\), and correlation \(C\), the variance is \((w\odot v)^T C (w\odot v)\). The UI includes a two-position reference and the engine supports up to 50 assets.

The graph propagator accepts explicit net unsecured exposures and recoveries. Each debtor prices each outgoing edge once when it defaults, and a recipient under stress defaults when impairment meets its capital. Cyclic relationships terminate because an entity can default only once. Node impairments are gross credit impacts within the stated model, not net economic losses across the entire network.

An absolute target price requires an explicit fiat denomination. Stress converts it into the frozen portfolio currency using eligible frozen Phase 02 FX and reconciles the starting amounts against their quantities and marks. Economic value includes assumed recoveries. Accessible value excludes delayed or restricted recovery claims. [Validation](PHASE_08_REMEDIATION.md)
