from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services.calendar_gateway import CalendarEventNotFoundError
from app.services.events import (
    AllDayEventNotEditable,
    CalendarEventService,
    CreateEventRequest,
    UpdateEventRequest,
)

NOW = datetime(2026, 1, 5, 10, tzinfo=UTC)
USER = {"_id": "session-user", "email": "alice@example.test", "access_role": "writer"}
START = datetime(2026, 1, 5, 11, tzinfo=UTC)
END = datetime(2026, 1, 5, 12, tzinfo=UTC)


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, Any]] = []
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
        return [self.event]

    async def get_event(self, user_id: Any, event_id: str) -> dict[str, Any]:
        self.calls.append(("get", user_id, event_id))
        if event_id != self.event["id"]:
            raise CalendarEventNotFoundError("calendar_event_not_found")
        return dict(self.event)

    async def create_event(self, user_id: Any, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create", user_id, body))
        return {
            "id": "created1",
            "summary": body["summary"],
            "description": body.get("description"),
            "start": body["start"],
            "end": body["end"],
            "extendedProperties": body.get("extendedProperties"),
            "status": "confirmed",
        }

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


def service(gateway: FakeGateway) -> CalendarEventService:
    return CalendarEventService(gateway, Settings(_env_file=None, calendar_tz="Asia/Kolkata"), now_fn=lambda: NOW)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_create_serializes_timed_event_and_uses_session_user() -> None:
    gateway = FakeGateway()
    request = CreateEventRequest(
        title="  Planning  ",
        description="Discuss schedule",
        start=START,
        end=END,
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
