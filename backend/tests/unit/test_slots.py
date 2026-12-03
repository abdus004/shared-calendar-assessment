from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

try:  # Support pytest from either the repository root or backend/.
    from app.services.conflicts import Interval
    from app.services.slots import next_day_alternatives, suggest
except ModuleNotFoundError:
    from backend.app.services.conflicts import Interval
    from backend.app.services.slots import next_day_alternatives, suggest


IST = ZoneInfo("Asia/Kolkata")


def interval(day, hour, minute=0, hours=1):
    start = datetime(2026, 6, day, hour, minute, tzinfo=IST)
    return Interval(start, start + timedelta(hours=hours))


def test_suggestions_preserve_duration_and_stay_within_working_hours():
    candidate = interval(2, 14, hours=2)
    now = datetime(2026, 6, 2, 9, tzinfo=IST)
    result = suggest(candidate, [], IST, now)
    assert len(result.alternatives) == 3
    assert all(item.end - item.start == timedelta(hours=2) for item in result.alternatives)
    assert all(item.start.date() == candidate.start.date() for item in result.alternatives)
    assert all(item.start.time().isoformat() >= "09:00:00" for item in result.alternatives)
    assert all(item.end.time().isoformat() <= "18:00:00" for item in result.alternatives)
    assert result.insufficient_slots is False


def test_grid_alignment_and_requested_slot_exclusion():
    candidate = interval(2, 14, 15, hours=1)
    now = datetime(2026, 6, 2, 9, tzinfo=IST)
    result = suggest(candidate, [], IST, now, grid_minutes=30)
    assert all(slot.start.minute in (0, 30) for slot in result.alternatives)
    assert all(slot.start != candidate.start for slot in result.alternatives)


def test_working_hour_boundaries_are_inclusive_when_duration_fits():
    now = datetime(2026, 6, 2, 9, tzinfo=IST)
    opening_result = suggest(interval(2, 9, 30), [], IST, now)
    closing_result = suggest(interval(2, 17, 30), [], IST, now)
    assert datetime(2026, 6, 2, 9, tzinfo=IST) in [slot.start for slot in opening_result.alternatives]
    assert datetime(2026, 6, 2, 17, tzinfo=IST) in [slot.start for slot in closing_result.alternatives]
    assert all(slot.start >= datetime(2026, 6, 2, 9, tzinfo=IST) for slot in opening_result.alternatives)
    assert all(slot.end <= datetime(2026, 6, 2, 18, tzinfo=IST) for slot in closing_result.alternatives)


def test_past_and_busy_slots_are_excluded():
    candidate = interval(2, 14)
    now = datetime(2026, 6, 2, 14, 30, tzinfo=IST)
    busy = [interval(2, 15)]
    result = suggest(candidate, busy, IST, now, max_results=20)
    assert all(slot.start >= now for slot in result.alternatives)
    assert all(not (slot.start < busy[0].end and busy[0].start < slot.end) for slot in result.alternatives)


def test_ranked_by_closeness_then_earlier_time():
    candidate = interval(2, 14)
    result = suggest(candidate, [], IST, datetime(2026, 6, 2, 9, tzinfo=IST), max_results=8)
    starts = [slot.start for slot in result.alternatives]
    assert starts == sorted(starts, key=lambda start: (abs((start - candidate.start).total_seconds()), start))
    assert len(starts) == 3
    assert starts == [datetime(2026, 6, 2, 13, 30, tzinfo=IST),
                      datetime(2026, 6, 2, 14, 30, tzinfo=IST),
                      datetime(2026, 6, 2, 13, tzinfo=IST)]


def test_fewer_than_two_same_day_alternatives_sets_flag():
    candidate = interval(2, 17, hours=1)
    busy = [interval(2, 9, hours=8)]
    result = suggest(candidate, busy, IST, datetime(2026, 6, 2, 9, tzinfo=IST))
    assert result.alternatives == []
    assert result.insufficient_slots is True


def test_naive_now_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        suggest(interval(2, 14), [], IST, datetime(2026, 6, 2, 9))


def test_next_day_search_returns_first_day_with_two_free_slots():
    candidate = interval(2, 14)
    # The following day is entirely busy; the second following day is available.
    busy = [interval(3, 9, hours=9)]
    choices = next_day_alternatives(candidate, busy, IST, datetime(2026, 6, 2, 15, tzinfo=IST))
    assert len(choices) >= 2
    assert all(choice.start.date().isoformat() == "2026-06-04" for choice in choices)
    assert all(choice.end - choice.start == timedelta(hours=1) for choice in choices)


def test_next_day_search_honours_seven_day_window():
    candidate = interval(2, 14)
    busy = [interval(day, 9, hours=9) for day in range(3, 10)]
    choices = next_day_alternatives(candidate, busy, IST, datetime(2026, 6, 2, 15, tzinfo=IST))
    assert choices == []