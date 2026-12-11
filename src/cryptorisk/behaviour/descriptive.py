"""Point changes, trailing historical rank and contiguous published episodes."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from statistics import fmean

from cryptorisk.behaviour.sentiment import DAY, Reading


@dataclass(frozen=True)
class Episode:
    classification: str
    start: date
    end: date
    days: int
    low: int
    high: int
    average: float
    status: str
    available_at: datetime
    readings: tuple[Reading, ...]
    confirmed_by: Reading | None = None


def changes(readings: tuple[Reading, ...], *, cutoff: datetime) -> dict[int, int | None]:
    active = tuple(item for item in readings if item.available_at <= cutoff)
    if not active:
        return dict.fromkeys((1, 7, 30, 90))
    reference = {item.day: item.value for item in active}
    last = active[-1]
    return {
        days: last.value - reference[last.day - days * DAY]
        if last.day - days * DAY in reference
        else None
        for days in (1, 7, 30, 90)
    }


def percentile(
    readings: tuple[Reading, ...], target: Reading, cutoff: datetime
) -> tuple[float | None, int]:
    if target.available_at > cutoff:
        return None, 0
    sample = [
        item.value
        for item in readings
        if target.day - 365 * DAY <= item.day < target.day and item.available_at <= cutoff
    ]
    rank = (
        sum(value < target.value for value in sample)
        + sum(value == target.value for value in sample) / 2
    )
    return (100 * rank / len(sample) if len(sample) >= 30 else None), len(sample)


def episodes(readings: tuple[Reading, ...], cutoff: datetime) -> tuple[Episode, ...]:
    output = []
    group: list[Reading] = []

    def record(status, transition=None):
        return Episode(
            group[0].classification,
            group[0].day,
            group[-1].day,
            len(group),
            min(item.value for item in group),
            max(item.value for item in group),
            fmean(item.value for item in group),
            status,
            max(
                *(item.available_at for item in group),
                transition.available_at if transition else group[-1].available_at,
            ),
            tuple(group),
            transition,
        )

    for item in readings:
        if item.available_at > cutoff:
            continue
        if group:
            consecutive = item.day == group[-1].day + DAY
            chronological = item.historical_boundary >= group[-1].historical_boundary
            if (
                not consecutive
                or not chronological
                or item.classification != group[-1].classification
            ):
                status = (
                    "Ended"
                    if consecutive and chronological
                    else (
                        "Interrupted by missing dates"
                        if not consecutive
                        else "Interrupted by release order"
                    )
                )
                output.append(record(status, item))
                group.clear()
        group.append(item)
    if group:
        recent = (cutoff.astimezone(UTC).date() - group[-1].day).days <= 1
        output.append(record("Ongoing in available data" if recent else "Right-censored"))
    return tuple(output)
