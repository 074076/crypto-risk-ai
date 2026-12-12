"""Fixed provider scopes. Restrictions apply to the dataset, not its host."""

from cryptorisk.macro.contracts import BILLION, MILLION, THOUSAND, SeriesSpec
from cryptorisk.macro.contracts import Frequency as F

US_RIGHTS = "US federal agency data · attribution and local research"
EU_RIGHTS = "ECB statistical data · attributed noncommercial local research"
BOJ_RIGHTS = "Bank of Japan data · attribution and local research"
RBI_RIGHTS = "RBI statistics · local research pending verified reuse scope"
WDI_URL = "https://raw.githubusercontent.com/worldbank/macroanomaly/main/inst/extdata/wdi_data_long_subset.csv"
WDI_RIGHTS = "World Bank WDI · attribution · local descriptive use"
WDI_INDICATOR = "NY.GDP.MKTP.CN.AD"
OMB_RIGHTS = "OMB Budget FY2017 · US government work · attributed local research"
OMB_URL = "https://raw.githubusercontent.com/WhiteHouse/budgetdata/2017/data/receipts.csv"
ECB_KEY = "FM/B.U2.EUR.4F.KR.DFR.LEV"
ECB_URL = f"https://data-api.ecb.europa.eu/service/data/{ECB_KEY}?format=csvdata"
ALFRED_URL = "https://api.stlouisfed.org/fred/series/observations"
FED = "Federal Reserve"
BLS = "Bureau of Labor Statistics"
BEA = "Bureau of Economic Analysis"
TREASURY = "US Treasury"


def _fred(
    key,
    label,
    institution,
    frequency,
    unit,
    currency=None,
    seasonal="NSA",
    *,
    multiplier=1,
    family=None,
    definition=None,
):
    return SeriesSpec(
        key,
        label,
        "US",
        institution,
        frequency,
        unit,
        currency,
        seasonal,
        definition or label,
        "FRED",
        f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={key}",
        US_RIGHTS,
        multiplier=multiplier,
        family=family,
    )


SERIES = {
    s.key: s
    for s in (
        _fred(
            "DFEDTARL", "Fed target range lower limit", FED, F.DAILY, "percent", family="fed target"
        ),
        _fred(
            "DFEDTARU", "Fed target range upper limit", FED, F.DAILY, "percent", family="fed target"
        ),
        _fred(
            "FEDFUNDS", "Effective federal funds rate · monthly average", FED, F.MONTHLY, "percent"
        ),
        _fred("EFFR", "Effective federal funds rate", "New York Fed", F.DAILY, "percent"),
        _fred(
            "WALCL",
            "Federal Reserve total assets · Wednesday level",
            FED,
            F.WEEKLY,
            "nominal currency",
            "USD",
            multiplier=MILLION,
            family="USD stock",
        ),
        _fred(
            "WDTGAL",
            "Treasury General Account · Wednesday level",
            FED,
            F.WEEKLY,
            "nominal currency",
            "USD",
            multiplier=MILLION,
            family="USD stock",
        ),
        _fred(
            "RRPONTSYD",
            "Overnight reverse repo accepted · daily",
            "New York Fed",
            F.DAILY,
            "nominal currency",
            "USD",
            multiplier=BILLION,
            family="USD stock",
        ),
        _fred(
            "WRESBAL",
            "Reserve balances · Wednesday level",
            FED,
            F.WEEKLY,
            "nominal currency",
            "USD",
            multiplier=MILLION,
        ),
        _fred(
            "M1SL",
            "US M1 money stock",
            FED,
            F.MONTHLY,
            "nominal currency",
            "USD",
            "SA",
            multiplier=BILLION,
            family="US M1",
        ),
        _fred(
            "M2SL",
            "US M2 money stock",
            FED,
            F.MONTHLY,
            "nominal currency",
            "USD",
            "SA",
            multiplier=BILLION,
            family="US M2",
        ),
        _fred(
            "CPIAUCSL",
            "US headline CPI index",
            BLS,
            F.MONTHLY,
            "price index",
            seasonal="SA",
            definition="All-item urban consumer CPI, 1982–84=100",
        ),
        _fred(
            "CPILFESL",
            "US core CPI index",
            BLS,
            F.MONTHLY,
            "price index",
            seasonal="SA",
            definition="Urban consumer CPI excluding food and energy, 1982–84=100",
        ),
        _fred(
            "PCEPI",
            "US PCE price index",
            BEA,
            F.MONTHLY,
            "price index",
            seasonal="SA",
            definition="Personal consumption expenditures price index",
        ),
        _fred(
            "PCEPILFE",
            "US core PCE price index",
            BEA,
            F.MONTHLY,
            "price index",
            seasonal="SA",
            definition="PCE price index excluding food and energy",
        ),
        _fred(
            "PPIACO",
            "US producer prices · all commodities",
            BLS,
            F.MONTHLY,
            "price index",
            definition="PPI all commodities, 1982=100",
        ),
        _fred("UNRATE", "US unemployment rate", BLS, F.MONTHLY, "percent", seasonal="SA"),
        _fred(
            "PAYEMS",
            "US nonfarm payroll employment",
            BLS,
            F.MONTHLY,
            "people",
            seasonal="SA",
            multiplier=THOUSAND,
        ),
        _fred(
            "CIVPART", "US labor force participation rate", BLS, F.MONTHLY, "percent", seasonal="SA"
        ),
        _fred(
            "GDP",
            "US nominal GDP · SAAR",
            BEA,
            F.QUARTERLY,
            "nominal currency",
            "USD",
            "SAAR",
            multiplier=BILLION,
        ),
        _fred(
            "GDPC1",
            "US real GDP · chained dollars · SAAR",
            BEA,
            F.QUARTERLY,
            "real currency",
            "USD",
            "SAAR",
            multiplier=BILLION,
            definition="Billions of chained 2017 dollars at annual rate",
        ),
        _fred(
            "INDPRO",
            "US industrial production index",
            FED,
            F.MONTHLY,
            "positive level",
            seasonal="SA",
        ),
        _fred(
            "RSAFS",
            "US retail and food services sales",
            "US Census Bureau",
            F.MONTHLY,
            "nominal currency",
            "USD",
            "SA",
            multiplier=MILLION,
        ),
        _fred(
            "DGS3MO",
            "US 3-month Treasury constant maturity",
            FED,
            F.DAILY,
            "percent",
            family="nominal Treasury",
        ),
        _fred(
            "DGS2",
            "US 2-year Treasury constant maturity",
            FED,
            F.DAILY,
            "percent",
            family="nominal Treasury",
        ),
        _fred(
            "DGS5",
            "US 5-year Treasury constant maturity",
            FED,
            F.DAILY,
            "percent",
            family="nominal Treasury",
        ),
        _fred(
            "DGS10",
            "US 10-year Treasury constant maturity",
            FED,
            F.DAILY,
            "percent",
            family="nominal Treasury",
        ),
        _fred(
            "DGS30",
            "US 30-year Treasury constant maturity",
            FED,
            F.DAILY,
            "percent",
            family="nominal Treasury",
        ),
        _fred(
            "DFII10",
            "US 10-year Treasury inflation-indexed yield",
            FED,
            F.DAILY,
            "percent",
            family="real Treasury",
        ),
        _fred(
            "DTWEXBGS",
            "Broad trade-weighted US dollar index",
            FED,
            F.DAILY,
            "positive level",
            definition="Nominal broad dollar index, January 2006=100. Distinct from DXY.",
        ),
        _fred(
            "DCOILWTICO",
            "WTI Cushing spot crude oil",
            "US Energy Information Administration",
            F.DAILY,
            "USD/barrel",
            "USD",
            definition="Cushing, Oklahoma WTI spot price, USD/barrel",
        ),
        _fred(
            "DCOILBRENTEU",
            "Brent Europe spot crude oil",
            "US Energy Information Administration",
            F.DAILY,
            "USD/barrel",
            "USD",
            definition="Europe Brent spot price FOB, USD/barrel",
        ),
        SeriesSpec(
            "ECB_DFR",
            "ECB deposit facility rate · change dates",
            "Euro area",
            "European Central Bank",
            F.DAILY,
            "percent",
            None,
            "NSA",
            "Deposit facility interest rate level on effective change dates",
            "ECB",
            ECB_URL,
            EU_RIGHTS,
            "Europe/Frankfurt",
            family="ECB deposit facility",
        ),
        SeriesSpec(
            "OMB_FY17_RECEIPTS",
            "US federal governmental receipts · FY2017 Budget vintage",
            "US",
            "Office of Management and Budget",
            F.ANNUAL,
            "nominal currency",
            "USD",
            "NSA",
            "Actual historical account receipts, on- and off-budget, excluding the 1976 transition quarter",
            "OMB",
            OMB_URL,
            OMB_RIGHTS,
            multiplier=THOUSAND,
            family="OMB receipts",
        ),
    )
}

# Only the nominal linked-LCU series and three explicit country/currency scopes.
for country, code, name, currency in (
    ("US", "USA", "United States", "USD"),
    ("JP", "JPN", "Japan", "JPY"),
    ("IN", "IND", "India", "INR"),
):
    key = f"WDI_GDP_{code}"
    SERIES[key] = SeriesSpec(
        key,
        f"{name} nominal GDP · WDI linked series",
        country,
        "World Bank",
        F.ANNUAL,
        "nominal currency",
        currency,
        "annual",
        "GDP: linked series (current LCU)",
        "World Bank WDI",
        WDI_URL,
        WDI_RIGHTS,
        "UTC",
        family="WDI linked nominal GDP",
    )


# Withheld families deliberately have no parser admission on just a matching ticker.
UNAVAILABLE = {
    "Central banks": "BoJ and RBI histories need verified exact policy instruments and source schemas. QE/QT operations and guidance require separate dated records.",
    "Inflation and growth": "Country releases, initial claims, wages and licensed surveys require their own source and vintage review.",
    "Credit and recession": "No approved credit-spread observations or real-time recession chronology. The recession references remain descriptive.",
    "Global liquidity": "No approved cross-country monetary aggregate with compatible definitions and dated FX.",
    "Cross-asset markets": "Volatility and equity benchmark histories require separate data rights and confirmed market calendars.",
}
