# Data source evaluation

Phase 00 screening, 2026-12-10. A public endpoint or free plan is a candidate for review. Record dataset terms and intended use before storing, displaying or exporting real data. Plan limits and coverage below are screening estimates unless the evidence log confirms them. Refresh provider terms and rates at integration time.

## Candidate coverage and constraints

| Source and planned use | Access, cadence and coverage | Terms, operational risks and integration gate |
| --- | --- | --- |
| Coinbase Exchange spot candles (Phase 01 first candidate) | Public BTC/USD candle endpoint. Documented 300 candles per request and explicit granularity. Historical intervals can be absent where no ticks occur. Poll closed UTC daily candles and test pagination and coverage. | Confirm current public quota, storage, screenshots, app display and export terms. Verify time bounds, response ordering, missing buckets and date-range behavior. [Candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles) · [Rate limits](https://docs.cdp.coinbase.com/exchange/rest-api/rate-limits) |
| Kraken public spot (Phase 01 alternate candidate) | Public OHLC route, up to 720 recent entries per interval per documented endpoint behavior. Last entry is the current interval. Review official downloadable history separately if longer history is needed. | Check instrument mapping, rate limits, licensing, regional access, timestamp/volume semantics and incomplete-bar removal. Use separate venue provenance. [OHLC documentation](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/) |
| Binance spot, futures and archives (Phases 01/03/05) | Public spot REST and daily/monthly market files. REST klines have weighted limits and up to 1,000 rows per request. Archives document next-day daily publication, checksum files, corrections and spot timestamps in microseconds from 2025-01-01. Futures coverage is endpoint-specific. | Determine lawful regional/API access, derivatives history retention, archive terms and redistribution rights. Validate the ZIP checksum, preserve archive revisions and test timestamp units. Keep USDT quotes separate from USD. [REST docs](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md) · [Archive docs](https://github.com/binance/binance-public-data) |
| CoinGecko Demo (Phases 01/09) | Free key-based tier for market cap, rankings, supply and aggregate series. Quota, history depth and requested/returned granularity vary by plan and endpoint. Circulating-supply revisions and changing universe affect breadth studies. | Verify current quota, historical depth, geographic availability, attribution and redistribution. Prefer optional activation if terms allow. An aggregate price is a separate dataset from exchange OHLCV. [Plans](https://www.coingecko.com/en/api/pricing) · [Historical chart API](https://docs.coingecko.com/reference/coins-id-market-chart) |
| Alternative.me Fear and Greed (Phase 04) | Public keyless daily index with date, value and classification. Historical depth and actual release time require a sample check. Bitcoin-oriented sentiment. | Review attribution adjacent to display, derivative use, exports and publication timing. Validate duplicate dates and boundaries. [Index and API terms](https://alternative.me/crypto/fear-and-greed-index/#api) |
| CFTC COT, SEC EDGAR and ETF issuer disclosures (Phase 05) | Public weekly COT releases with report-date lag. EDGAR submissions and XBRL filings supply accepted timestamps and amendments. Issuers publish fund-specific holdings/AUM on different schedules. | Honor agency fair-access guidance and issuer terms. COT categories are report-specific. Filings are lagged and may omit exposures. AUM changes include price changes and are insufficient to identify flows. Validate official share creation/redemption methodology, coverage, issuer permissions and CME data rights before including any inferred flows. [COT](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) · [EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) · [Example issuer](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf) |
| Retail attention and derivatives extras (Phase 05) | Public exchange funding, OI and taker endpoints vary by venue, window and contract. Search trends, social data and trade sizes are optional proxies. Historical leverage distributions, beneficial owners, and comprehensive liquidations may be unavailable. | Verify lawful access, API windows, free quotas and permitted use per endpoint. Avoid scraping restricted platforms. Preserve denominator, exchange, contract units and timestamp. Treat activity as a proxy with uncertainty. [Binance derivatives docs](https://developers.binance.com/docs/derivatives/Introduction) |
| Coin Metrics Community (Phase 06) | Community API and daily per-asset archives. The BTC archive sample had address activity and transaction count headers. Realized cap coverage and metric continuity require a dataset check. | The archive README specifies CC BY-NC 4.0 for data. Keep data out of the default public bundle and treat use as optional pending noncommercial-use, retention and redistribution review. Check API terms and cadence separately. [Archive and licence](https://github.com/coinmetrics/data) · [API docs](https://docs.coinmetrics.io/api) |
| DefiLlama and public chain data (Phase 06) | Candidate free endpoints for TVL, chains and stablecoins; other datasets may require a plan. Public chain nodes/explorers can supply selected network metrics. Chain reorganizations, bridging and methodology changes affect interpretation. | Confirm terms per endpoint and metric. Validate chain coverage, update frequency, unit and reorganization handling. Use legally sourced wallet labels only and disclose uncertainty. [DefiLlama docs](https://api-docs.defillama.com/) |
| FRED / ALFRED and Federal Reserve (Phase 07) | Free FRED account key for the API, with series-specific frequencies and licences. ALFRED offers historical vintages for eligible series. Fed releases provide publication evidence. | Check series-specific reuse, vintage coverage, release times and request limits. Licensed market-price series require separate reuse review. [FRED API](https://fred.stlouisfed.org/docs/api/fred/) · [ALFRED](https://alfred.stlouisfed.org/) · [Fed feeds](https://www.federalreserve.gov/feeds/feeds.htm) |
| ECB, BoJ, RBI, IMF and World Bank (Phase 07) | Official statistics, release calendars and publications. ECB has an SDMX data service. Some RBI and BoJ series may need structured file imports. IMF and World Bank have dataset-specific histories and revisions; many series are monthly, quarterly or annual. | Check machine-readable access, attribution, series-specific third-party rights, update schedules, and last-known vintage before research use. Confirm a separate source and terms for tradable cross-asset prices including Nifty 50. [ECB](https://data.ecb.europa.eu/help/api/overview) · [BoJ](https://www.boj.or.jp/en/statistics/) · [RBI data](https://data.rbi.org.in/) · [IMF](https://data.imf.org/) · [World Bank](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) |
| Government/regulator feeds and GDELT (Phase 07) | Official releases or feeds are the evidence for confirmed events. GDELT can help discover candidates and duplicates, with coverage and lag dependent on language and source. | Verify primary documents and timestamps before inclusion. Track corrections and separate proposals from effective policy. Open event metadata does not grant rights to republish linked articles. Recheck query and feed limits. [GDELT data](https://www.gdeltproject.org/data.html) |
| Historical crises and cross-asset archives (Phase 08) | Prefer primary regulatory records, court filings, official rescue/receivership publications, and licensed index sources. Coverage varies by asset and crisis. | Record source dates, access rights and unavailable assets. Keep historical evidence separate from proxy-based or hypothetical shocks. [Federal Reserve History](https://www.federalreservehistory.org/) · [FDIC failed banks](https://www.fdic.gov/bank-failures/failed-bank-list) |

## Evidence log and reproducible checks

- **Reached.** GitHub returned HTTP 200 for the Binance and Coin Metrics repositories. The official Binance REST documentation and archive README were fetched via GitHub raw content. The Coin Metrics BTC CSV was retrieved from its public repository and parsed locally. It had 6,351 rows spanning 2009-01-03 to 2026-05-24, with `AdrActCnt` and `TxCnt` columns. This sample establishes file access and structural coverage only. It does not meet a current-date freshness claim or establish access to the Community API. [Binance REST](https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/rest-api.md) · [Coin Metrics CSV](https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv)
- **Blocked by this cloud proxy.** The observed response was CONNECT 403, before a response from Coinbase Exchange candles, Kraken OHLC, Binance market-data time and archive checksum hosts, CoinGecko ping, Alternative.me index, DefiLlama chains, Coin Metrics Community catalogue, FRED docs, CFTC public reporting, SEC data, Federal Reserve feed, ECB data, BoJ statistics, RBI, IMF, World Bank indicators, the example iShares issuer, or GDELT. Availability, rate headers, quotas, response schemas, update frequency, geographic availability and rights for unverified datasets are open. A cloud policy denial supplies no evidence of a provider's own geographic policy or service health.

From an authorized environment, recheck the first candidate with a capped read-only request and validate the returned schema and timestamps. Keep TLS checks enabled. A successful HTTP status is only the first check.

```sh
curl --fail --show-error --silent --max-time 15 \
  'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400'
curl --fail --show-error --silent --max-time 15 \
  'https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440'
```

Phase 01 needs approved outbound HTTPS for the chosen host, initially `api.exchange.coinbase.com` or `api.kraken.com`. Test one approved feed first. If alternate sources also fail access or usage review, keep live data unavailable and record the exact blocker. Later phases should request only the hosts necessary for their active datasets.

## Provider sign-off

For each chosen dataset, document the exact endpoints and allowed jurisdictions; access tier, key and cost; market/asset/field coverage, history and timestamp units; rate-limit budgets, retries and outages; release cadence and freshness tolerance; storage, attribution, display, derivation and export rights; and owner, review date and reproducible smoke result. Match fallbacks on dataset semantics and record provenance. Keep uncertain rights and unsupported outputs disabled. No acquired market data is committed in Phase 00.

### Approval record specification

Maintain one structured record per provider, exact route, market/geographic scope and product use. Each lifecycle field below is independent and uses `yes`, `no`, `pending`, or `blocked`. Store dated evidence and a reviewer for every nonpending status. Store `blocked` for a known verification constraint, with its layer, retry prerequisite and attempt date. Unknown rights default to denied in the product. A terms review can approve some uses while prohibiting others.

| Field | Required record |
| --- | --- |
| Identity and request | Provider and dataset IDs, schema version, HTTPS method and host/path, query names and approved sample, auth mode/tier (names only), response media type and safe redirects. |
| Coverage and limits | Assets, venues, units, listing windows, intervals, measured start/end and gaps, API history caps, freshness SLO, publication cadence, request quota/weights and throttling, known geographic restrictions and tested region. Record unknowns explicitly. |
| Terms | Exact dated terms URL or document version, permitted jurisdictions, attribution text and placement, retention, product scope, derived-output conditions and export restrictions. Store proofs or citations subject to applicable terms. |
| Lifecycle | `publicly_documented`, `reachable`, `schema_verified`, `terms_reviewed`, `storage_permitted`, `display_permitted`, `derived_analytics_permitted`, `redistribution_permitted`, `production_approved`. Record scope, evidence, reviewer, date, expiry/recheck and revocation reason. |
| Release decision | Required rights for the use case, schema and coverage evidence, approval owner, date, explicit excluded uses, and fallback policy. Display approval does not grant redistribution. Disable each capability whose required right is unapproved. |

### Initial endpoint inventory

Rows map to the candidate, quota/history, and applicable terms references above. Exact production routes, any geographic restrictions, attribution, freshness and quota remain pending if undocumented or not independently verified. URLs marked *candidate* require confirmation against the current provider documentation before a live test. The inventory is an onboarding queue, not an approval list.

| Dataset or candidate | Exact route or endpoint discovery evidence | Phase 00 result |
| --- | --- | --- |
| Coinbase Exchange candles | GET `https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400` | Direct CONNECT 403. |
| Kraken candles | GET `https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440` | Direct CONNECT 403. |
| Binance spot and archives | GET `https://data-api.binance.vision/api/v3/time`; production candle candidate GET `https://data-api.binance.vision/api/v3/klines`; archive checksum sample GET `https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2024-01-01.zip.CHECKSUM` | Documentation reached via GitHub; time and checksum probes blocked. |
| Binance derivatives | Candidate GET `https://fapi.binance.com/fapi/v1/fundingRate`; approve OI, basis and ratios separately | Endpoint not probed. |
| CoinGecko | GET `https://api.coingecko.com/api/v3/ping`; candidate GET `https://api.coingecko.com/api/v3/coins/bitcoin/market_chart` | Ping blocked; key-based endpoint not probed. |
| Alternative.me | GET `https://api.alternative.me/fng/?limit=2` | CONNECT 403. |
| CFTC COT | GET `https://publicreporting.cftc.gov/resource/6dca-aqww.json?%24limit=1`; confirm report variant before use | CONNECT 403. |
| SEC/issuer | GET `https://data.sec.gov/submissions/CIK0000002488.json`; example issuer landing page `https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf` | Both blocked. Fund-specific download routes pending. |
| Coin Metrics archive and API | GET `https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv`; GET `https://community-api.coinmetrics.io/v4/catalog/assets` | Archive reached and sample structure inspected; API blocked. |
| DefiLlama | GET `https://api.llama.fi/chains`; candidate GET `https://stablecoins.llama.fi/stablecoins` | Chains blocked; stablecoin route not probed. |
| FRED/ALFRED, Fed | Candidate GET `https://api.stlouisfed.org/fred/series/observations` with `series_id` and vintage parameters; GET `https://www.federalreserve.gov/feeds/press_all.xml` | FRED docs and feed blocked; authenticated series route not probed. |
| ECB / BoJ / RBI | GET `https://data-api.ecb.europa.eu/service/`; GET `https://www.boj.or.jp/en/statistics/`; GET `https://www.rbi.org.in/` | Discovery blocked. Decide series, keys and release metadata before approval. |
| IMF / World Bank | GET `https://data.imf.org/`; GET `https://api.worldbank.org/v2/indicator/FP.CPI.TOTL.ZG?format=json&per_page=1` | Portal and indicator blocked. IMF series route pending. |
| GDELT / official events | GET `https://api.gdeltproject.org/`; candidate GET `https://api.gdeltproject.org/api/v2/doc/doc`; exact official routes per jurisdiction | Discovery blocked; search route not probed. |
| Public chains, cross-asset prices, retail attention, crisis records | Assign exact routes with the provider review for each selected dataset. Discovery links are in the coverage table above. | Selection pending. |

For example, the Coin Metrics BTC CSV record has `publicly_documented: yes`, `reachable: yes`, and `schema_verified: pending` (structural inspection only). A preliminary licence reading identified the stated noncommercial restriction. `terms_reviewed` and individual product rights remain pending formal sign-off, and `production_approved: no`. The direct Coinbase and Kraken probes are `reachable: blocked` in this cloud context. No production use was approved during Phase 00.

### Authorized verification workflow

1. Select the exact dataset, region, query, and intended use. Obtain applicable terms, permission and credential bindings. Authorize the narrowly scoped hosts through environment settings or use an authorized local network. Preserve TLS validation and the provider's regional restrictions and rate limits.
2. Run the documented bounded request with the supported client and record timestamp, region, status, payload shape, eligibility, limits and latency. Record proxy CONNECT failures separately from a provider HTTP response. Keep headers and payload out of evidence if they contain credentials or restricted data.
3. Confirm a successful operator-triggered Phase 01 live integration test across the actual adapter, normalization, write and read path. Require eligible closed candles with expected venue/currency, chronological coverage with gaps accounted for, OHLC invariants and units, source and receipt timestamps, freshness within the agreed data budget, a repeat fetch that preserves observation identity, and the app rendering the same values and data status. Check coverage and each intended use against the approval record before marking production approved.
4. Run deterministic offline adapter and recovery tests separately. The [synthetic response fixtures](docs/fixtures/provider-responses.v1.json) specify gap, open bar, duplicate, invalid bounds, schema drift, rate limit and timeout examples. Later tests inject them into the HTTP boundary and assert normalized or unavailable outcomes. Store fixtures separately from live observations and retain their synthetic designation in any demonstration.
5. When all candidates are blocked or rights remain unresolved, keep live status unavailable, run offline checks, and record the exact external prerequisite. Leave live integration blocked and the affected release gate open until a permitted test passes.

## Phase 01 provider verification

| Candidate | Exact implementation and request budget | Access and rights status |
| --- | --- | --- |
| Coinbase Exchange | GET `https://api.exchange.coinbase.com/products/BTC-USD/candles`, explicit UTC `start`, `end` and `granularity=86400`; window chunks of at most 250 days against the documented 300-bar request limit. | API, documentation and candidate market-data terms routes returned a Cloud CONNECT 403. Live schema, actual quota, geographic access and rights are unresolved. [Endpoint docs](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles) · [Candidate terms](https://www.coinbase.com/legal/market_data) |
| Kraken | GET `https://api.kraken.com/0/public/OHLC`, `pair=XBTUSD`, `interval=1440`, `since`; a bounded recent-window read with the provisional final bar excluded. Kraken documents a maximum of 720 recent entries, independent of `since`. | API, documentation and legal pages returned a Cloud CONNECT 403. No authorized live quota, regional restriction, history, attribution or use rights were confirmed. [Endpoint docs](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/) · [Legal](https://www.kraken.com/legal) |

The verified Cloud runtime policy has restricted egress and no custom provider grants. These are proxy denials prior to a provider response. The adapters use an operator-approved rate capped at three requests per second, bounded retry delays, request timeouts, a response-size cap and zero redirects. Runtime approval uses a dated, exact-endpoint record that can allow a segregated local check or approved production use; both require reviewed storage, display and derived-use rights. Default status is unavailable. The app does not implement redistribution. See the [authorized Windows smoke instructions](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke).

### Independent review recheck

Rechecked the two API routes and provider legal pages in the current restricted Cloud environment. All four returned CONNECT 403 before any provider response. There were no custom grants for the provider hosts. **Coinbase Exchange and Kraken are unapproved for production in this project.** Live payload schema, geography, observed rate limits, recent coverage and storage, display, attribution and derived-use rights remain unverified. No access restrictions were circumvented.

Approved local use would hold a provider-wide reservation for 15 minutes across display windows and preserve any longer valid Retry-After deadline. Each acquisition has bounded retries, socket timeouts, a two-page Coinbase limit for its specified daily window, one Kraken OHLC request plus bounded retries, and payload and row budgets. The [authorized Windows checklist](docs/PHASE_01_RUNBOOK.md#authorized-windows-live-smoke) specifies the evidence needed to close C1. An operator JSON file records an attestation and does not confer or independently verify permission.

## Current live candidate

The reconnected Cloud environment accepted authorized CoinLore quote and history requests and Kraken public REST comparisons. It still rejected the tested Kraken and Binance streaming hosts at CONNECT. The selected source for **local attributed evaluation** is CoinLore, for both reference quotes and closed daily history. Kraken is an independent comparison source. There is no approved production fallback. See the [current selection report](docs/LIVE_DATA_PROVIDER_SELECTION.md) for official terms, measured reachability, approved scope and exact clarification questions, and [actual verification](docs/LIVE_DATA_VERIFICATION.md) for response digests and coverage.

## Phase 02 portfolio research inputs

Local descriptive research uses attributed CoinLore fiat USD reference prices and closed BTC and ETH daily history. No durable provider archive, use of a verified Kraken stream, public deployment or AI processing is enabled by Phase 02. Historical timestamped FX and longer same-basis USD histories require separate verification. [Coverage and extension assessment](docs/PHASE_02_DATA_COVERAGE.md)

## Phase 03 technical research

Phase 03 adds no provider approval. Attributed local CoinLore daily BTC and ETH USD references feed approved daily technical research. CoinLore volume is reported in USD. Trade-level and intraday results retain separate gates. [Phase 03 findings](docs/PHASE_03_DATA_COVERAGE.md)

### Phase 03 review follow-up

For Phase 03 remediation, published Binance Vision terms permit the opt-in local noncommercial evaluation of its associated Spot USDT route. The browser verified 90-day C3 intraday coverage for BTC and ETH at 15 minutes, 1 hour and 4 hours. CoinLore's USD reference remains separate. [Scope and observed counts](docs/PHASE_03_DATA_COVERAGE.md)

## Phase 04 source controls

The independent review confirmed Alternative.me’s free public API, attributed commercial use, anti-impersonation rules and full-history request. The fixed-route JSON adapter and user-attested local historical import retain separate provenance. Cloud access remains denied before an upstream response. Its Bitcoin-oriented index retains provider classes and receipt times. CoinLore remains the scoped common USD comparison source. Official Coin Metrics archive samples provided structurally longer USD histories under a stated noncommercial licence, with historical timing and current coverage unverified for this workflow. [Phase 04 coverage and rights](docs/PHASE_04_DATA_COVERAGE.md)

## Phase 05 participant data

Binance Vision Spot public REST reached HTTP 200 on the scoped noncommercial BTC/ETH USDT routes. Futures archives and official institutional data probes were blocked at Cloud. Local archive and disclosure imports record official-source attestation and receipt when used. [Phase 05 provider assessment](docs/PHASE_05_PROVIDER_ASSESSMENT.md)

## Phase 05 remediation source status

Binance Vision Spot furnished 30 eligible UTC closes each for BTC/USDT and ETH/USDT. Cloud CONNECT 403 blocked the tested derivatives, CFTC, iShares and SEC routes before a provider response. The existing noncommercial Binance Vision scope remains limited to acknowledged local research. [Source probes and coverage](docs/PHASE_05_PROVIDER_ASSESSMENT.md)

## Phase 06 scoped admission

Coin Metrics Community GitHub CSVs are admitted only for acknowledged attributed local noncommercial research under CC BY-NC 4.0. Companion files, licensing, network reachability, publication semantics and historical coverage are recorded separately. No observed DefiLlama aggregate, Solana RPC or explorer scope passed admission. [Provider rights and connectivity](docs/PHASE_06_PROVIDER_ASSESSMENT.md)

## Phase 07 macro and government admission

The local Phase 07 registry records exact series identities and endpoints for OMB, WDI, public-sector FRED/ALFRED series, ECB deposit facility and GPO. Direct OMB, WDI and GPO were verified. FRED and ECB imports remain scoped to matching series and exact provider schemas. Cloud CONNECT denials are distinct from upstream rejection. Attributed local use, historical revisions, storage and wider distribution are assessed separately. [Provider assessment](docs/PHASE_07_PROVIDER_ASSESSMENT.md)

Phase 08 uses admitted Terra Classic release and GPO factual metadata and approved Coin Metrics local histories. Wider official sources and traditional financial prices are gated by identity, coverage, permission and access. [Phase 08 provider assessment](docs/PHASE_08_PROVIDER_ASSESSMENT.md)

Phase 09 uses the existing scoped Coin Metrics, CoinLore, Alternative.me, Binance Vision and eligible Phase 07 paths. Global aggregation, new endpoints, durable storage and AI export need their own rights and coverage. [Phase 09 provider assessment](docs/PHASE_09_PROVIDER_ASSESSMENT.md)

Phase 10 adds an explicitly separate Binance Vision SOL/USDT spot daily research adapter under attributed local noncommercial scope. It admits no USD conversion or executable fee/depth evidence. [Phase 10 provider assessment](docs/PHASE_10_PROVIDER_ASSESSMENT.md)

## Phase 10A automatic public routes

The core acquisition runner is keyless. It reuses approved Binance Spot, Coin Metrics Community, GPO, Alternative.me, FRED and Binance archive routes. A successful filesystem write or publisher response does not grant model, AI, or redistribution rights. Each dataset retains its native denomination, actual receipt, source terms, and associated production checks. [Endpoints, scope and validation](docs/PHASE_10A_AUTOMATIC_PUBLIC_DATA.md)

Phase 10 adds a registered same-pair Binance Spot fallback and keyless admission of Coin Metrics contract histories and original GitHub client release metadata. Source denials, dataset scopes, clock and permission limits, and genuine provider observations are recorded in the [closure report](docs/PHASE_10_CLOSURE.md).

The Phase 11B source reviews distinguish reachable but unapproved Kraken historical research, verified Coin Metrics native archives, verified Terra publisher records and Cloud-denied independent candidates. [Coverage, checksums and permission scopes](docs/PHASE_11B_REMEDIATION.md)

## Phase 11C source scope

The approved Coin Metrics Community lane includes BSV, BTG, XMR, DCR, XEM and XTZ daily USD references and eligible native transaction and active-address aggregates. Original publication times, direct block finality, dated listing and sector history require different evidence. Kraken SOL/USD is technically reachable; automated third-party use remains subject to applicable publisher consent. [Receipts and rights](docs/PHASE_11C_REMEDIATION.md)

## Phase 11D source-use gates

The automatic acquisition registry now holds a separate product permission for each data usage. The authorized automatic Binance and Alternative.me sources have genuine publisher receipts and the existing local noncommercial scope. Machine learning, AI processing, public display and redistribution require separate review. [Licensing checklist and evidence](docs/PHASE_11D_REMEDIATION.md#legal-and-deployment-review)

Phase 11E admits checksum-verified Binance published distance bands for attributed local research and keeps them separate from executable book observations. The original automatic fitting consent is additional to the central publisher scope. Newly admitted data families do not acquire training rights from research-use admission. [Publisher scope and operational evidence](docs/PHASE_11E_CLOSURE.md)

Phase 12 continuous local operation uses the previously scoped Binance public data, Alternative.me and original Anza publisher metadata. Output is private and locally attributed. Original publication precision and acquisition clocks remain distinct. Live Spot, expanded official event domains, SOL futures instrument verification and additional institutional, vintage and liquidity sources remain independently gated. [Actual endpoint results and scopes](docs/PHASE_12_IMPLEMENTATION.md#network-and-permissions)
