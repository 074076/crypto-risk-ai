"""Product usage ceilings for registered sources. Session authorization is separate."""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from urllib.parse import urlsplit


class Use(StrEnum):
    ACQUIRE = "automated acquisition"
    STORE = "private local storage"
    RETAIN = "historical retention"
    RESEARCH = "private research"
    DERIVE = "derived analytics"
    TRAIN = "model training"
    AI = "model processing"
    DISPLAY = "public display"
    PRIVATE_DISPLAY = "authenticated private remote display"
    RAW_SHARE = "raw redistribution"
    DERIVED_SHARE = "derived redistribution"
    COMMERCIAL = "commercial use"


@dataclass(frozen=True)
class Policy:
    terms: str
    uses: frozenset[Use]
    attribution: str
    needs_key: bool = False


LOCAL = frozenset({Use.ACQUIRE, Use.STORE, Use.RETAIN, Use.RESEARCH, Use.DERIVE})
GITHUB = "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service"
FRED = "https://fred.stlouisfed.org/legal/"
POLICIES = MappingProxyType(
    {
        "alternative-me": Policy(
            "https://alternative.me/crypto/fear-and-greed-index/#api",
            LOCAL,
            "Alternative.me attribution adjacent to index observations",
        ),
        "binance-vision": Policy(
            "https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md",
            LOCAL,
            "Binance public data attribution; CC BY-NC-SA 4.0",
        ),
        "coin-metrics": Policy(
            "https://github.com/coinmetrics/data/blob/master/LICENSE",
            LOCAL,
            "Coin Metrics Community; CC BY-NC 4.0",
        ),
        "federal-reserve-board": Policy(
            "https://www.federalreserve.gov/disclaimer.htm",
            LOCAL | {Use.PRIVATE_DISPLAY},
            "Federal Reserve Board",
        ),
        "bureau-labor-statistics": Policy(
            "https://www.bls.gov/bls/linksite.htm",
            LOCAL | {Use.PRIVATE_DISPLAY},
            "U.S. Bureau of Labor Statistics",
        ),
        "fred": Policy(FRED, LOCAL, "FRED and original series publisher; registered series only"),
        "alfred": Policy(
            FRED, LOCAL, "ALFRED and original series publisher; registered series only", True
        ),
        "terra-releases": Policy(GITHUB, LOCAL, "Original Terra Classic release metadata"),
        "solana-releases": Policy(GITHUB, LOCAL, "Original Solana/Anza release metadata"),
        "gpo": Policy("https://github.com/usgpo/api/blob/main/LICENSE.md", LOCAL, "U.S. GPO"),
        "kraken": Policy("https://www.kraken.com/legal/global-terms", frozenset(), "Kraken"),
    }
)


def allows(provider, *uses):
    policy = POLICIES.get(provider)
    return policy is not None and all(use in policy.uses for use in uses)


def permits_witness(witness, use):
    source = urlsplit(witness.source)
    if source.scheme != "https" or source.username or source.password:
        return False
    targets = {
        "api.alternative.me": "alternative-me",
        "data.binance.vision": "binance-vision",
        "data-api.binance.vision": "binance-vision",
        "fred.stlouisfed.org": "fred",
        "api.stlouisfed.org": "alfred",
    }
    provider = targets.get(source.netloc)
    if source.netloc == "raw.githubusercontent.com" and source.path.startswith(
        "/coinmetrics/data/"
    ):
        provider = "coin-metrics"
    return allows(provider, use)
