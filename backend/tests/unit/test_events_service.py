from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import mongomock
import pytest
from pydantic import ValidationError
from pymongo.collection import Collection

from app.config import Settings
from app.services.calendar_gateway import CalendarEventNotFoundError, CalendarProviderUnavailableError
from app.services.conflicts import Interval, busy_from_events, find_conflicts
from app.services.events import (
    CalendarConflictDetected,
    CalendarLockBusy,
    CalendarLockLost,
    CalendarLockReleaseFailed,
)
from app.services.events import AllDayEventNotEditable, CalendarEventService, CreateEventRequest, UpdateEventRequest

NOW = datetime(2026, 1, 5, 10, tzinfo=UTC)
USER = {"_id": "session-user", "email": "alice@example.test", "access_role": "writer"}
START = datetime(2026, 1, 5, 11, tzinfo=UTC)
END = datetime(2026, 1, 5, 12, tzinfo=UTC)


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, Any]] = []
        self.busy_events: list[dict[str, Any]] = []
        self.create_delay = 0.0
        self.create_started: asyncio.Event | None = None
        self.create_error: Exception | None = None
        self.on_list: Any = None
        self.event = {
            "id": "event1",
            "summary": "Existing",
            "start": {"dateTime": START.isoformat(), "timeZone": "UTC"},
            "end": {"dateTime": END.isoformat(), "timeZone": "UTC"},
            "creator": {"email": "alice@example.test"},
            "status": "confirmed",
        }

    async def list_events(self, user_id: Any, start: datetime, end: datetime) -> list[dict[str, Any]]:
        self.calls.append(("list", user_id, (start, end)))
        if self.on_list is not None:
            self.on_list()
        return [dict(event) for event in self.busy_events]

    async def get_event(self, user_id: Any, event_id: str) -> dict[str, Any]:
        self.calls.append(("get", user_id, event_id))
        if event_id != self.event["id"]:
            raise CalendarEventNotFoundError("calendar_event_not_found")
        return dict(self.event)

    async def create_event(self, user_id: Any, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create", user_id, body))
        if self.create_started is not None:
            self.create_started.set()
        if self.create_delay:
            await asyncio.sleep(self.create_delay)
        if self.create_error is not None:
            raise self.create_error
        created = {
            "id": "created1",
            "summary": body["summary"],
            "description": body.get("description"),
            "start": body["start"],
            "end": body["end"],
            "extendedProperties": body.get("extendedProperties"),
            "status": "confirmed",
        }
        self.busy_events.append(created)
        return created

    async def update_event(self, user_id: Any, event_id: str, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("update", user_id, (event_id, body)))
        self.event.update({"summary": body.get("summary", self.event["summary"])})
        if "start" in body:
            self.event["start"] = body["start"]
            self.event["end"] = body["end"]
        self.event["extendedProperties"] = body.get("extendedProperties")
        return dict(self.event)

    async def delete_event(self, user_id: Any, event_id: str) -> None:
        self.calls.append(("delete", user_id, event_id))


def service(gateway: FakeGateway, *, now_fn: Any = lambda: NOW) -> CalendarEventService:
    lock_client = mongomock.MongoClient(tz_aware=True)
    return CalendarEventService(
        gateway,
        Settings(_env_file=None, calendar_tz="Asia/Kolkata", shared_calendar_id="shared@example.test"),
        now_fn=now_fn,
        locks_collection=lock_client.db.locks,
        conflict_logs=lock_client.db.conflict_logs,
        event_meta=lock_client.db.event_meta,
    )


def make_service(
    gateway: FakeGateway,
    lock_collection: Collection,
    *,
    now_fn: Any = lambda: NOW,
    conflict_logs: Collection | None = None,
    event_meta: Collection | None = None,
    **kwargs: Any,
) -> CalendarEventService:
    return CalendarEventService(
        gateway,
        Settings(_env_file=None, calendar_tz="Asia/Kolkata", shared_calendar_id="shared@example.test"),
        now_fn=now_fn,
        locks_collection=lock_collection,
        conflict_logs=conflict_logs,
        event_meta=event_meta,
        **kwargs,
    )


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_create_serializes_timed_event_and_uses_session_user() -> None:
    gateway = FakeGateway()
    request = CreateEventRequest(
        title="  Planning  ",
        description="Discuss schedule",
        start=datetime(2026, 1, 5, 13, tzinfo=UTC),
        end=datetime(2026, 1, 5, 14, tzinfo=UTC),
        time_zone="Asia/Kolkata",
    )
    created = run(service(gateway).create_event(USER, request))

    assert created["id"] == "created1"
    assert created["title"] == "Planning"
    operation, user_id, body = gateway.calls[-1]
    assert operation == "create" and user_id == USER["_id"]
    assert body["start"]["timeZone"] == "Asia/Kolkata"
    assert body["end"]["timeZone"] == "Asia/Kolkata"
    assert body["extendedProperties"]["private"]["created_by"] == USER["email"]


def test_read_only_user_cannot_create_update_or_delete() -> None:
    gateway = FakeGateway()
    service_under_test = service(gateway)
    reader = {**USER, "access_role": "reader"}
    request = CreateEventRequest(title="Plan", start=START, end=END, time_zone="UTC")

    with pytest.raises(PermissionError, match="calendar_write_forbidden"):
        run(service_under_test.create_event(reader, request))
    with pytest.raises(PermissionError, match="calendar_write_forbidden"):
        run(service_under_test.update_event(reader, "event1", UpdateEventRequest(title="Changed")))
    with pytest.raises(PermissionError, match="calendar_write_forbidden"):
        run(service_under_test.delete_event(reader, "event1"))
    assert gateway.calls == []


def test_update_only_changes_allowed_fields_and_preserves_event_identity() -> None:
    gateway = FakeGateway()
    request = UpdateEventRequest(title="Updated", description=None)
    updated = run(service(gateway).update_event(USER, "event1", request))

    assert updated["title"] == "Updated"
    operation, user_id, (event_id, body) = gateway.calls[-1]
    assert operation == "update" and user_id == USER["_id"]
    assert event_id == "event1"
    assert body["summary"] == "Updated"
    assert body["description"] == ""
    assert body["extendedProperties"]["private"]["updated_by"] == USER["email"]
    assert "id" not in body and "creator" not in body and "calendarId" not in body


def test_update_preserves_existing_time_when_only_title_changes() -> None:
    gateway = FakeGateway()
    run(service(gateway).update_event(USER, "event1", UpdateEventRequest(title="Changed")))
    body = gateway.calls[-1][2][1]
    assert "start" not in body and "end" not in body


def test_update_all_day_event_is_rejected_but_delete_is_allowed() -> None:
    gateway = FakeGateway()
    gateway.event["start"] = {"date": "2026-01-05"}
    gateway.event["end"] = {"date": "2026-01-06"}
    service_under_test = service(gateway)
    with pytest.raises(AllDayEventNotEditable, match="all_day_not_editable"):
        run(service_under_test.update_event(USER, "event1", UpdateEventRequest(title="Changed")))
    run(service_under_test.delete_event(USER, "event1"))
    assert gateway.calls[-1][0] == "delete"


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "", "start": START, "end": END, "time_zone": "UTC"},
        {"title": "Plan", "start": datetime(2026, 1, 5, 11), "end": END, "time_zone": "UTC"},
        {"title": "Plan", "start": END, "end": START, "time_zone": "UTC"},
        {"title": "Plan", "start": START, "end": END, "time_zone": "Mars/Olympus"},
        {"title": "Plan", "start": START, "end": END, "time_zone": "UTC", "calendar_id": "attacker"},
    ],
)
def test_create_validation_rejects_malformed_or_untrusted_fields(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CreateEventRequest.model_validate(payload)


def test_update_validation_requires_fields_and_rejects_naive_time() -> None:
    with pytest.raises(ValidationError):
        UpdateEventRequest()
    with pytest.raises(ValidationError):
        UpdateEventRequest(start=datetime(2026, 1, 5, 13))
    with pytest.raises(ValidationError):
        UpdateEventRequest(title=None)
    with pytest.raises(ValidationError):
        UpdateEventRequest(time_zone=None)


def event_interval(
    event_id: str,
    start: datetime,
    end: datetime,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "id": event_id,
        "summary": event_id,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        **extra,
    }


def new_request(start: datetime = START, end: datetime = END) -> CreateEventRequest:
    return CreateEventRequest(title="Candidate", start=start, end=end, time_zone="Asia/Kolkata")


def test_overlapping_event_blocks_create_and_records_conflict() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.busy_events = [event_interval("busy1", START + timedelta(minutes=15), END + timedelta(minutes=15))]
    service_under_test = make_service(
        gateway,
        client.db.locks,
        conflict_logs=client.db.conflict_logs,
        event_meta=client.db.event_meta,
    )

    with pytest.raises(CalendarConflictDetected) as conflict:
        run(service_under_test.create_event(USER, new_request()))

    assert conflict.value.conflicts[0].event_id == "busy1"
    assert not any(call[0] == "create" for call in gateway.calls)
    assert client.db.conflict_logs.count_documents({}) == 1
    assert client.db.locks.count_documents({}) == 0


def test_back_to_back_cancelled_and_transparent_events_do_not_block_create() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.busy_events = [
        event_interval("back-to-back", START - timedelta(hours=1), START),
        event_interval("cancelled", START, END, status="cancelled"),
        event_interval("free", START, END, transparency="transparent"),
    ]
    service_under_test = make_service(gateway, client.db.locks, event_meta=client.db.event_meta)
    result = run(service_under_test.create_event(USER, new_request()))
    assert result["id"] == "created1"
    assert client.db.event_meta.find_one({"_id": "created1"})["created_by"] == USER["email"]


def test_all_day_event_blocks_its_full_calendar_date_range() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.busy_events = [
        {"id": "all-day", "start": {"date": "2026-01-05"}, "end": {"date": "2026-01-06"}}
    ]
    start = datetime(2026, 1, 5, 8, 30, tzinfo=UTC)
    end = datetime(2026, 1, 5, 9, 30, tzinfo=UTC)
    service_under_test = make_service(gateway, client.db.locks)
    with pytest.raises(CalendarConflictDetected) as conflict:
        run(service_under_test.create_event(USER, new_request(start, end)))
    assert conflict.value.conflicts[0].event_id == "all-day"


def test_update_excludes_the_event_being_edited_from_conflicts() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.busy_events = [gateway.event]
    service_under_test = make_service(gateway, client.db.locks, event_meta=client.db.event_meta)
    updated = run(
        service_under_test.update_event(
            USER,
            "event1",
            UpdateEventRequest(start=START + timedelta(minutes=5), end=END + timedelta(minutes=5)),
        )
    )
    assert updated["id"] == "event1"
    assert any(call[0] == "update" for call in gateway.calls)


def test_concurrent_creates_serialize_and_second_request_detects_conflict() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.create_delay = 0.05
    service_under_test = make_service(gateway, client.db.locks)

    async def both() -> list[str]:
        async def attempt() -> str:
            try:
                await service_under_test.create_event(USER, new_request())
                return "created"
            except CalendarConflictDetected:
                return "conflict"

        return await asyncio.gather(attempt(), attempt())

    assert sorted(run(both())) == ["conflict", "created"]
    assert sum(call[0] == "create" for call in gateway.calls) == 1


def test_lease_is_renewed_during_delayed_provider_write_before_competing_request() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.create_delay = 1.5
    gateway.create_started = asyncio.Event()
    loop_started: float | None = None

    def advancing_now() -> datetime:
        nonlocal loop_started
        loop = asyncio.get_running_loop()
        if loop_started is None:
            loop_started = loop.time()
        return NOW + timedelta(seconds=loop.time() - loop_started)

    service_under_test = make_service(
        gateway,
        client.db.locks,
        now_fn=advancing_now,
        lease_seconds=1,
        lock_wait_seconds=2,
    )

    async def competing_mutations() -> list[str]:
        async def attempt() -> str:
            try:
                await service_under_test.create_event(USER, new_request())
                return "created"
            except CalendarConflictDetected:
                return "conflict"

        first = asyncio.create_task(attempt())
        await gateway.create_started.wait()
        # Start the competitor after the original one-second lease would have expired.
        await asyncio.sleep(1.1)
        second = asyncio.create_task(attempt())
        return await asyncio.gather(first, second)

    assert sorted(run(competing_mutations())) == ["conflict", "created"]
    assert sum(call[0] == "create" for call in gateway.calls) == 1
    assert client.db.locks.count_documents({}) == 0


def test_lost_heartbeat_during_provider_write_is_not_reported_as_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.events as event_service_module

    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.create_delay = 0.5
    original_extend = event_service_module.locks.extend
    extend_calls = 0

    def lose_lease_after_prewrite_check(*args: Any, **kwargs: Any) -> bool:
        nonlocal extend_calls
        extend_calls += 1
        if extend_calls > 1:
            return False
        return original_extend(*args, **kwargs)

    monkeypatch.setattr(event_service_module.locks, "extend", lose_lease_after_prewrite_check)
    service_under_test = make_service(
        gateway,
        client.db.locks,
        lease_seconds=1,
    )

    with pytest.raises(CalendarLockLost, match="calendar_lock_lost"):
        run(service_under_test.create_event(USER, new_request()))

    # Google may already have applied the request before lease loss is observed; callers
    # receive an error and must reconcile rather than being told that the mutation succeeded.
    assert len(gateway.busy_events) == 1
    assert client.db.locks.count_documents({}) == 0


def test_configured_lock_lease_is_used_for_acquisition(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.events as event_service_module

    client = mongomock.MongoClient(tz_aware=True)
    original_acquire = event_service_module.locks.acquire
    requested_leases: list[int | float] = []

    def observe_acquire(coll: Any, key: str, lease_s: int | float, now_fn: Any) -> str | None:
        requested_leases.append(lease_s)
        return original_acquire(coll, key, lease_s, now_fn)

    monkeypatch.setattr(event_service_module.locks, "acquire", observe_acquire)
    gateway = FakeGateway()
    configured = Settings(
        _env_file=None,
        calendar_tz="Asia/Kolkata",
        shared_calendar_id="shared@example.test",
        lock_lease_seconds=27,
    )
    service_under_test = CalendarEventService(
        gateway,
        configured,
        now_fn=lambda: NOW,
        locks_collection=client.db.locks,
    )
    run(service_under_test.create_event(USER, new_request()))
    assert requested_leases == [27]


def test_expired_lock_is_reclaimed_and_released() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    client.db.locks.insert_one(
        {"_id": "calendar:shared@example.test", "owner": "old-owner", "expires_at": NOW - timedelta(seconds=1)}
    )
    gateway = FakeGateway()
    result = run(make_service(gateway, client.db.locks).create_event(USER, new_request()))
    assert result["id"] == "created1"
    assert client.db.locks.count_documents({}) == 0


def test_lost_lease_aborts_before_google_write() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    clock = [NOW]
    gateway.on_list = lambda: clock.__setitem__(0, NOW + timedelta(seconds=16))
    service_under_test = make_service(gateway, client.db.locks, now_fn=lambda: clock[0])
    with pytest.raises(CalendarLockLost, match="calendar_lock_lost"):
        run(service_under_test.create_event(USER, new_request()))
    assert not any(call[0] == "create" for call in gateway.calls)
    assert client.db.locks.count_documents({}) == 0


def test_active_lock_contention_returns_busy_after_bounded_wait() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    client.db.locks.insert_one(
        {"_id": "calendar:shared@example.test", "owner": "held", "expires_at": NOW + timedelta(seconds=10)}
    )
    elapsed = [0.0]

    async def advance(seconds: float) -> None:
        elapsed[0] += seconds

    service_under_test = make_service(
        FakeGateway(),
        client.db.locks,
        lock_wait_seconds=0.2,
        monotonic_fn=lambda: elapsed[0],
        sleep_fn=advance,
        jitter_fn=lambda _min, _max: 0.1,
    )
    with pytest.raises(CalendarLockBusy, match="calendar_busy"):
        run(service_under_test.create_event(USER, new_request()))


def test_google_failure_does_not_record_success_and_releases_lock() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    gateway.create_error = CalendarProviderUnavailableError("google_calendar_unavailable")
    service_under_test = make_service(gateway, client.db.locks, event_meta=client.db.event_meta)
    with pytest.raises(CalendarProviderUnavailableError):
        run(service_under_test.create_event(USER, new_request()))
    assert client.db.event_meta.count_documents({}) == 0
    assert client.db.locks.count_documents({}) == 0


@pytest.mark.parametrize("release_result", [False, RuntimeError("private release detail")])
def test_release_failure_is_reported_as_lock_failure_without_leaking_storage_error(
    monkeypatch: pytest.MonkeyPatch, release_result: bool | Exception
) -> None:
    import app.services.events as event_service_module

    client = mongomock.MongoClient(tz_aware=True)
    gateway = FakeGateway()
    service_under_test = make_service(gateway, client.db.locks)

    def failed_release(*_args: Any, **_kwargs: Any) -> bool:
        if isinstance(release_result, Exception):
            raise release_result
        return release_result

    monkeypatch.setattr(event_service_module.locks, "release", failed_release)
    with pytest.raises(CalendarLockReleaseFailed, match="calendar_lock_release_failed") as raised:
        run(service_under_test.create_event(USER, new_request()))
    assert "private release detail" not in str(raised.value)
    assert any(call[0] == "create" for call in gateway.calls)


def test_slot_suggestions_use_calendar_events_and_preserve_duration_and_timezone() -> None:
    gateway = FakeGateway()
    gateway.busy_events = [
        event_interval(
            "requested-conflict",
            datetime(2026, 1, 5, 14, tzinfo=ZoneInfo("Asia/Kolkata")),
            datetime(2026, 1, 5, 15, tzinfo=ZoneInfo("Asia/Kolkata")),
        ),
        event_interval(
            "another-busy-slot",
            datetime(2026, 1, 5, 13, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
            datetime(2026, 1, 5, 14, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
        ),
    ]
    service_under_test = service(
        gateway,
        now_fn=lambda: datetime(2026, 1, 5, 3, 30, tzinfo=UTC),
    )
    response = run(
        service_under_test.suggest_slots(
            USER,
            date(2026, 1, 5),
            60,
            time(14, 0),
        )
    )
    suggestions = response["alternatives"]
    assert response["working_hours"] == {
        "start": "09:00",
        "end": "18:00",
        "time_zone": "Asia/Kolkata",
    }
    assert 2 <= len(suggestions) <= 3
    for item in suggestions:
        start = datetime.fromisoformat(item["start"])
        end = datetime.fromisoformat(item["end"])
        assert end.astimezone(UTC) - start.astimezone(UTC) == timedelta(hours=1)
        assert start.utcoffset() == timedelta(hours=5, minutes=30)
        assert not find_conflicts(Interval(start, end), busy_from_events(gateway.busy_events, "Asia/Kolkata"))
    window = gateway.calls[0][2]
    assert window[0] == datetime(2026, 1, 5, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert window[1] == datetime(2026, 1, 13, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


def test_all_day_conflict_suggestions_fall_back_to_the_next_available_day() -> None:
    gateway = FakeGateway()
    gateway.busy_events = [
        {"id": "blocked-day", "start": {"date": "2026-01-05"}, "end": {"date": "2026-01-06"}}
    ]
    response = run(
        service(gateway).suggest_slots(
            USER, date(2026, 1, 5), 60, time(14, 0)
        )
    )
    assert response["alternatives"] == []
    assert response["insufficient_slots"] is True
    next_day = response["next_day_alternatives"]
    assert len(next_day) >= 2
    assert {datetime.fromisoformat(item["start"]).date() for item in next_day} == {date(2026, 1, 6)}


def test_no_available_alternatives_returns_empty_lists_and_insufficient_flag() -> None:
    gateway = FakeGateway()
    gateway.busy_events = [
        {
            "id": f"blocked-{day}",
            "start": {"date": f"2026-01-{day:02d}"},
            "end": {"date": f"2026-01-{day + 1:02d}"},
        }
        for day in range(5, 13)
    ]
    response = run(
        service(gateway).suggest_slots(
            USER, date(2026, 1, 5), 60, time(14, 0)
        )
    )
    assert response["alternatives"] == []
    assert response["next_day_alternatives"] == []
    assert response["insufficient_slots"] is True
