"""Timezone-aware interval and event conflict helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone, tzinfo
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo


def _zone(value: str | tzinfo) -> tzinfo:
    return ZoneInfo(value) if isinstance(value, str) else value


def _aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _instant(value: datetime) -> datetime:
    """Normalize to UTC because same-zone DST fold comparisons are wall-clock based."""
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class Interval:
    """A half-open interval on the timeline, optionally tied to an event."""

    start: datetime
    end: datetime
    event_id: str | None = None
    event: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        _aware(self.start, "start")
        _aware(self.end, "end")
        if _instant(self.end) <= _instant(self.start):
            raise ValueError("end must be after start")


def overlaps(a: Interval, b: Interval) -> bool:
    """Return whether two half-open intervals strictly overlap."""
    return _instant(a.start) < _instant(b.end) and _instant(b.start) < _instant(a.end)


def _parse_timed(value: Any, fallback_zone: tzinfo) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("timed event start/end must be ISO datetimes")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=fallback_zone)
    return parsed


def _parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError("all-day event start/end must be ISO dates")


def busy_from_events(
    events: Iterable[Mapping[str, Any]], calendar_tz: str | tzinfo
) -> list[Interval]:
    """Convert Google Calendar event objects to busy intervals.

    Cancelled and transparent events are ignored. All-day event end dates follow Google's
    exclusive end-date convention and are interpreted in the calendar timezone.
    """
    calendar_zone = _zone(calendar_tz)
    busy: list[Interval] = []
    for event in events:
        if event.get("status") == "cancelled":
            continue
        if event.get("transparency") == "transparent":
            continue
        start_data = event.get("start") or {}
        end_data = event.get("end") or {}
        event_id = event.get("id")
        if "date" in start_data or "date" in end_data:
            if "date" not in start_data or "date" not in end_data:
                raise ValueError("all-day events must have date for both start and end")
            start = datetime.combine(_parse_date(start_data["date"]), time.min, calendar_zone)
            end = datetime.combine(_parse_date(end_data["date"]), time.min, calendar_zone)
        else:
            start_zone = ZoneInfo(start_data["timeZone"]) if start_data.get("timeZone") else calendar_zone
            end_zone = ZoneInfo(end_data["timeZone"]) if end_data.get("timeZone") else calendar_zone
            start = _parse_timed(start_data.get("dateTime"), start_zone)
            end = _parse_timed(end_data.get("dateTime"), end_zone)
        busy.append(Interval(start, end, event_id=str(event_id) if event_id is not None else None, event=event))
    return busy


def find_conflicts(
    candidate: Interval,
    busy: Iterable[Interval],
    exclude_event_id: str | None = None,
) -> list[Interval]:
    """Return busy intervals overlapping candidate, excluding an edited event."""
    return [
        item
        for item in busy
        if item.event_id != exclude_event_id and overlaps(candidate, item)
    ]
