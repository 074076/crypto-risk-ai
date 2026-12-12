"""Dated crisis registry. Cited background and admitted chronology have separate evidence."""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from typing import Literal
from zoneinfo import ZoneInfo

from cryptorisk.macro.sources import _unique_json
from cryptorisk.onchain.contracts import revision, utc


@dataclass(frozen=True)
class Citation:
    institution: str
    url: str
    filename: str
    permissions: str


@dataclass(frozen=True)
class Case:
    key: str
    name: str
    classification: str
    affected: str
    start: date
    end: date
    vulnerability: str
    trigger: str
    transmission: str
    response: str
    uncertainty: str
    sources: tuple[Citation, ...]

    @property
    def traditional(self):
        return self.classification == "Traditional financial crisis"


US = "Cite US government factual metadata with attribution. Review third-party exhibits separately."
PUB = "Attribute the publisher. Evaluate excerpt, retention and redistribution rights before reuse."
T = "Traditional financial crisis"
C = "Digital asset crisis"


def case(
    key, name, cls, affected, start, end, weakness, trigger, channel, response, uncertainty, source
):
    return Case(
        key,
        name,
        cls,
        affected,
        date.fromisoformat(start),
        date.fromisoformat(end),
        weakness,
        trigger,
        channel,
        response,
        uncertainty,
        tuple(source),
    )


CASES = {
    item.key: item
    for item in (
        case(
            "depression",
            "Great Depression",
            T,
            "United States and international banking, trade and equities",
            "1929-09-03",
            "1933-03-06",
            "Banking fragility, indebtedness and the gold-standard constraint.",
            "The September equity peak preceded the October 1929 crash. Bank panics intensified in later years.",
            "Credit contraction, bank failures and international monetary transmission.",
            "The US bank holiday in March 1933 and subsequent banking and monetary reforms.",
            "Financial stabilization, index recovery and economic recovery occurred on different timelines.",
            [
                Citation(
                    "Federal Reserve History",
                    "https://www.federalreservehistory.org/essays/great-depression",
                    "great-depression.html",
                    PUB,
                )
            ],
        ),
        case(
            "black-monday",
            "Black Monday, 1987",
            T,
            "United States and other equity and futures markets",
            "1987-10-14",
            "1987-10-30",
            "Fragmented market capacity and feedback from dynamic hedging.",
            "Major equity declines culminated on 19 October 1987.",
            "Sell orders, market-making limits and transmission between index futures and stocks.",
            "The Fed indicated readiness to supply liquidity on 20 October. Market procedures changed subsequently.",
            "Portfolio insurance, international developments and execution capacity were interacting factors.",
            [
                Citation(
                    "Federal Reserve History",
                    "https://www.federalreservehistory.org/essays/stock-market-crash-of-1987",
                    "stock-market-crash-of-1987.html",
                    PUB,
                )
            ],
        ),
        case(
            "asian",
            "Asian financial crisis",
            T,
            "Thailand, Indonesia, South Korea and connected markets",
            "1997-07-01",
            "1998-12-31",
            "Foreign-currency debt, pegged exchange rates and short funding.",
            "Thailand floated the baht on 2 July 1997 amid pressure on its exchange-rate regime.",
            "Currency depreciation and external refinancing stress weakened corporate and bank balance sheets.",
            "Country-specific adjustments and IMF programs. Recovery timing varied across economies.",
            "Currency, equity and local purchasing-power outcomes require separate series.",
            [
                Citation(
                    "Federal Reserve History",
                    "https://www.federalreservehistory.org/essays/asian-financial-crisis",
                    "asian-financial-crisis.html",
                    PUB,
                )
            ],
        ),
        case(
            "dotcom",
            "Dot-com bubble decline",
            T,
            "United States technology equities and financing markets",
            "2000-03-10",
            "2002-10-09",
            "High growth expectations and valuations amid rapid technology investment.",
            "The technology market turned in March 2000. Financing and earnings expectations then weakened.",
            "Lower equity values and tighter financing interrupted investment and funding.",
            "The Fed eased policy in 2001 as the economy weakened.",
            "Sector indexes, broad markets and individual delisted companies had different experiences.",
            [
                Citation(
                    "Federal Reserve Board",
                    "https://www.federalreserve.gov/boarddocs/hh/2001/july/testimony.htm",
                    "fed-july-2001.html",
                    US,
                )
            ],
        ),
        case(
            "global-financial",
            "Global financial crisis",
            T,
            "United States housing, securitized credit, global banks",
            "2007-08-01",
            "2009-03-09",
            "Housing credit deterioration, securitization, leverage and runnable short-term funding.",
            "Funding stress surfaced in 2007. The Lehman bankruptcy in September 2008 was an escalation.",
            "Collateral repricing, repo haircuts, counterparty exposures and money-market withdrawals.",
            "Liquidity facilities, capital support and policy easing operated on different clocks.",
            "The inquiry is retrospective. Separate its publication from historical market information.",
            [
                Citation(
                    "Financial Crisis Inquiry Commission",
                    "https://www.govinfo.gov/content/pkg/GPO-FCIC/pdf/GPO-FCIC.pdf",
                    "GPO-FCIC.pdf",
                    US,
                )
            ],
        ),
        case(
            "euro-debt",
            "European sovereign debt crisis",
            T,
            "Euro-area governments, banks and funding markets",
            "2010-04-01",
            "2012-09-06",
            "Sovereign refinancing pressure and interconnected bank and government balance sheets.",
            "Sovereign funding pressure intensified in 2010 and spread across euro-area markets.",
            "Sovereign bond losses and collateral deterioration could transmit to bank funding.",
            "The ECB detailed Outright Monetary Transactions on 6 September 2012.",
            "There is no single sovereign bond or recovery path representative of every affected country.",
            [
                Citation(
                    "European Central Bank",
                    "https://www.ecb.europa.eu/press/pr/date/2012/html/pr120906_1.en.html",
                    "ecb-omt-2012.html",
                    PUB,
                )
            ],
        ),
        case(
            "covid",
            "COVID-19 market crash",
            T,
            "Global risk assets, US Treasury liquidity and cash funding",
            "2020-02-19",
            "2020-03-23",
            "Abrupt economic disruption and demand for cash tested market intermediation.",
            "Financial markets repriced as pandemic and shutdown risks spread in February and March 2020.",
            "Fund redemptions, margin pressure and sales of both risk assets and liquid collateral.",
            "The Fed announced rates and asset purchases on 15 March. Legislative responses followed on separate dates.",
            "Pandemic losses and subsequent recovery differ across indices and policy interventions.",
            [
                Citation(
                    "Federal Reserve Board",
                    "https://www.federalreserve.gov/newsevents/pressreleases/monetary20200315a.htm",
                    "fed-march-15-2020.html",
                    US,
                ),
                Citation(
                    "GPO Bill Status",
                    "https://raw.githubusercontent.com/usgpo/bill-status/main/samples/formatChange/future/BILLSTATUS-117hr2471.xml",
                    "BILLSTATUS-117hr2471.xml",
                    US,
                ),
            ],
        ),
        case(
            "mt-gox",
            "Mt. Gox collapse",
            C,
            "Japan, Mt. Gox customers and BTC markets",
            "2014-02-07",
            "2014-03-07",
            "Concentrated custody and operational risk.",
            "Withdrawal trouble preceded the 28 February civil rehabilitation announcement.",
            "Exchange access disruptions and custody claims were distinct from BTC market prices.",
            "Insolvency proceedings and later rehabilitation addressed creditor claims.",
            "Announcement, first distress, recoveries and the value of a particular claim have different clocks.",
            [
                Citation(
                    "Mt. Gox",
                    "https://www.mtgox.com/img/pdf/20140228-announcement_eng.pdf",
                    "20140228-announcement_eng.pdf",
                    PUB,
                )
            ],
        ),
        case(
            "crypto-2018",
            "2018 cryptocurrency bear market",
            C,
            "Global cryptoassets and token financing",
            "2018-01-07",
            "2018-12-15",
            "Speculative issuance and price appreciation across dissimilar assets.",
            "Prolonged repricing after the 2017 run-up. No unique trigger is identified.",
            "Liquidity and participation declined unevenly across venues and instruments.",
            "Regulatory actions and market restructuring varied by jurisdiction and instrument.",
            "Surviving BTC and ETH do not measure failed token cohorts.",
            [
                Citation(
                    "Bank for International Settlements",
                    "https://www.bis.org/publ/arpdf/ar2018e5.htm",
                    "bis-2018-crypto.html",
                    PUB,
                )
            ],
        ),
        case(
            "china",
            "China cryptocurrency restrictions",
            C,
            "China, crypto service providers and offshore markets",
            "2021-09-17",
            "2021-10-04",
            "Regulatory exposure and dependence on accessible trading venues.",
            "Authorities issued a 2021 notice on virtual-currency trading activity. Publication and effective status differ.",
            "Access restrictions, operational migration and changes in where activity occurred.",
            "The notice addressed trading activity and offshore services to domestic users.",
            "Do not attribute all price changes in the selected window to the notice.",
            [
                Citation(
                    "People’s Bank of China",
                    "https://www.pbc.gov.cn/en/3688110/3688172/4157443/4353814/index.html",
                    "pboc-virtual-currency-2021.html",
                    PUB,
                )
            ],
        ),
        case(
            "terra",
            "Terra, original LUNA and UST collapse",
            C,
            "Terra Classic, UST and connected crypto venues",
            "2022-05-06",
            "2022-05-20",
            "Algorithmic peg dependence on confidence, arbitrage and conversion capacity.",
            "UST deviated from its peg in May. Terra Classic published emergency software versions on May 12 and 13.",
            "Conversion and reserve pressures, collateral impairment and reduced network functionality.",
            "Publisher releases disabled staking power changes and swap functionality. Later chain/token histories require separate identities.",
            "Protocol releases verify technical actions. They do not independently establish losses, quantities or legal findings.",
            [
                Citation(
                    "Terra Classic publisher",
                    "https://github.com/terra-money/classic-core/releases/tag/v0.5.20",
                    "terra-classic-v0520.json",
                    "Publisher release factual metadata, attributed local research.",
                ),
                Citation(
                    "SEC",
                    "https://www.sec.gov/newsroom/press-releases/2024-73",
                    "sec-terra-2024.html",
                    US,
                ),
            ],
        ),
        case(
            "celsius",
            "Celsius failure",
            C,
            "Celsius customers and crypto lending markets",
            "2022-06-10",
            "2022-07-14",
            "Withdrawal obligations, collateral exposure and liquidity mismatch.",
            "Withdrawal suspension in June preceded the July bankruptcy filing.",
            "Customer liquidity restrictions and separately evidenced lending and collateral relationships.",
            "Bankruptcy and later enforcement operated on separate clocks.",
            "Withdrawal suspension alone cannot quantify insolvency or individual creditor impairment.",
            [
                Citation(
                    "FTC",
                    "https://www.ftc.gov/news-events/news/press-releases/2023/07/ftc-reaches-settlement-crypto-platform-celsius-network-charges-former-executives-duping-consumers",
                    "ftc-celsius-2023.html",
                    US,
                )
            ],
        ),
        case(
            "three-arrows",
            "Three Arrows Capital failure",
            C,
            "Crypto fund, creditors and lending platforms",
            "2022-06-13",
            "2022-07-08",
            "Leverage and concentrated positions against multiple funding counterparties.",
            "A June liquidation process followed reported creditor stress.",
            "Defaults and collateral losses can propagate across lenders.",
            "Liquidation and regulator actions require separately dated records.",
            "The MAS reprimand was a regulatory action and does not independently establish creditor loss.",
            [
                Citation(
                    "Monetary Authority of Singapore",
                    "https://www.mas.gov.sg/regulation/enforcement/enforcement-actions/2022/mas-reprimands-three-arrows-capital-pte-ltd",
                    "mas-three-arrows-2022.html",
                    PUB,
                )
            ],
        ),
        case(
            "ftx",
            "FTX collapse",
            C,
            "FTX customers, Alameda and connected venues",
            "2022-11-02",
            "2022-11-21",
            "Concentration, interconnected entities and customer custody exposure.",
            "November withdrawal stress preceded bankruptcy filings on November 11.",
            "Loss of access to custody and repricing of exchange-affiliated exposures.",
            "Bankruptcy dates differ from subsequent US criminal conviction and sentencing.",
            "A sentencing record validates legal outcomes at its own publication date and does not establish ex-ante information.",
            [
                Citation(
                    "US Department of Justice",
                    "https://www.justice.gov/opa/pr/samuel-bankman-fried-sentenced-25-years-his-orchestration-multiple-fraudulent-schemes",
                    "doj-ftx-2024.html",
                    US,
                )
            ],
        ),
        case(
            "svb",
            "Silicon Valley Bank receivership",
            C,
            "US regional banking and technology deposits, indirect exposure to stablecoins",
            "2023-03-08",
            "2023-03-16",
            "Concentrated deposits and fixed-income duration exposure.",
            "Funding pressure preceded closure and FDIC receivership on March 10.",
            "Deposit withdrawals and reserve access affected linked institutions.",
            "Authorities addressed deposit access and systemic risk under separate announcements.",
            "Bank closure, depositor outcome and equity loss are different financial events.",
            [
                Citation(
                    "FDIC",
                    "https://www.fdic.gov/news/press-releases/2023/pr23016.html",
                    "fdic-svb-2023.html",
                    US,
                )
            ],
        ),
        case(
            "usdc",
            "USDC depegging after SVB",
            C,
            "USDC, Circle, SVB and USD stablecoin markets",
            "2023-03-10",
            "2023-03-17",
            "Observed reserve access uncertainty and weekend settlement limitations.",
            "Issuer disclosure linked part of the reserve to SVB. USDC traded below its peg.",
            "Reserve access concerns and constrained redemptions affected market prices.",
            "Issuer updates addressed reserves and redemption arrangements.",
            "Market discount and permanent reserve impairment are distinct. No recovery promise is inferred.",
            [
                Citation(
                    "Circle",
                    "https://www.circle.com/blog/an-update-on-usdc-and-silicon-valley-bank",
                    "circle-svb-2023.html",
                    PUB,
                )
            ],
        ),
    )
}


@dataclass(frozen=True)
class Witness:
    source: str
    digest: str
    acquired: datetime
    origin: Literal["publisher retrieved", "attested import", "fixture"]

    def __post_init__(self):
        utc(self.acquired)
        if self.origin not in ("publisher retrieved", "attested import", "fixture") or (
            not self.source.startswith("https://")
            or len(self.digest) != 64
            or any(c not in "0123456789abcdef" for c in self.digest)
        ):
            raise ValueError("Invalid crisis source witness")


@dataclass(frozen=True)
class Milestone:
    key: str
    case: str
    day: date
    kind: Literal["operational", "legal", "policy", "investigation", "terminal"]
    description: str
    published: datetime | None
    witness: Witness
    publisher_zone: str = "UTC"

    def __post_init__(self):
        if (
            self.case not in CASES
            or not self.key
            or not self.description
            or self.day > self.witness.acquired.date()
            or self.published is not None
            and (utc(self.published) > self.witness.acquired or self.published.date() < self.day)
        ):
            raise ValueError("Invalid event identity or chronology")

    @property
    def public(self) -> datetime:
        if self.published:
            return utc(self.published)
        return datetime.combine(
            self.day + timedelta(days=1), time(), ZoneInfo(self.publisher_zone)
        ).astimezone(UTC)

    @property
    def version(self) -> str:
        return revision("phase08-milestone-v1", self)


@dataclass(frozen=True)
class Revision:
    key: str
    receipt: Witness
    milestone: Milestone | None

    def __post_init__(self):
        if self.milestone is not None and (
            self.milestone.key != self.key or self.milestone.witness != self.receipt
        ):
            raise ValueError("Revision identity conflicts with milestone provenance")


def chronology(records, cutoff: datetime, *, recorded: bool, permitted: bool):
    """Select latest received versions. Retrospective reads may examine later-acquired sources."""
    if not permitted:
        return ()
    cutoff = utc(cutoff)
    if len(records) > 100:
        raise ValueError("Crisis revision budget exceeded")
    seen = {}
    sources = {}
    revisions = sorted(records, key=lambda r: r.receipt.acquired)
    for r in revisions:
        if recorded and r.receipt.acquired > cutoff:
            continue
        scope = r.receipt.source, r.receipt.origin == "fixture"
        if r.key in sources and sources[r.key] != scope:
            raise ValueError("Conflicting crisis revision sources")
        sources[r.key] = scope
        previous = seen.get(r.key)
        if previous and previous.receipt.acquired == r.receipt.acquired and previous != r:
            raise ValueError("Conflicting same-time crisis revisions")
        seen[r.key] = r
    return tuple(
        sorted(
            (r.milestone for r in seen.values() if r.milestone and r.milestone.public <= cutoff),
            key=lambda m: (m.public, m.key),
        )
    )


RELEASES = {
    "v0.5.19": (
        "terra-staking",
        "Terra Classic publishes an emergency staking power change restriction.",
        "Disable staking power change",
    ),
    "v0.5.20": (
        "terra-swap",
        "Terra Classic publishes swap restrictions and closure of three IBC channels.",
        "make min spread to 100% to disable swap",
    ),
}
API = "https://api.github.com/repos/terra-money/classic-core/releases/tags/"
PUBLISHER = "https://github.com/terra-money/classic-core/releases/tag/"


def admit_terra_release(
    payload: bytes, tag: str, receipt_time: datetime, *, permitted: bool, direct: bool = False
) -> Revision:
    if not permitted or tag not in RELEASES or not 0 < len(payload) <= 65536:
        raise ValueError("An approved official release and a bounded payload are required")
    key, summary, check = RELEASES[tag]
    try:
        value = json.loads(payload, object_pairs_hook=_unique_json)
        published = utc(datetime.fromisoformat(value["published_at"]))
        if (
            value["html_url"] != PUBLISHER + tag
            or value["tag_name"] != tag
            or value["draft"] is not False
            or check not in value["body"]
        ):
            raise ValueError("Release identity or content does not match the approved evidence")
    except (TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise ValueError("Malformed release metadata") from exc
    witness = Witness(
        API + tag,
        sha256(payload).hexdigest(),
        utc(receipt_time),
        "publisher retrieved" if direct else "attested import",
    )
    event = Milestone(key, "terra", published.date(), "operational", summary, published, witness)
    return Revision(key, witness, event)


def _retained_milestones():
    # Receipt timestamps reflect the verified local downloads documented in Phase 08 validation.
    rows = [
        (
            "v0.5.19",
            "2022-05-12T16:55:14+00:00",
            "2026-12-12T05:54:21.126209+00:00",
            "f49b029c208f37672696cf0ef6df32a4171170e97fbb6f94b697ca4b8d18aa61",
        ),
        (
            "v0.5.20",
            "2022-05-13T07:05:59+00:00",
            "2026-12-12T05:54:21.566219+00:00",
            "5f72924333850c5856cdfab2e665935241057549cbebb04a3137fe60fae829a2",
        ),
    ]
    for tag, stamp, acquired, digest in rows:
        key, description, _ = RELEASES[tag]
        published = datetime.fromisoformat(stamp)
        witness = Witness(
            API + tag, digest, datetime.fromisoformat(acquired), "publisher retrieved"
        )
        yield Revision(
            key,
            witness,
            Milestone(
                key, "terra", published.date(), "operational", description, published, witness
            ),
        )
    source = CASES["covid"].sources[1].url
    witness = Witness(
        source,
        "ab11fb000e6ade0b654a1489353fa9687b1056a93d6ed4e69e36326781bbfbb1",
        datetime.fromisoformat("2026-12-12T05:54:01.237768+00:00"),
        "publisher retrieved",
    )
    yield Revision(
        "covid-later-appropriations",
        witness,
        Milestone(
            "covid-later-appropriations",
            "covid",
            date(2022, 3, 15),
            "policy",
            "Later fiscal context: GPO records H.R. 2471 becoming Public Law 117-103.",
            None,
            witness,
            "America/New_York",
        ),
    )


MILESTONES = tuple(_retained_milestones())
