"""Official emergency protocol publication metadata, scoped to vetted Phase 08 events."""

from dataclasses import dataclass
from datetime import datetime

from cryptorisk.crisis.catalogue import API, admit_terra_release
from cryptorisk.predictive.events import Event

TERRA_SCOPE = "Terra Classic published intervention metadata · attributed local research"


@dataclass(frozen=True)
class TerraPublication:
    series: str
    receipt: datetime
    events: tuple[Event, ...]


def admit(body, tag, stamp):
    milestone = admit_terra_release(body, tag, stamp, permitted=True, direct=True).milestone
    return TerraPublication(
        tag,
        stamp,
        (
            Event(
                milestone.key,
                milestone.case,
                "protocol intervention",
                milestone.public,
                milestone.witness.acquired,
                "publisher-reported UTC instant",
                API + tag,
                milestone.version,
                milestone.witness.digest,
                milestone.description,
            ),
        ),
    )
