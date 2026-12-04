from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

try:  # Support pytest from either the repository root or backend/.
    from app.services.conflicts import Interval, busy_from_events, find_conflicts, overlaps
except ModuleNotFoundError:
    from backend.app.services.conflicts import Interval, busy_from_events, find_conflicts, overlaps


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


def test_interval_requires_aware_datetimes_and_positive_duration():
    with pytest.raises(ValueError, match="timezone-aware"):
        Interval(datetime(2026, 1, 1, 9), datetime(2026, 1, 1, 10, tzinfo=UTC))
    with pytest.raises(ValueError, match="after"):
        Interval(datetime(2026, 1, 1, 10, tzinfo=UTC), datetime(2026, 1, 1, 10, tzinfo=UTC))
    with pytest.raises(ValueError, match="after"):
        Interval(datetime(2026, 1, 1, 11, tzinfo=UTC), datetime(2026, 1, 1, 10, tzinfo=UTC))
    assert Interval(datetime(2026, 1, 1, 9, tzinfo=IST), datetime(2026, 1, 1, 10, tzinfo=IST))


@pytest.mark.parametrize(
    ("start_a", "end_a", "start_b", "end_b", "expected"),
    [
        (9, 10, 10, 11, False),  # adjacent
        (9, 11, 10, 12, True),  # partial overlap
        (9, 12, 10, 11, True),  # containment
        (9, 10, 9, 10, True),  # identical
    ],
)
def test_strict_overlap(start_a, end_a, start_b, end_b, expected):
    day = datetime(2026, 3, 1, tzinfo=UTC)
    a = Interval(day.replace(hour=start_a), day.replace(hour=end_a))
    b = Interval(day.replace(hour=start_b), day.replace(hour=end_b))
    assert overlaps(a, b) is expected


def test_same_instant_in_utc_and_ist_overlaps():
    candidate = Interval(datetime(2026, 5, 1, 14, tzinfo=IST), datetime(2026, 5, 1, 15, tzinfo=IST))
    busy = Interval(datetime(2026, 5, 1, 8, 30, tzinfo=UTC), datetime(2026, 5, 1, 9, 30, tzinfo=UTC))
    assert overlaps(candidate, busy)


def test_dst_zone_offsets_are_respected():
    eastern = ZoneInfo("America/New_York")
    before_spring_jump = Interval(datetime(2026, 3, 8, 1, 30, tzinfo=eastern), datetime(2026, 3, 8, 3, 30, tzinfo=eastern))
    overlapping_utc = Interval(datetime(2026, 3, 8, 6, 45, tzinfo=UTC), datetime(2026, 3, 8, 7, 15, tzinfo=UTC))
    assert overlaps(before_spring_jump, overlapping_utc)


def test_dst_fall_back_fold_uses_instants_for_interval_order():
    eastern = ZoneInfo("America/New_York")
    first_115 = datetime(2026, 11, 1, 1, 15, tzinfo=eastern, fold=0)
    second_115 = datetime(2026, 11, 1, 1, 15, tzinfo=eastern, fold=1)
    first_130 = datetime(2026, 11, 1, 1, 30, tzinfo=eastern, fold=0)
    interval = Interval(first_130, second_115)
    assert interval.end.astimezone(UTC) - interval.start.astimezone(UTC) == timedelta(minutes=45)
    assert overlaps(interval, Interval(first_115, second_115))


def test_busy_events_drop_cancelled_and_convert_timed_instants():
    events = [
        {"id": "timed", "start": {"dateTime": "2026-05-01T08:30:00Z"}, "end": {"dateTime": "2026-05-01T09:30:00Z"}},
        {"id": "cancelled", "status": "cancelled", "start": {"dateTime": "2026-05-01T14:00:00+05:30"}, "end": {"dateTime": "2026-05-01T15:00:00+05:30"}},
    ]
    busy = busy_from_events(events, "Asia/Kolkata")
    assert len(busy) == 1
    assert busy[0].start.astimezone(IST) == datetime(2026, 5, 1, 14, 0, tzinfo=IST)
    assert busy[0].event_id == "timed"


def test_transparent_events_do_not_block_availability():
    events = [
        {"id": "busy", "start": {"dateTime": "2026-05-01T14:00:00+05:30"}, "end": {"dateTime": "2026-05-01T15:00:00+05:30"}},
        {"id": "free", "transparency": "transparent", "start": {"dateTime": "2026-05-01T14:00:00+05:30"}, "end": {"dateTime": "2026-05-01T15:00:00+05:30"}},
    ]
    busy = busy_from_events(events, "Asia/Kolkata")
    assert [interval.event_id for interval in busy] == ["busy"]


def test_timed_event_with_timezone_name_converts_naive_local_values():
    busy = busy_from_events([
        {"id": "local", "start": {"dateTime": "2026-05-01T14:00:00", "timeZone": "Asia/Kolkata"},
         "end": {"dateTime": "2026-05-01T15:00:00", "timeZone": "Asia/Kolkata"}},
    ], "UTC")
    assert busy[0].start.astimezone(UTC) == datetime(2026, 5, 1, 8, 30, tzinfo=UTC)


def test_all_day_events_use_calendar_midnight_and_exclusive_end():
    busy = busy_from_events([
        {"id": "single", "start": {"date": "2026-05-01"}, "end": {"date": "2026-05-02"}},
        {"id": "multi", "start": {"date": "2026-05-03"}, "end": {"date": "2026-05-06"}},
    ], IST)
    assert busy[0].start == datetime(2026, 5, 1, 0, tzinfo=IST)
    assert busy[0].end == datetime(2026, 5, 2, 0, tzinfo=IST)
    assert busy[1].end == datetime(2026, 5, 6, 0, tzinfo=IST)
    just_after_boundary = Interval(datetime(2026, 5, 2, 0, tzinfo=IST), datetime(2026, 5, 2, 1, tzinfo=IST))
    assert not overlaps(busy[0], just_after_boundary)
    covered_day = Interval(datetime(2026, 5, 5, 9, tzinfo=IST), datetime(2026, 5, 5, 10, tzinfo=IST))
    assert overlaps(busy[1], covered_day)


@pytest.mark.parametrize(
    ("start_date", "end_date", "expected_elapsed_hours"),
    [
        ("2026-03-08", "2026-03-09", 23),  # Spring-forward calendar day.
        ("2026-11-01", "2026-11-02", 25),  # Fall-back calendar day.
    ],
)
def test_all_day_event_spans_local_midnights_across_dst(
    start_date: str, end_date: str, expected_elapsed_hours: int
) -> None:
    eastern = ZoneInfo("America/New_York")
    (all_day,) = busy_from_events(
        [{"id": "dst-all-day", "start": {"date": start_date}, "end": {"date": end_date}}],
        eastern,
    )

    assert all_day.start == datetime.fromisoformat(f"{start_date}T00:00:00").replace(tzinfo=eastern)
    assert all_day.end == datetime.fromisoformat(f"{end_date}T00:00:00").replace(tzinfo=eastern)
    assert all_day.end.astimezone(UTC) - all_day.start.astimezone(UTC) == timedelta(
        hours=expected_elapsed_hours
    )
    following_day = Interval(all_day.end, all_day.end + timedelta(hours=1))
    assert not overlaps(all_day, following_day)


def test_utc_previous_day_instant_maps_to_calendar_local_day():
    busy = busy_from_events([
        {"id": "late-utc", "start": {"dateTime": "2026-04-30T23:00:00Z"},
         "end": {"dateTime": "2026-05-01T00:00:00Z"}},
    ], IST)
    local_candidate = Interval(datetime(2026, 5, 1, 4, 30, tzinfo=IST), datetime(2026, 5, 1, 5, tzinfo=IST))
    assert overlaps(busy[0], local_candidate)


def test_find_conflicts_excludes_event_being_edited():
    candidate = Interval(datetime(2026, 5, 1, 14, tzinfo=IST), datetime(2026, 5, 1, 15, tzinfo=IST))
    own = Interval(candidate.start, candidate.end, event_id="own")
    other = Interval(candidate.start, candidate.end, event_id="other")
    assert find_conflicts(candidate, [own, other], exclude_event_id="own") == [other]
    assert find_conflicts(candidate, [own, other]) == [own, other]
