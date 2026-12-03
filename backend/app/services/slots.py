"""Pure alternative-slot generation using calendar-local working hours."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Iterable, Iterator
from zoneinfo import ZoneInfo

from .conflicts import Interval, overlaps


@dataclass(frozen=True, slots=True)
class SlotSuggestions:
    alternatives: list[Interval]
    insufficient_slots: bool

    def __iter__(self) -> Iterator[list[Interval] | bool]:
        """Allow ``alternatives, insufficient = suggest(...)`` unpacking."""
        yield self.alternatives
        yield self.insufficient_slots


def _zone(value: str | tzinfo) -> tzinfo:
    return ZoneInfo(value) if isinstance(value, str) else value


def _as_time(value: time | str) -> time:
    if isinstance(value, time):
        return value.replace(tzinfo=None)
    return time.fromisoformat(value)


def _local_candidates(
    day: date,
    duration: timedelta,
    zone: tzinfo,
    busy: list[Interval],
    now: datetime,
    requested: Interval,
    work_start: time,
    work_end: time,
    grid_minutes: int,
    max_results: int,
    rank_around: datetime,
) -> list[Interval]:
    if grid_minutes <= 0:
        raise ValueError("grid_minutes must be positive")
    opening = datetime.combine(day, work_start, zone)
    closing = datetime.combine(day, work_end, zone)
    if closing <= opening or duration <= timedelta(0):
        return []
    closing_instant = closing.astimezone(timezone.utc)
    if opening.astimezone(timezone.utc) + duration > closing_instant:
        return []
    now_instant = now.astimezone(timezone.utc)
    requested_start = requested.start.astimezone(timezone.utc)
    requested_end = requested.end.astimezone(timezone.utc)
    rank_instant = rank_around.astimezone(timezone.utc)
    # Align to the grid from local midnight, not from the working-hours opening.
    midnight = datetime.combine(day, time.min, zone)
    step = timedelta(minutes=grid_minutes)
    minutes_from_midnight = (opening - midnight).total_seconds() / 60
    first_tick = int((minutes_from_midnight + grid_minutes - 1e-9) // grid_minutes)
    cursor = midnight + first_tick * step
    results: list[Interval] = []
    while cursor.astimezone(timezone.utc) + duration <= closing_instant:
        end = (cursor.astimezone(timezone.utc) + duration).astimezone(zone)
        slot = Interval(cursor, end)
        start_instant = slot.start.astimezone(timezone.utc)
        end_instant = slot.end.astimezone(timezone.utc)
        if start_instant >= now_instant and not (
            start_instant == requested_start and end_instant == requested_end
        ):
            if not any(overlaps(slot, item) for item in busy):
                results.append(slot)
        cursor += step
    results.sort(key=lambda slot: (
        abs((slot.start.astimezone(timezone.utc) - rank_instant).total_seconds()),
        slot.start.astimezone(timezone.utc),
    ))
    return results[:max_results]


def suggest(
    candidate: Interval,
    busy: Iterable[Interval],
    calendar_tz: str | tzinfo,
    now: datetime,
    work_start: time | str = "09:00",
    work_end: time | str = "18:00",
    grid_minutes: int = 30,
    max_results: int = 3,
) -> SlotSuggestions:
    """Suggest free same-day slots, ranked by distance then earlier start.

    The requested duration is preserved. ``insufficient_slots`` follows the API
    contract: it is true when fewer than two same-day alternatives are available.
    ``next_day_alternatives`` can then provide the first later day with two slots.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if max_results < 0:
        raise ValueError("max_results must be non-negative")
    zone = _zone(calendar_tz)
    local_candidate = candidate.start.astimezone(zone)
    duration = candidate.end.astimezone(timezone.utc) - candidate.start.astimezone(timezone.utc)
    local_now = now.astimezone(zone)
    limit = min(max_results, 3)
    choices = _local_candidates(
        local_candidate.date(), duration, zone, list(busy), local_now, candidate,
        _as_time(work_start), _as_time(work_end), grid_minutes, limit,
        local_candidate,
    )
    return SlotSuggestions(choices, len(choices) < 2)


def next_day_alternatives(
    candidate: Interval,
    busy: Iterable[Interval],
    calendar_tz: str | tzinfo,
    now: datetime,
    work_start: time | str = "09:00",
    work_end: time | str = "18:00",
    grid_minutes: int = 30,
    max_results: int = 3,
    days: int = 7,
) -> list[Interval]:
    """Return slots from the first of the next seven dates with at least two free.

    The requested local date is excluded; search covers the following seven
    calendar dates, including weekends unless the caller filters them upstream.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if days < 1:
        return []
    zone = _zone(calendar_tz)
    local_candidate = candidate.start.astimezone(zone)
    local_now = now.astimezone(zone)
    duration = candidate.end.astimezone(timezone.utc) - candidate.start.astimezone(timezone.utc)
    busy_items = list(busy)
    for offset in range(1, days + 1):
        day = local_candidate.date() + timedelta(days=offset)
        choices = _local_candidates(
            day, duration, zone, busy_items, local_now, candidate,
            _as_time(work_start), _as_time(work_end), grid_minutes,
            min(max_results, 3), local_candidate,
        )
        if len(choices) >= 2:
            return choices
    return []
