# Phase 08 local runbook

Run `uv sync --locked` and `uv run --locked streamlit run app.py --server.address 127.0.0.1`. Select **Financial Crisis Laboratory** and enable attributed local crisis research. Select a case and a price workspace, then explicitly read an approved BTC, ETH or SOL history. The catalogue's primary-source chronology reports publication, actual receipt, revision and cutoff. News or citation text does not become an automatically admitted event.

To stress custom assets, enter holdings or transaction history in **Portfolio**, confirm exact marks and FX, and choose **Freeze valuation for crisis stress**. Select **Frozen Phase 02 portfolio** under the laboratory's stress workspace. Clearing the portfolio session clears the valuation. Revoking crisis scope clears the laboratory archive selection and frozen valuation. Switching sessions does not transfer private exposures.

## Founder-assisted download checklist

Save original files from the exact official records below. Include any source-use terms and precise download time. Keep them outside Git. Once supplied, source identity, temporal scope and rights must be reviewed before a new source is admitted. Do not export private case materials through an unrelated mirror.

| Source identity and requested scope | Official file and local filename |
| --- | --- |
| Federal Reserve History, Great Depression. Event window 1929-09-03 to 1933-03-06. Include dated disclosures, subsequent actions and original publication metadata where available. | [great-depression.html](https://www.federalreservehistory.org/essays/great-depression) |
| Federal Reserve History, Black Monday, 1987. Event window 1987-10-14 to 1987-10-30. Include dated disclosures, subsequent actions and original publication metadata where available. | [stock-market-crash-of-1987.html](https://www.federalreservehistory.org/essays/stock-market-crash-of-1987) |
| Federal Reserve History, Asian financial crisis. Event window 1997-07-01 to 1998-12-31. Include dated disclosures, subsequent actions and original publication metadata where available. | [asian-financial-crisis.html](https://www.federalreservehistory.org/essays/asian-financial-crisis) |
| Federal Reserve Board, Dot-com bubble decline. Event window 2000-03-10 to 2002-10-09. Include dated disclosures, subsequent actions and original publication metadata where available. | [fed-july-2001.html](https://www.federalreserve.gov/boarddocs/hh/2001/july/testimony.htm) |
| Financial Crisis Inquiry Commission, Global financial crisis. Event window 2007-08-01 to 2009-03-09. Include dated disclosures, subsequent actions and original publication metadata where available. | [GPO-FCIC.pdf](https://www.govinfo.gov/content/pkg/GPO-FCIC/pdf/GPO-FCIC.pdf) |
| European Central Bank, European sovereign debt crisis. Event window 2010-04-01 to 2012-09-06. Include dated disclosures, subsequent actions and original publication metadata where available. | [ecb-omt-2012.html](https://www.ecb.europa.eu/press/pr/date/2012/html/pr120906_1.en.html) |
| Federal Reserve Board, COVID-19 market crash. Event window 2020-02-19 to 2020-03-23. Include dated disclosures, subsequent actions and original publication metadata where available. | [fed-march-15-2020.html](https://www.federalreserve.gov/newsevents/pressreleases/monetary20200315a.htm) |
| Mt. Gox, Mt. Gox collapse. Event window 2014-02-07 to 2014-03-07. Include dated disclosures, subsequent actions and original publication metadata where available. | [20140228-announcement_eng.pdf](https://www.mtgox.com/img/pdf/20140228-announcement_eng.pdf) |
| Bank for International Settlements, 2018 cryptocurrency bear market. Event window 2018-01-07 to 2018-12-15. Include dated disclosures, subsequent actions and original publication metadata where available. | [bis-2018-crypto.html](https://www.bis.org/publ/arpdf/ar2018e5.htm) |
| People’s Bank of China, China cryptocurrency restrictions. Event window 2021-09-17 to 2021-10-04. Include dated disclosures, subsequent actions and original publication metadata where available. | [pboc-virtual-currency-2021.html](https://www.pbc.gov.cn/en/3688110/3688172/4157443/4353814/index.html) |
| SEC, Terra, original LUNA and UST collapse. Event window 2022-05-06 to 2022-05-20. Include dated disclosures, subsequent actions and original publication metadata where available. | [sec-terra-2024.html](https://www.sec.gov/newsroom/press-releases/2024-73) |
| FTC, Celsius failure. Event window 2022-06-10 to 2022-07-14. Include dated disclosures, subsequent actions and original publication metadata where available. | [ftc-celsius-2023.html](https://www.ftc.gov/news-events/news/press-releases/2023/07/ftc-reaches-settlement-crypto-platform-celsius-network-charges-former-executives-duping-consumers) |
| Monetary Authority of Singapore, Three Arrows Capital failure. Event window 2022-06-13 to 2022-07-08. Include dated disclosures, subsequent actions and original publication metadata where available. | [mas-three-arrows-2022.html](https://www.mas.gov.sg/regulation/enforcement/enforcement-actions/2022/mas-reprimands-three-arrows-capital-pte-ltd) |
| US Department of Justice, FTX collapse. Event window 2022-11-02 to 2022-11-21. Include dated disclosures, subsequent actions and original publication metadata where available. | [doj-ftx-2024.html](https://www.justice.gov/opa/pr/samuel-bankman-fried-sentenced-25-years-his-orchestration-multiple-fraudulent-schemes) |
| FDIC, Silicon Valley Bank receivership. Event window 2023-03-08 to 2023-03-16. Include dated disclosures, subsequent actions and original publication metadata where available. | [fdic-svb-2023.html](https://www.fdic.gov/news/press-releases/2023/pr23016.html) |
| Circle, USDC depegging after SVB. Event window 2023-03-10 to 2023-03-17. Include dated disclosures, subsequent actions and original publication metadata where available. | [circle-svb-2023.html](https://www.circle.com/blog/an-update-on-usdc-and-silicon-valley-bank) |
| Yale Shiller US equity history, 1871 onward. Supply original frequency and terms before any monthly structural use. | [ie_data.xls](https://www.econ.yale.edu/~shiller/data/ie_data.xls) |
| Approved daily traditional benchmark source. Supply a licensed native daily series plus calendar and opening/closing convention for 1929–1933, 1987, 1997–1998, 2000–2002, 2007–2009, 2010–2012 and February–March 2020. No exact daily download was independently approved. | Provider approval pending. Preserve the official series ID, URL, filename, rights and country/venue identity. |

The Terra Classic metadata and GPO context already verified are listed in the [source verification](PHASE_08_VALIDATION.md). Normal CI does not fetch external sources.

## Verification commands

```sh
uv run --locked pytest
uv run --locked ruff check src tests app.py
uv run --locked ruff format --check src tests app.py
uv export --locked --no-emit-project --output-file /tmp/cryptorisk-p8-audit.txt
uv run --locked pip-audit --disable-pip --require-hashes -r /tmp/cryptorisk-p8-audit.txt
git diff --check
```
