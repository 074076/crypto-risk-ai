"""Classify publisher metadata while retaining its exact clock and original link."""

import re
from datetime import UTC
from email.utils import parsedate_to_datetime
from hashlib import sha256
from xml.etree import ElementTree

BOARD_FEED = "https://www.federalreserve.gov/feeds/press_monetary.xml"
BLS_FEED = "https://www.bls.gov/feed/bls_latest.rss"
FED_SCOPE = "Federal Reserve Board monetary release metadata"
BLS_SCOPE = "Bureau of Labor Statistics latest indicator bulletin metadata"
BOARD_LINK = re.compile(
    r"https://www\.federalreserve\.gov/newsevents/pressreleases/monetary(\d{8}[a-z])\.htm"
)
RSS_LIMIT = 500_000


def metadata(raw, received, source):
    from .store import Observation

    if len(raw) > RSS_LIMIT or b"<!" in raw.replace(b"<![CDATA[", b""):
        raise ValueError("Unexpected RSS directives or size")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise ValueError("Invalid publisher XML") from exc
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise ValueError("Unrecognized publisher feed")
    board = source == "fed-monetary"
    items = channel.findall("item")
    if (
        not items
        or len(items) > 100
        or not board
        and (
            channel.findtext("title") != "Major Economic Indicators Latest Numbers"
            or len(items) != 1
        )
    ):
        raise ValueError("Unexpected publisher item scope")
    digest = sha256(raw).hexdigest()
    observations = []
    seen = set()
    for item in items:
        text = (item.findtext("title") or "").strip()
        when = parsedate_to_datetime(item.findtext("pubDate") or "")
        if when.utcoffset() is None or when > received:
            raise ValueError("Missing zone or future-dated publisher item")
        when = when.astimezone(UTC)
        if board:
            url = item.findtext("link")
            match = BOARD_LINK.fullmatch(url or "")
            if (
                not match
                or url != item.findtext("guid")
                or item.findtext("category") != "Monetary Policy"
            ):
                raise ValueError("Unexpected Federal Reserve item identity")
            event_id = "fed:" + match[1]
            decision = text == "Federal Reserve issues FOMC statement"
            kind = "Central bank decision" if decision else "Monetary publication"
            description = (
                "Federal Reserve Board FOMC statement"
                if decision
                else "Federal Reserve Board monetary-policy publication"
            )
            instrument = "U.S. monetary policy"
        else:
            event_id = "bls:" + when.isoformat()
            url = BLS_FEED
            kind = "Economic indicator bulletin"
            description = "U.S. Bureau of Labor Statistics latest-indicator bulletin"
            instrument = "U.S. economic indicators"
        if event_id in seen:
            raise ValueError("Repeated publisher identity inside one response")
        seen.add(event_id)
        revision = sha256(f"{event_id}|{when.isoformat()}|{text}".encode()).hexdigest()
        observations.append(
            Observation(
                event_id,
                instrument,
                kind,
                when,
                when,
                "publisher RSS timestamp",
                received,
                revision,
                digest,
                url,
                None,
                description,
            )
        )
    return tuple(observations)
