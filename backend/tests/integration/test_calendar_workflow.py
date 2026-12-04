from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import mongomock
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.routers.events import create_events_router
from app.security.browser_auth import session_cookie_name
from app.security.sessions import create_session
from app.services.calendar_gateway import (
    CalendarEventNotFoundError,
    CalendarPermissionError,
    CalendarProviderUnavailableError,
    CalendarUnavailableError,
)
from app.security.oauth_google import ReauthRequired

NOW = datetime(2026, 1, 5, 3, 30, tzinfo=UTC)  # 09:00 in the configured calendar timezone
CALENDAR_TZ = ZoneInfo("Asia/Kolkata")
CALENDAR_ID = "shared@example.test"


class SharedCalendarFakeGateway:
    """Thread-safe provider fake shared by Alice and Bob's authenticated requests."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.user_emails = {"alice-id": "alice@example.test", "bob-id": "bob@example.test"}
        self.calls: list[tuple[str, Any, Any]] = []
        self.errors: dict[str, Exception] = {}
        self.delay_create = 0.0
        self._next_id = 1
        self._mutex = threading.RLock()

    def _raise(self, operation: str) -> None:
        error = self.errors.get(operation)
        if error is not None:
            raise error

    async def list_events(self, user_id: Any, start: datetime, end: datetime) -> list[dict[str, Any]]:
        self._raise("list")
        with self._mutex:
            self.calls.append(("list", user_id, (start, end)))
            return [dict(event) for event in self.events]

    async def get_event(self, user_id: Any, event_id: str) -> dict[str, Any]:
        self._raise("get")
        with self._mutex:
            self.calls.append(("get", user_id, event_id))
            for event in self.events:
                if event["id"] == event_id:
                    return dict(event)
        raise CalendarEventNotFoundError("calendar_event_not_found")

    async def create_event(self, user_id: Any, body: dict[str, Any]) -> dict[str, Any]:
        self._raise("create")
        if self.delay_create:
            await asyncio.sleep(self.delay_create)
        with self._mutex:
            event_id = f"event{self._next_id:04d}"
            self._next_id += 1
            event = {
                "id": event_id,
                "summary": body["summary"],
                "description": body.get("description"),
                "start": dict(body["start"]),
                "end": dict(body["end"]),
                "creator": {"email": self.user_emails[user_id]},
                "extendedProperties": body.get("extendedProperties", {"private": {}}),
                "status": "confirmed",
            }
            self.calls.append(("create", user_id, dict(body)))
            self.events.append(event)
            return dict(event)

    async def update_event(self, user_id: Any, event_id: str, body: dict[str, Any]) -> dict[str, Any]:
        self._raise("update")
        with self._mutex:
            self.calls.append(("update", user_id, (event_id, dict(body))))
            for event in self.events:
                if event["id"] == event_id:
                    for field in ("summary", "description", "start", "end", "extendedProperties"):
                        if field in body:
                            event[field] = body[field]
                    return dict(event)
        raise CalendarEventNotFoundError("calendar_event_not_found")

    async def delete_event(self, user_id: Any, event_id: str) -> None:
        self._raise("delete")
        with self._mutex:
            self.calls.append(("delete", user_id, event_id))
            before = len(self.events)
            self.events = [event for event in self.events if event["id"] != event_id]
            if len(self.events) == before:
                raise CalendarEventNotFoundError("calendar_event_not_found")


def setup_workflow() -> tuple[TestClient, TestClient, Any, SharedCalendarFakeGateway, Settings, dict[str, str]]:
    settings = Settings(
        _env_file=None,
        shared_calendar_id=CALENDAR_ID,
        allowed_emails="alice@example.test,bob@example.test",
        session_cookie_name="workflow-session",
        calendar_tz="Asia/Kolkata",
    )
    database = mongomock.MongoClient(tz_aware=True).workflow
    for user_id, email in (("alice-id", "alice@example.test"), ("bob-id", "bob@example.test")):
        database.users.insert_one(
            {
                "_id": user_id,
                "email": email,
                "google_sub": f"verified-{user_id}",
                "disabled": False,
                "access_role": "writer",
            }
        )
    sessions = {
        user_id: create_session(database.sessions, user_id, now=NOW)
        for user_id in ("alice-id", "bob-id")
    }
    gateway = SharedCalendarFakeGateway()
    app = FastAPI()
    app.include_router(
        create_events_router(
            settings,
            database_provider=lambda _: database,
            gateway_factory=lambda *_: gateway,  # type: ignore[arg-type]
            now_fn=lambda: NOW,
        )
    )
    alice = TestClient(app)
    bob = TestClient(app)
    cookie = session_cookie_name(settings)
    alice.cookies.set(cookie, sessions["alice-id"])
    bob.cookies.set(cookie, sessions["bob-id"])
    return alice, bob, database, gateway, settings, sessions


def create_payload(start: str, end: str, title: str = "Shared meeting") -> dict[str, Any]:
    return {"title": title, "start": start, "end": end, "time_zone": "Asia/Kolkata"}


def test_alice_and_bob_share_events_but_keep_authenticated_identities_separate() -> None:
    alice, bob, _, gateway, _, _ = setup_workflow()
    created = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30", "Alice event"),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    query = {"start": "2026-01-05T00:00:00+05:30", "end": "2026-01-06T00:00:00+05:30"}
    alice_view = alice.get("/api/events", params=query)
    bob_view = bob.get("/api/events", params=query)
    assert alice_view.status_code == bob_view.status_code == 200
    assert alice_view.json()[0]["id"] == bob_view.json()[0]["id"] == event_id
    assert alice_view.json()[0]["is_mine"] is True
    assert bob_view.json()[0]["is_mine"] is False
    assert {call[1] for call in gateway.calls if call[0] == "list"} == {"alice-id", "bob-id"}

    # A permitted Bob can edit the shared event, while its original creator stays Alice.
    updated = bob.patch(f"/api/events/{event_id}", json={"title": "Bob edited"})
    assert updated.status_code == 200
    assert updated.json()["created_by"] == "alice@example.test"
    assert updated.json()["updated_by"] == "bob@example.test"
    removed = bob.delete(f"/api/events/{event_id}")
    assert removed.status_code == 204
    assert alice.get(f"/api/events/{event_id}").status_code == 404
    assert bob.delete(f"/api/events/{event_id}").status_code == 404


def test_unauthorized_identity_headers_and_mcp_bearers_cannot_access_browser_api() -> None:
    alice, _, _, gateway, _, _ = setup_workflow()
    alice.cookies.clear()
    for headers in (
        {"X-User": "alice-id"},
        {"X-User-Email": "alice@example.test"},
        {"Authorization": "Bearer mcp_fake_key_secret"},
    ):
        response = alice.get(
            "/api/events",
            params={"start": "2026-01-05T00:00:00Z", "end": "2026-01-06T00:00:00Z"},
            headers=headers,
        )
        assert response.status_code == 401
    assert gateway.calls == []


def test_unknown_or_expired_server_session_cannot_access_calendar() -> None:
    alice, _, database, gateway, _, _ = setup_workflow()
    alice.cookies.clear()
    database.sessions.insert_one(
        {
            "_id": "orphan-session-hash",
            "user_id": "deleted-user",
            "expires_at": NOW + timedelta(hours=1),
            "revoked_at": None,
        }
    )
    alice.cookies.set("workflow-session", "orphan-session-plaintext")
    response = alice.get(
        "/api/events",
        params={"start": "2026-01-05T00:00:00Z", "end": "2026-01-06T00:00:00Z"},
    )
    assert response.status_code == 401
    assert gateway.calls == []


def test_reader_can_read_but_cannot_create_update_or_delete_shared_events() -> None:
    alice, bob, database, gateway, _, _ = setup_workflow()
    database.users.update_one({"_id": "bob-id"}, {"$set": {"access_role": "reader"}})
    created = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]
    writes_before = sum(call[0] in {"create", "update", "delete"} for call in gateway.calls)

    denied_create = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T10:00:00+05:30", "2026-01-05T11:00:00+05:30"),
    )
    denied_update = bob.patch(f"/api/events/{event_id}", json={"title": "forbidden"})
    denied_delete = bob.delete(f"/api/events/{event_id}")
    assert [denied_create.status_code, denied_update.status_code, denied_delete.status_code] == [403] * 3
    assert sum(call[0] in {"create", "update", "delete"} for call in gateway.calls) == writes_before
    assert alice.get(f"/api/events/{event_id}").status_code == 200


def test_google_provider_auth_permission_not_found_and_transient_errors_are_sanitized() -> None:
    alice, _, _, gateway, _, _ = setup_workflow()
    failures = (
        (ReauthRequired("private-token-detail"), 401, "reauth_required"),
        (CalendarPermissionError("private-permission-detail"), 403, "forbidden"),
        (CalendarUnavailableError("private-calendar-detail"), 404, "calendar_unavailable"),
        (CalendarProviderUnavailableError("private-provider-detail"), 502, "google_calendar_unavailable"),
    )
    for error, expected_status, expected_detail in failures:
        gateway.errors["list"] = error
        response = alice.get(
            "/api/events",
            params={"start": "2026-01-05T00:00:00+05:30", "end": "2026-01-06T00:00:00+05:30"},
        )
        assert response.status_code == expected_status
        assert response.json() == {"detail": expected_detail}
        assert str(error) not in response.text
    gateway.errors.clear()


def test_active_calendar_lease_returns_busy_without_calling_provider() -> None:
    alice, _, database, gateway, _, _ = setup_workflow()
    database.locks.insert_one(
        {
            "_id": f"calendar:{CALENDAR_ID}",
            "owner": "active-owner",
            "acquired_at": NOW,
            "expires_at": NOW + timedelta(minutes=1),
        }
    )
    response = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "calendar_busy"}
    assert response.headers["retry-after"] == "1"
    assert gateway.calls == []
    assert database.locks.count_documents({"owner": "active-owner"}) == 1


def test_lost_fencing_lease_aborts_before_provider_write(monkeypatch: Any) -> None:
    import app.services.events as event_service_module

    alice, _, database, gateway, _, _ = setup_workflow()
    monkeypatch.setattr(event_service_module.locks, "extend", lambda *_args, **_kwargs: False)
    response = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "calendar_lock_unavailable"}
    assert not any(call[0] == "create" for call in gateway.calls)
    assert database.locks.count_documents({}) == 0


def test_overlapping_request_conflicts_back_to_back_succeeds_and_cancelled_free_are_ignored() -> None:
    alice, bob, _, gateway, _, _ = setup_workflow()
    first = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T10:00:00+05:30", "2026-01-05T11:00:00+05:30"),
    )
    assert first.status_code == 201
    overlap = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T10:30:00+05:30", "2026-01-05T11:30:00+05:30"),
    )
    assert overlap.status_code == 409
    conflict = overlap.json()
    assert conflict["error"] == "conflict"
    assert conflict["conflicts"][0]["owner_email"] == "alice@example.test"
    assert all(slot["end"] for slot in conflict["alternatives"])
    assert not any(call[0] == "create" and call[1] == "bob-id" for call in gateway.calls)

    back_to_back = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T11:00:00+05:30", "2026-01-05T12:00:00+05:30"),
    )
    assert back_to_back.status_code == 201

    gateway.events.extend(
        [
            {
                "id": "cancelled1",
                "summary": "Cancelled",
                "start": {"dateTime": "2026-01-05T12:00:00+05:30"},
                "end": {"dateTime": "2026-01-05T13:00:00+05:30"},
                "status": "cancelled",
            },
            {
                "id": "freeevent",
                "summary": "Transparent",
                "start": {"dateTime": "2026-01-05T12:00:00+05:30"},
                "end": {"dateTime": "2026-01-05T13:00:00+05:30"},
                "transparency": "transparent",
                "status": "confirmed",
            },
        ]
    )
    allowed = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T12:00:00+05:30", "2026-01-05T13:00:00+05:30"),
    )
    assert allowed.status_code == 201


def test_at02_conflict_contract_records_owner_range_alternatives_and_no_write() -> None:
    alice, bob, database, gateway, _, _ = setup_workflow()
    held = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T14:30:00+05:30", "2026-01-05T15:30:00+05:30", "Alice holds slot"),
    )
    assert held.status_code == 201
    writes_before = sum(call[0] == "create" for call in gateway.calls)

    attempted = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T14:00:00+05:30", "2026-01-05T15:00:00+05:30", "Bob request"),
    )
    assert attempted.status_code == 409
    payload = attempted.json()
    assert payload["error"] == "conflict"
    assert payload["conflicts"][0]["owner_email"] == "alice@example.test"
    assert payload["conflicts"][0]["title"] == "Alice holds slot"
    assert payload["conflicts"][0]["start"] == "2026-01-05T14:30:00+05:30"
    assert payload["conflicts"][0]["end"] == "2026-01-05T15:30:00+05:30"
    assert len(payload["alternatives"]) >= 2
    for alternative in payload["alternatives"]:
        start = datetime.fromisoformat(alternative["start"])
        end = datetime.fromisoformat(alternative["end"])
        assert end - start == timedelta(hours=1)
        assert start.astimezone(CALENDAR_TZ).time() >= datetime.strptime("09:00", "%H:%M").time()
        assert end.astimezone(CALENDAR_TZ).time() <= datetime.strptime("18:00", "%H:%M").time()
        assert not (
            start < datetime.fromisoformat("2026-01-05T15:30:00+05:30")
            and datetime.fromisoformat("2026-01-05T14:30:00+05:30") < end
        )
    assert sum(call[0] == "create" for call in gateway.calls) == writes_before
    assert database.conflict_logs.count_documents({}) == 1


def test_utc_and_ist_instants_share_strict_back_to_back_boundaries() -> None:
    alice, bob, _, _, _, _ = setup_workflow()
    created = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T08:30:00Z", "2026-01-05T09:30:00Z", "UTC event"),
    )
    assert created.status_code == 201

    overlap = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T14:15:00+05:30", "2026-01-05T14:45:00+05:30", "IST overlap"),
    )
    assert overlap.status_code == 409
    adjacent = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T15:00:00+05:30", "2026-01-05T15:30:00+05:30", "IST adjacent"),
    )
    assert adjacent.status_code == 201


def test_update_into_another_users_event_conflicts_without_mutating_original() -> None:
    alice, bob, _, gateway, _, _ = setup_workflow()
    alice_event = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30", "Alice event"),
    )
    bob_event = bob.post(
        "/api/events",
        json=create_payload("2026-01-05T10:00:00+05:30", "2026-01-05T11:00:00+05:30", "Bob event"),
    )
    assert alice_event.status_code == bob_event.status_code == 201
    event_id = bob_event.json()["id"]
    updates_before = sum(call[0] == "update" for call in gateway.calls)

    rejected = bob.patch(
        f"/api/events/{event_id}",
        json={"start": "2026-01-05T09:15:00+05:30", "end": "2026-01-05T10:15:00+05:30"},
    )
    assert rejected.status_code == 409
    assert rejected.json()["conflicts"][0]["event_id"] == alice_event.json()["id"]
    current = bob.get(f"/api/events/{event_id}")
    assert current.status_code == 200
    assert current.json()["title"] == "Bob event"
    assert current.json()["start"] == "2026-01-05T10:00:00+05:30"
    assert sum(call[0] == "update" for call in gateway.calls) == updates_before


def test_multi_day_all_day_event_blocks_only_its_exclusive_date_range() -> None:
    alice, _, _, gateway, _, _ = setup_workflow()
    gateway.events.append(
        {
            "id": "multi-day",
            "summary": "Multi-day",
            "start": {"date": "2026-01-05"},
            "end": {"date": "2026-01-07"},
            "status": "confirmed",
        }
    )
    inside = alice.post(
        "/api/events",
        json=create_payload("2026-01-06T11:00:00+05:30", "2026-01-06T12:00:00+05:30"),
    )
    after_exclusive_end = alice.post(
        "/api/events",
        json=create_payload("2026-01-07T11:00:00+05:30", "2026-01-07T12:00:00+05:30"),
    )
    assert inside.status_code == 409
    assert inside.json()["conflicts"][0]["all_day"] is True
    assert after_exclusive_end.status_code == 201


def test_all_day_events_block_and_existing_event_is_excluded_from_update_conflicts() -> None:
    alice, bob, _, gateway, _, _ = setup_workflow()
    gateway.events.append(
        {"id": "allDay", "summary": "Company day", "start": {"date": "2026-01-05"}, "end": {"date": "2026-01-06"}}
    )
    blocked = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T14:00:00+05:30", "2026-01-05T15:00:00+05:30"),
    )
    assert blocked.status_code == 409
    assert blocked.json()["conflicts"][0]["all_day"] is True

    gateway.events = [
        {
            "id": "event001",
            "summary": "Self event",
            "start": {"dateTime": "2026-01-05T14:00:00+05:30", "timeZone": "Asia/Kolkata"},
            "end": {"dateTime": "2026-01-05T15:00:00+05:30", "timeZone": "Asia/Kolkata"},
            "creator": {"email": "alice@example.test"},
            "extendedProperties": {"private": {"created_by": "alice@example.test"}},
            "status": "confirmed",
        }
    ]
    update = alice.patch(
        "/api/events/event001",
        json={"start": "2026-01-05T14:15:00+05:30", "end": "2026-01-05T15:15:00+05:30"},
    )
    assert update.status_code == 200
    assert any(call[0] == "update" for call in gateway.calls)


def test_slot_suggestions_are_checked_against_shared_events() -> None:
    alice, _, _, gateway, _, _ = setup_workflow()
    gateway.events.append(
        {
            "id": "busy001",
            "summary": "Busy",
            "start": {"dateTime": "2026-01-05T14:00:00+05:30"},
            "end": {"dateTime": "2026-01-05T15:00:00+05:30"},
            "creator": {"email": "bob@example.test"},
            "status": "confirmed",
        }
    )
    response = alice.get(
        "/api/slots/suggest",
        params={"date": "2026-01-05", "duration_minutes": 60, "around": "14:00"},
    )
    assert response.status_code == 200
    busy_start = datetime.fromisoformat(gateway.events[0]["start"]["dateTime"])
    busy_end = datetime.fromisoformat(gateway.events[0]["end"]["dateTime"])
    for item in [*response.json()["alternatives"], *response.json()["next_day_alternatives"]]:
        start = datetime.fromisoformat(item["start"])
        end = datetime.fromisoformat(item["end"])
        assert start.astimezone(CALENDAR_TZ).time() >= datetime.strptime("09:00", "%H:%M").time()
        assert end.astimezone(CALENDAR_TZ).time() <= datetime.strptime("18:00", "%H:%M").time()
        assert end - start == timedelta(hours=1)
        assert not (start < busy_end and busy_start < end)


def test_provider_errors_are_sanitized_and_mutation_failures_release_the_lock() -> None:
    alice, _, database, gateway, _, _ = setup_workflow()
    gateway.errors["create"] = CalendarProviderUnavailableError("internal-secret-must-not-leak")
    response = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )
    assert response.status_code == 502
    assert "internal-secret-must-not-leak" not in response.text
    assert database.locks.count_documents({}) == 0
    assert database.event_meta.count_documents({}) == 0

    gateway.errors.clear()
    gateway.errors["get"] = CalendarEventNotFoundError("private-detail")
    missing = alice.get("/api/events/event0001")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "event_not_found"}
    assert "private-detail" not in missing.text


def test_lock_release_failure_never_returns_success_for_provider_mutation(monkeypatch: Any) -> None:
    import app.services.events as event_service_module

    alice, _, database, gateway, _, _ = setup_workflow()
    monkeypatch.setattr(event_service_module.locks, "release", lambda *_args, **_kwargs: False)

    response = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "calendar_lock_unavailable"}
    assert sum(call[0] == "create" for call in gateway.calls) == 1
    assert database.event_meta.count_documents({}) == 1


def test_expired_calendar_lease_is_recovered_on_next_write() -> None:
    alice, _, database, _, _, _ = setup_workflow()
    database.locks.insert_one(
        {
            "_id": f"calendar:{CALENDAR_ID}",
            "owner": "expired-owner",
            "expires_at": NOW - timedelta(seconds=1),
        }
    )
    response = alice.post(
        "/api/events",
        json=create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30"),
    )
    assert response.status_code == 201
    assert database.locks.count_documents({}) == 0


def test_simultaneous_overlapping_requests_allow_only_one_provider_create() -> None:
    alice, bob, database, gateway, _, _ = setup_workflow()
    gateway.delay_create = 0.05
    payload = create_payload("2026-01-05T09:00:00+05:30", "2026-01-05T10:00:00+05:30")

    def post(client: TestClient) -> int:
        return client.post("/api/events", json=payload).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(post, (alice, bob)))

    assert sorted(results) == [201, 409]
    assert sum(call[0] == "create" for call in gateway.calls) == 1
    assert database.locks.count_documents({}) == 0
