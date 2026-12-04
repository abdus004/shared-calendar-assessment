from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.routers.events import create_events_router
from app.security.browser_auth import session_cookie_name
from app.security.sessions import create_session
from app.services.calendar_gateway import CalendarPermissionError

NOW = datetime(2026, 1, 5, 10, tzinfo=UTC)
EVENT = {
    "id": "event1",
    "summary": "Shared planning",
    "description": "Agenda",
    "start": {"dateTime": "2026-01-05T11:00:00+00:00", "timeZone": "UTC"},
    "end": {"dateTime": "2026-01-05T12:00:00+00:00", "timeZone": "UTC"},
    "creator": {"email": "alice@example.test"},
    "status": "confirmed",
}


class RouteGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, Any]] = []
        self.fail: Exception | None = None

    def _raise_if_requested(self) -> None:
        if self.fail:
            raise self.fail

    async def list_events(self, user_id: Any, start: datetime, end: datetime) -> list[dict[str, Any]]:
        self._raise_if_requested()
        self.calls.append(("list", user_id, (start, end)))
        return [dict(EVENT)]

    async def get_event(self, user_id: Any, event_id: str) -> dict[str, Any]:
        self._raise_if_requested()
        self.calls.append(("get", user_id, event_id))
        return dict(EVENT)

    async def create_event(self, user_id: Any, body: dict[str, Any]) -> dict[str, Any]:
        self._raise_if_requested()
        self.calls.append(("create", user_id, body))
        return {**EVENT, "summary": body["summary"]}

    async def update_event(self, user_id: Any, event_id: str, body: dict[str, Any]) -> dict[str, Any]:
        self._raise_if_requested()
        self.calls.append(("update", user_id, (event_id, body)))
        return {**EVENT, "summary": body.get("summary", EVENT["summary"])}

    async def delete_event(self, user_id: Any, event_id: str) -> None:
        self._raise_if_requested()
        self.calls.append(("delete", user_id, event_id))


def create_client(access_role: str = "writer") -> tuple[TestClient, RouteGateway, Any, str, Settings]:
    settings = Settings(
        _env_file=None,
        shared_calendar_id="shared@example.test",
        allowed_emails="alice@example.test",
        session_cookie_name="test-session",
    )
    db = mongomock.MongoClient(tz_aware=True).db
    db.users.insert_one(
        {
            "_id": "user-123",
            "email": "alice@example.test",
            "google_sub": "verified-google-sub",
            "disabled": False,
            "access_role": access_role,
        }
    )
    session_id = create_session(db.sessions, "user-123", now=NOW)
    gateway = RouteGateway()
    app = FastAPI()
    app.include_router(
        create_events_router(
            settings,
            database_provider=lambda _: db,
            gateway_factory=lambda *_: gateway,  # type: ignore[arg-type]
            now_fn=lambda: NOW,
        )
    )
    client = TestClient(app)
    client.cookies.set(session_cookie_name(settings), session_id)
    return client, gateway, db, session_id, settings


def test_event_routes_require_server_side_session_and_ignore_identity_headers() -> None:
    client, gateway, _, _, _ = create_client()
    client.cookies.clear()
    response = client.get("/api/events", params={"start": NOW.isoformat(), "end": "2026-01-06T00:00:00Z"}, headers={"X-User": "user-123"})
    assert response.status_code == 401
    mcp_key_response = client.get(
        "/api/events/event1",
        headers={"Authorization": "Bearer mcp_test_key_secret"},
    )
    assert mcp_key_response.status_code == 401
    assert gateway.calls == []


def test_event_routes_use_session_user_for_reads_and_crud() -> None:
    client, gateway, _, _, _ = create_client()
    listed = client.get("/api/events", params={"start": NOW.isoformat(), "end": "2026-01-06T00:00:00Z"})
    fetched = client.get("/api/events/event1")
    created = client.post(
        "/api/events",
        json={
            "title": "New meeting",
            "start": "2026-01-05T13:00:00+00:00",
            "end": "2026-01-05T14:00:00+00:00",
            "time_zone": "Asia/Kolkata",
        },
    )
    updated = client.patch("/api/events/event1", json={"title": "Edited meeting"})
    deleted = client.delete("/api/events/event1")

    assert listed.status_code == fetched.status_code == 200
    assert listed.json()[0]["title"] == "Shared planning"
    assert fetched.json()["id"] == "event1"
    assert created.status_code == 201
    assert updated.status_code == 200
    assert deleted.status_code == 204
    assert [call[0] for call in gateway.calls] == [
        "list", "get", "list", "create", "get", "update", "get", "delete"
    ]
    assert all(call[1] == "user-123" for call in gateway.calls)


def test_reader_cannot_mutate_and_validation_rejects_client_calendar_id() -> None:
    client, gateway, _, _, _ = create_client("reader")
    body = {
        "title": "New meeting",
        "start": "2026-01-05T13:00:00+00:00",
        "end": "2026-01-05T14:00:00+00:00",
        "time_zone": "UTC",
    }
    denied = client.post("/api/events", json=body)
    assert denied.status_code == 403
    assert gateway.calls == []

    client, gateway, _, _, _ = create_client()
    malformed = client.post("/api/events", json={**body, "calendar_id": "attacker-calendar"})
    assert malformed.status_code == 422
    assert gateway.calls == []


def test_provider_permission_error_is_sanitized_as_forbidden() -> None:
    client, gateway, _, _, _ = create_client()
    gateway.fail = CalendarPermissionError("private-provider-detail")
    response = client.get("/api/events/event1")
    assert response.status_code == 403
    assert response.json() == {"detail": "forbidden"}
    assert "private-provider-detail" not in response.text


def test_create_conflict_returns_contract_and_never_calls_google_create() -> None:
    client, gateway, _, _, _ = create_client()
    response = client.post(
        "/api/events",
        json={
            "title": "Overlapping",
            "start": "2026-01-05T11:30:00+00:00",
            "end": "2026-01-05T11:45:00+00:00",
            "time_zone": "UTC",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"] == "conflict"
    assert response.json()["conflicts"][0]["event_id"] == "event1"
    assert len(response.json()["alternatives"]) <= 3
    assert response.json()["working_hours"]["time_zone"] == "Asia/Kolkata"
    assert not any(call[0] == "create" for call in gateway.calls)


def test_slot_suggestion_route_returns_localized_available_slots() -> None:
    client, gateway, _, _, _ = create_client()
    response = client.get(
        "/api/slots/suggest",
        params={"date": "2026-01-05", "duration_minutes": 30, "around": "17:00"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["working_hours"] == {
        "start": "09:00",
        "end": "18:00",
        "time_zone": "Asia/Kolkata",
    }
    assert 0 < len(payload["alternatives"]) <= 3
    assert gateway.calls[0][0] == "list"
    for item in payload["alternatives"]:
        start = datetime.fromisoformat(item["start"])
        end = datetime.fromisoformat(item["end"])
        assert start.utcoffset().total_seconds() == 19_800
        assert end - start == timedelta(minutes=30)
        assert not (
            start < datetime.fromisoformat(EVENT["end"]["dateTime"])
            and datetime.fromisoformat(EVENT["start"]["dateTime"]) < end
        )
