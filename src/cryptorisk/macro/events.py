"""Bounded primary-source legislative lifecycle records and verification metadata."""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from hashlib import sha256
from xml.etree import ElementTree

from cryptorisk.macro.contracts import Receipt, dated_boundary
from cryptorisk.macro.sources import MAX_BYTES, _date
from cryptorisk.onchain.contracts import revision, utc

GPO = "Government Publishing Office"
GPO_RIGHTS = "US Government legislative metadata · attributed local research"
ROOT = "https://raw.githubusercontent.com/usgpo/bill-status/main/samples"


class Status(StrEnum):
    RUMOUR = "Rumour"
    PROPOSAL = "Proposal"
    CONSULTATION = "Consultation"
    ANNOUNCEMENT = "Announcement"
    APPROVAL = "Approval"
    ENACTMENT = "Enactment"
    IMPLEMENTATION = "Implementation"
    POSTPONEMENT = "Postponement"
    REPEAL = "Repeal"
    CORRECTION = "Correction"


@dataclass(frozen=True)
class BillSource:
    congress: int
    number: int
    folder: str
    category: str
    channels: tuple[str, ...]
    uncertainties: str

    @property
    def key(self):
        return f"{self.congress}-hr-{self.number}"

    @property
    def filename(self):
        return f"BILLSTATUS-{self.congress}hr{self.number}.xml"

    @property
    def url(self):
        return f"{ROOT}/{self.folder}/{self.filename}"


BILLS = {
    bill.key: bill
    for bill in (
        BillSource(
            117,
            5376,
            "formatChange/future",
            "Fiscal policy and taxation",
            ("Fiscal demand", "Taxation", "Energy investment"),
            "The bill was later amended. The introductory action does not establish the original scope of the enacted text.",
        ),
        BillSource(
            116,
            3055,
            "actions-committees",
            "Government funding",
            ("Fiscal demand", "Public financing"),
            "Dates identify legislative actions. No individual spending provision or effective date is inferred.",
        ),
        BillSource(
            114,
            5278,
            "amendment-votes",
            "Sovereign debt and oversight",
            ("Fiscal adjustment", "Credit and borrowing"),
            "This official format example is not a complete legal or current status record.",
        ),
    )
}


@dataclass(frozen=True)
class Event:
    root: str
    status: Status
    title: str
    summary: str
    country: str
    authority: str
    category: str
    action_day: date
    announced_at: datetime | None
    effective: date | None
    receipt: Receipt
    verified: bool
    channels: tuple[str, ...]
    uncertainties: str
    timezone: str = "America/New_York"

    def __post_init__(self):
        if (
            not all(
                (self.root, self.title, self.summary, self.country, self.authority, self.category)
            )
            or len(self.title) > 512
            or len(self.summary) > 512
            or not isinstance(self.status, Status)
            or self.action_day > self.receipt.acquired.date()
            or self.announced_at is not None
            and utc(self.announced_at) > self.receipt.acquired
            or self.effective is not None
            and self.effective < self.action_day
            or self.verified
            and self.status == Status.RUMOUR
        ):
            raise ValueError("Invalid event identity, date or public action status")

    @property
    def public_boundary(self):
        return (
            utc(self.announced_at)
            if self.announced_at
            else dated_boundary(self.action_day, self.timezone)
        )

    @property
    def identity(self):
        return revision("legislative-action-v1", self.root, self.status, self.action_day)

    @property
    def version(self):
        return revision(
            self.identity, self.title, self.summary, self.announced_at, self.effective, self.receipt
        )


def _classify(action: str):
    if re.fullmatch(r"Introduced in (House|Senate)\.?", action):
        return Status.PROPOSAL
    if re.fullmatch(r"Became Public Law No: [0-9]+-[0-9]+\.", action):
        return Status.ENACTMENT
    if action == "Signed by President.":
        return Status.APPROVAL
    if action == "Presented to President.":
        return Status.ANNOUNCEMENT
    return None


def read_bill(
    body: bytes,
    key: str,
    acquired: datetime,
    *,
    permitted: bool,
    filename: str | None = None,
    attested=False,
) -> tuple[Event, ...]:
    if not permitted or key not in BILLS or not 0 < len(body) <= MAX_BYTES:
        raise ValueError("Legislative source permission or resource limit")
    entry = BILLS[key]
    if filename is not None and (filename != entry.filename or not attested):
        raise ValueError("A matching attested official GPO XML filename is required")
    text = body.decode("utf-8-sig")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("DTD and XML entities are disabled")
    try:
        document = ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        raise ValueError("Malformed legislative XML") from exc
    bill = document.find("bill")
    if (
        document.tag != "billStatus"
        or bill is None
        or bill.findtext("congress") != str(entry.congress)
        or (bill.findtext("number") or bill.findtext("billNumber")) != str(entry.number)
        or (bill.findtext("type") or bill.findtext("billType") or "").upper() != "HR"
    ):
        raise ValueError("GPO bill identity does not match")
    title = bill.findtext("title", "").strip()
    receipt = Receipt(
        utc(acquired),
        entry.url,
        sha256(body).hexdigest(),
        "imported" if filename else "direct",
        GPO_RIGHTS,
        attested,
    )
    records = []
    actions = bill.findall("actions/item")
    if not 0 < len(actions) <= 2000:
        raise ValueError("Legislative action bounds exceeded")
    for step in actions:
        detail = step.findtext("text", "").strip()
        state = _classify(detail)
        if state is None:
            continue
        day = _date(step.findtext("actionDate"))
        if state == Status.PROPOSAL and day != _date(bill.findtext("introducedDate")):
            raise ValueError("Bill introduction does not match the reported action date")
        records.append(
            Event(
                key,
                state,
                title,
                detail,
                "United States",
                GPO,
                entry.category,
                day,
                None,
                None,
                receipt,
                True,
                entry.channels,
                entry.uncertainties,
            )
        )
    return event_view(records, receipt.acquired, permitted=True)


def event_view(records, cutoff: datetime, *, permitted: bool):
    if not permitted:
        return ()
    cutoff = utc(cutoff)
    grouped = defaultdict(list)
    eligible = tuple(e for e in records if e.receipt.acquired <= cutoff)
    if len(eligible) > 2400 or len({e.receipt.origin == "fixture" for e in eligible}) > 1:
        raise ValueError("Event budget or observation scope exceeded")
    for e in eligible:
        grouped[e.identity].append(e)
    result = []
    for rows in grouped.values():
        if len({(e.receipt.source, e.receipt.rights) for e in rows}) > 1:
            raise ValueError("Incompatible event revisions")
        dates = {e.receipt.acquired for e in rows}
        for stamp in dates:
            duplicates = {e.version for e in rows if e.receipt.acquired == stamp}
            if len(duplicates) > 1:
                raise ValueError("Conflicting same-time event actions")
        result.append(max(rows, key=lambda e: e.receipt.acquired))
    return tuple(sorted(result, key=lambda e: (e.action_day, e.root, e.status)))


def events_from_service(service, key, *, permitted):
    if key not in BILLS:
        return None, "Unapproved legislative scope."
    spec = BILLS[key]
    return service.fetch(
        GPO,
        key,
        spec.url,
        lambda payload, stamp: read_bill(payload, key, stamp, permitted=True),
        permitted=permitted,
    )
