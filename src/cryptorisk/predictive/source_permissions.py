"""Product usage ceilings for registered sources. Session authorization is separate."""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class Use(StrEnum):
    ACQUIRE = "automated acquisition"
    STORE = "private local storage"
    RETAIN = "historical retention"
    RESEARCH = "private research"
    DERIVE = "derived analytics"
    TRAIN = "model training"
    AI = "model processing"
    DISPLAY = "public display"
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
