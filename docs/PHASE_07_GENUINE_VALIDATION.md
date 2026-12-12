# Phase 07 final genuine-data validation

Draft PR #8 continues the independently assessed revision `984be8a3ccafb36d6b6d529d3097fbcbea0af043` (93/100) and the previously validated Treasury/ECB import commit `4067288662bfd2bf8be1462e10547c07fbb12058`. Phase 08 remains outside this review.

## Admission and provenance

The production `read_batch` path admitted all **17 of 17** founder-attested originals. File sizes, SHA-256 fingerprints, headers, date identities and numeric values were independently checked against the supplied bytes. The batch contains **76,822 eligible observations and 5,129 explicit blanks**. It has zero duplicate dates and zero invalid or nonfinite supplied values. Blanks are unavailable and no observations were interpolated. FRED uses `observation_date,<series ID>`. The ECB export uses the exact SDMX series key, dimensions, rate unit and scale. The transport added numbered attachment prefixes, which were removed only from the supplied filenames for admission. `data.csv` was accepted under its downloaded name and identified as `ECB_DFR` by its contents. The original bytes stayed outside Git, CI and any deployment.

The table records the actual local receipt of each file on 2026-12-12 and the successful admission completed at 05:08:30 UTC. The founder's original download times and upstream historical publication timestamps were unavailable. The local receipt is evidence of import, and source origin is user attestation.

| File | Admitted ID | Bytes | First | Last | Eligible | Blank | Actual receipt UTC | SHA-256 |
| --- | --- | ---: | --- | --- | ---: | ---: | --- | --- |
| DGS3MO.csv | DGS3MO | 187431 | 1981-09-01 | 2026-12-10 | 11318 | 495 | 2026-12-12T05:08:29.941678+00:00 | 8dbf3d3e002bf5fe1c33b7aeb2130ac8cd6e9a4bcb75b76fbae0bd81760608f8 |
| data.csv | ECB_DFR | 20943 | 1999-01-01 | 2026-09-16 | 69 | 0 | 2026-12-12T05:08:30.054708+00:00 | 3b8163aa7331ea6fc41fbf8dbb9833de64b40f6cec4977efbb9bac834b7946af |
| DFII10.csv | DFII10 | 99887 | 2003-01-02 | 2026-12-10 | 5989 | 257 | 2026-12-12T05:08:30.055826+00:00 | 29e4e3690bd78118e9736aaa1e91f02304d469468aab9290b17a6d6c9481cc52 |
| DGS10.csv | DGS10 | 269707 | 1962-01-02 | 2026-12-10 | 16220 | 723 | 2026-12-12T05:08:30.143523+00:00 | 0df617f5e294491e0570275225e84ae67447dae5661ea7b314b04875ba85b2b7 |
| DGS2.csv | DGS2 | 209880 | 1976-06-01 | 2026-12-10 | 12628 | 555 | 2026-12-12T05:08:30.308978+00:00 | 01cdeddfa56a61f7853c02ad9d6ce2b33fb86536b65dc2027cfe264babba7983 |
| CPILFESL.csv | CPILFESL | 15641 | 1957-01-01 | 2026-11-01 | 838 | 1 | 2026-12-12T05:08:30.426264+00:00 | abff017b57d7cae6951060865e5ea43a15ce17375b9a3573f1c89b8c5ccd925c |
| DFEDTARL.csv | DFEDTARL | 105146 | 2008-12-16 | 2026-12-11 | 6570 | 0 | 2026-12-12T05:08:30.434513+00:00 | d30b0c872d23690ccc182ed5200e75d0eb16b2df06c4bb65b635359cbf3cc88c |
| RRPONTSYD.csv | RRPONTSYD | 96192 | 2003-02-07 | 2026-12-11 | 3386 | 2835 | 2026-12-12T05:08:30.493546+00:00 | cf8d88fb8d1e8e0c8d1e148aa80a966f02b1e63f1848e79a11a72f0d74aee1a2 |
| PCEPI.csv | PCEPI | 14786 | 1959-01-01 | 2026-10-01 | 814 | 0 | 2026-12-12T05:08:30.533328+00:00 | b1b268da7dc4ae774a6d69e39bd1f852ef36ede9cad484c4cea6b984b766aa0e |
| UNRATE.csv | UNRATE | 14241 | 1948-01-01 | 2026-11-01 | 946 | 1 | 2026-12-12T05:08:30.541334+00:00 | 2e01edb288c3e74a52da35706133d763ec6b488b56d5edb51a0ef57fa01e7754 |
| WDTGAL.csv | WDTGAL | 21705 | 2002-12-18 | 2026-12-09 | 1252 | 0 | 2026-12-12T05:08:30.550633+00:00 | 2131ebe6db1c966a03cfeb9aa7cdd45933c04ce1cfd679c88f373da557881866 |
| EFFR.csv | EFFR | 109362 | 2000-07-03 | 2026-12-10 | 6638 | 261 | 2026-12-12T05:08:30.562261+00:00 | cc3ef5fe74f4800054e88632115c07d2fc1057f998e226293a03aafbab00c6fd |
| DFEDTARU.csv | DFEDTARU | 105146 | 2008-12-16 | 2026-12-11 | 6570 | 0 | 2026-12-12T05:08:30.623905+00:00 | 41cd7ed9a3ac21cf4b4c90fabec908003f259031dd8653d150c50e1fd74fa120 |
| PAYEMS.csv | PAYEMS | 18441 | 1939-01-01 | 2026-11-01 | 1055 | 0 | 2026-12-12T05:08:30.683594+00:00 | 29bdd624081ff5b8fbe062c0ef67afc6107c523b4d42407e6f10f089d2b12ad1 |
| CPIAUCSL.csv | CPIAUCSL | 17801 | 1947-01-01 | 2026-11-01 | 958 | 1 | 2026-12-12T05:08:30.694088+00:00 | 4e5106a77e46ea483177288858343ee0d4d121dad1db846e6176d6ea50659080 |
| GDPC1.csv | GDPC1 | 6548 | 1947-01-01 | 2026-07-01 | 319 | 0 | 2026-12-12T05:08:30.703991+00:00 | 594247814923b76d0e9bc868d8e4f8c7fe67c7353cb6f98230c031690c23f6aa |
| WALCL.csv | WALCL | 23510 | 2002-12-18 | 2026-12-09 | 1252 | 0 | 2026-12-12T05:08:30.707406+00:00 | e6b3c1923afe1dd51c891572089415f93ea8890ccf96f6d743f45535085535a5 |

### Series conventions and rights

| Frequency | Series | Published values and conversion |
| --- | --- | --- |
| Daily levels | DFEDTARL, DFEDTARU, EFFR | US nominal policy-rate bands or effective overnight rates in percent, not seasonally adjusted. |
| Change dates | ECB_DFR | Euro-area deposit facility nominal rate percent, unscaled, not seasonally adjusted. Gaps between effective dates follow the publisher's sampling design. |
| Wednesday balances | WALCL, WDTGAL | Federal Reserve total assets and Treasury General Account denominated in millions of USD. Convert to USD by multiplying by 1,000,000. Not seasonally adjusted. |
| Daily balances | RRPONTSYD | Overnight reverse repos in billions of USD. Convert to USD by multiplying by 1,000,000,000. Not seasonally adjusted. Only exact Wednesday matches apply in this proxy. |
| Monthly index | CPIAUCSL, CPILFESL, PCEPI | Seasonally adjusted price indexes. CPI uses 1982–84 = 100. PCE is the separate BEA index. Percentage changes come from index ratios. |
| Monthly labour | PAYEMS, UNRATE | Seasonally adjusted. Payroll is thousands of persons and scales by 1,000. Unemployment is a percent rate. |
| Quarterly output | GDPC1 | Billions of chained 2017 USD at seasonally adjusted annual rates. Adjacent-quarter growth is based on the relative level change. Compounding its ratio for four quarters gives the annualized growth rate. |
| Daily Treasury reference rates | DGS3MO, DGS2, DGS10, DFII10 | Nominal constant-maturity or inflation-indexed Treasury yields in percent, not seasonally adjusted. These are rates on US-dollar instruments. |

Production provenance uses the exact registry URLs documented in the [official source checklist](PHASE_07_RUNBOOK.md#founder-assisted-downloads). The FRED files cover the listed federal or Federal Reserve observations under the project's attributed local research scope. FRED serves other rights regimes that are outside this admission. The ECB export is scoped to attributed local noncommercial use. No broader public deployment, commercial release or redistribution decision follows from these checks. [Provider assessment](PHASE_07_PROVIDER_ASSESSMENT.md)

## Monetary policy and liquidity

Independent Decimal calculations matched every selected typed feature. On **December 11, 2026**, the Fed target range was **4.00%–4.25%** and the midpoint **4.125%**. The latest consecutive-day change was **0 bp**. The last observed transition was **+25 bp on December 10**. The 6,570 exact matched targets give 33 transitions and 6,536 unchanged adjacent days. An unchanged range provides no evidence of a separate official hold decision. EFFR was **4.14% on December 10**, and the exact same-day midpoint minus EFFR was **−1.5 bp**. These latest Fed observations were within their freshness thresholds at admission.

The ECB's last supplied effective change date was **September 16, 2026**, at **2.50%**. The Fed midpoint then was **3.625%**, giving a same-date Fed-minus-ECB difference of **112.5 bp**. This historical observation is stale against the December cutoff. No December differential uses an assumed carry-forward of the ECB file, and policy instruments remain distinct.

| December 9 matched Wednesday | Amount |
| --- | ---: |
| Federal Reserve total assets | $6.743107T |
| Treasury General Account | $823.025B |
| Overnight reverse repo | $0.281B |
| Simplified research proxy | **$5.919801T** |
| Weekly change | **+$127.569B** |
| Four-week change | **Unavailable. November 11 repo blank.** |
| Thirteen-week change | **+$23.319B** |

There were 702 compatible Wednesdays of 1,252, from March 19, 2003 through December 9, 2026. All 550 unsupported dates lack the required reverse-repo measurement. The 678 valid consecutive-week moves contained 373 expansions and 305 contractions. The largest expansion was $505.596B on March 25, 2020. The largest contraction was $424.631B on April 20, 2022. The calculation is a simplified US research proxy. It measures neither global liquidity nor investable capital.

## Inflation, labour, output and yields

| Observation | Independent monthly or quarterly | Independent annual or annualized |
| --- | ---: | ---: |
| Headline CPI, Nov 2026 | −0.0830% | +3.7325% year over year |
| Core CPI, Nov 2026 | +0.2448% | +2.9268% year over year |
| PCE price index, Oct 2026 | +0.3175% | +3.8446% year over year |
| Payroll employment, Nov 2026 | −6,000 people to 159,209,000 | — |
| Unemployment rate, Nov 2026 | −0.10 percentage points to 4.0% | — |
| Real GDP, 2026 Q3 | +1.0537% quarter over quarter | +4.2819% annualized, +2.2902% year over year |

November headline and core CPI acceleration are unavailable because the October 2025 index levels are blank. The most recent fully witnessed historical acceleration was September 2026, **+0.3642 percentage points** headline and **+0.1197 points** core. October PCE annual inflation accelerated **+0.1753 points**. A one-month decline in headline prices can coexist with positive annual inflation. Disinflation describes slower inflation across comparable rates and is distinct from falling price levels. These are latest revised measurements, and GDP and payroll data cannot be attributed to their first releases.

| December 10 | Level | 7-calendar-day change |
| --- | ---: | ---: |
| 3M nominal Treasury | 4.36% | +2 bp |
| 2Y nominal Treasury | 4.78% | −8 bp |
| 10Y nominal Treasury | 4.93% | −15 bp |
| 10Y inflation-indexed Treasury | 2.80% | −15 bp |
| 10Y−2Y spread | +15 bp | −7 bp, flattening |
| 10Y−3M spread | +57 bp | −17 bp, flattening |
| 10Y nominal minus real yield | +213 bp | 0 bp from the component changes |

Historical 10Y−2Y inversion occurred on 2,049 of 12,628 eligible joint dates, first on 1978-08-18 and last on 2024-09-05. The 10Y−3M curve inverted on 1,243 of 11,318 eligible dates, from 1981-09-01 to 2025-10-16. Among matched exact seven-day intervals, 10Y−2Y steepened 5,441 times, flattened 5,978 times and was unchanged 696 times. The corresponding 10Y−3M counts were 5,051, 5,422 and 386. TIPS yields are market-observed real reference rates. Nominal minus TIPS measures market inflation compensation with premia. Neither is an ex-post Fisher rate or a bond investment return.

## BTC, ETH and SOL retrospective research

The fixed approved Coin Metrics sources were reacquired on 2026-12-12 from 05:08:45 to 05:08:54 UTC. The fingerprints matched the previously validated archives. Coverage comprised **5,789 BTC closes**, **3,942 ETH closes** and **seven SOL closes**. [Archive coverage and fingerprints](PHASE_07_VALIDATION.md#genuine-acquisition-and-independent-checks)

The study relates exact macro changes or curve spreads to the following seven-calendar-day USD price return from the measurement-period boundary. It uses the source’s monthly or quarterly calendar, exact Wednesdays for liquidity and weekly yield research, and actual dated Fed changes for transitions. It requires all eight crypto marks, excludes gaps and overlapping windows, and bounds a study at the latest 365 eligible observations. The pooled mean uses the same dates as its compared sign groups. The Fed pool is conditional on an observed transition. Pearson, Spearman and regression require 30 varied outcomes. Directional means require 10 outcomes per group. Independent close-path arithmetic and Python standard-library correlation and OLS reproduced the engine results. The single-regressor slope is in return fractions per native macro unit. Figures describe associations after measurement boundaries, not tradeable responses to publication. Latest revisions may contain later information. No predictive or causal inference is intended.

| Macro observation | BTC n | BTC Pearson | BTC slope | BTC sample mean | ETH n | ETH Pearson | ETH slope | ETH sample mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fed midpoint change, percentage points | 31 | −0.3544 | −0.093809 | −2.094% | 31 | −0.1765 | −0.048252 | −3.999% |
| Liquidity change, USD billions | 365 | 0.0882 | 0.000083 | 1.129% | 365 | 0.0811 | 0.000099 | 1.318% |
| Headline inflation acceleration, percentage points | 188 | 0.0095 | 0.004915 | 4.024% | 127 | 0.1492 | 0.054319 | 2.518% |
| Real yield change, percentage points | 365 | −0.0306 | −0.023254 | 1.129% | 365 | −0.0488 | −0.048288 | 1.318% |
| 10Y−2Y spread, percentage points | 365 | 0.0012 | 0.000182 | 1.086% | 365 | 0.0642 | 0.012699 | 1.333% |
| Unemployment change, percentage points | 188 | 0.0487 | 0.011206 | 4.024% | 127 | 0.0154 | 0.002201 | 2.518% |
| Real GDP quarterly growth, fraction | 63 | 0.0294 | 0.271693 | 3.599% | 43 | −0.0634 | −0.573205 | 3.550% |

| Exclusions by macro observation | Missing measure or lag | Outside BTC / ETH coverage | Older than BTC / ETH sample cap |
| --- | ---: | ---: | ---: |
| Fed transitions | 1 | 2 / 2 | 0 / 0 |
| Liquidity | 566 | 37 / 132 | 276 / 181 |
| Headline inflation | 17 | 754 / 815 | 0 / 0 |
| Real yields | 28 | 416 / 675 | 440 / 181 |
| Curve | 34 | 1,789 / 2,050 | 449 / 188 |
| Unemployment | 3 | 756 / 817 | 0 / 0 |
| GDP | 1 | 255 / 275 | 0 / 0 |

The Fed study additionally excluded 6,536 unchanged daily targets. The eligible BTC and ETH samples had zero incomplete inner price paths and zero overlaps after these calendar rules. In the liquidity study, BTC returns averaged 1.387% on expansion dates and 0.820% on contraction dates against its 1.129% benchmark. ETH averaged 1.808% and 0.731% against 1.318%. Inverted-curve dates averaged 1.330% for BTC and 1.130% for ETH against pooled means of 1.086% and 1.333%. No SOL study had an eligible path because the archive contains fewer than eight closes. The results do not meet [the permanent BTC, ETH and SOL predictive-validation gate](BTC_ETH_SOL_PREDICTIVE_VALIDATION.md).

## Evidence states and requirement scope

Each displayed finding was rebuilt from the series book and its exact typed witnesses. Freshest Fed direction was mixed, US liquidity expansion and GDP expansion were supported, and liquidity contraction, GDP deterioration, unemployment-based weakening, curve inversion and real-yield increases were contradicted under their specific rules. Headline inflation acceleration and disinflation were insufficient because the prior annual baseline was missing. The latest ECB change-date reference was historical and stale. Credit stress remains reference-only. Cross-asset risk-off and regulatory uncertainty remain unavailable.

| Requirement | Verified in local review scope | Remaining requirement |
| --- | --- | --- |
| MAC-01 | Fed bounds and effective rate, dated ECB comparisons, Wednesday liquidity levels and changes | Verified point-in-time releases, BoJ and RBI, QE/QT and broader monetary coverage |
| MAC-02 | Genuine CPI, core CPI, PCE, labour, real GDP, nominal and real yield calculations and dated spread/inversion history | ALFRED vintages, original releases, credit, other approved instruments and markets |
| MAC-03 | Seven BTC/ETH descriptive macro studies with exact dates, complete price paths and signed comparisons | SOL sample, licensed equity and bond prices and other traditional-market histories, predictive validation |
| GEO-01 | Eight GPO actions already verified across three US bills | Comprehensive and international events, validated broader regulatory data |
| GEO-02 | Prior scoped BTC/ETH H.R. 5376 reactions and benchmark analysis preserved | SOL event window and broader confound coverage |

Reconstructed-public and recorded-acquisition views reject these snapshots. The importer also rejects reports asked for before the actual dataset receipt. For original point-in-time evidence, download ALFRED complete raw vintage responses for CPIAUCSL, CPILFESL, PCEPI, PAYEMS, UNRATE and GDPC1 first. Use the matching named per-series wrapper and preserve the release source. Fed decisions, effective dates and release calendars require separately verified official historical documents. [Exact ALFRED request settings](PHASE_07_RUNBOOK.md#founder-assisted-downloads)
