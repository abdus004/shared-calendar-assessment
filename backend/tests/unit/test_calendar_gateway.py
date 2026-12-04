from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import mongomock
import pytest
from cryptography.fernet import Fernet
from googleapiclient.errors import HttpError
from httplib2 import Response

from app.config import Settings
from app.security.oauth_google import ReauthRequired, decrypt_token, encrypt_token
from app.services import calendar_gateway as gateway_module
from app.services.calendar_gateway import (
    MAX_RESULTS_PER_PAGE,
    CalendarConfigurationError,
    CalendarPermissionError,
    CalendarProviderResponseError,
    CalendarProviderUnavailableError,
    CalendarUnavailableError,
    GoogleCalendarGateway,
)

NOW = datetime(2026, 1, 5, 10, tzinfo=UTC)
START = datetime(2026, 1, 5, 0, tzinfo=UTC)
END = datetime(2026, 1, 6, 0, tzinfo=UTC)
USER_ID = "verified-user-id"


class FakeRequest:
    def __init__(self, response: Any = None, error: BaseException | None = None) -> None:
        self.response = response
        self.error = error

    def execute(self) -> Any:
        if self.error is not None:
            raise self.error
        return self.response


class FakeEvents:
    def __init__(self, pages: list[Any] | None = None, errors: list[BaseException] | None = None) -> None:
        self.pages = list(pages or [])
        self.errors = list(errors or [])
        self.calls: list[dict[str, Any]] = []
        self.operations: list[tuple[str, dict[str, Any]]] = []

    def _request(self, operation: str, kwargs: dict[str, Any]) -> FakeRequest:
        self.operations.append((operation, kwargs))
        error = self.errors.pop(0) if self.errors else None
        if error is not None:
            return FakeRequest(error=error)
        page = self.pages.pop(0) if self.pages else {"items": []}
        return FakeRequest(page)

    def list(self, **kwargs: Any) -> FakeRequest:
        self.calls.append(kwargs)
        return self._request("list", kwargs)

    def get(self, **kwargs: Any) -> FakeRequest:
        return self._request("get", kwargs)

    def insert(self, **kwargs: Any) -> FakeRequest:
        return self._request("insert", kwargs)

    def patch(self, **kwargs: Any) -> FakeRequest:
        return self._request("patch", kwargs)

    def delete(self, **kwargs: Any) -> FakeRequest:
        return self._request("delete", kwargs)


class FakeService:
    def __init__(self, events: FakeEvents) -> None:
        self._events = events

    def events(self) -> FakeEvents:
        return self._events


def settings(calendar_id: str = "shared@example.test") -> Settings:
    return Settings(_env_file=None, shared_calendar_id=calendar_id)


def token_settings() -> Settings:
    return Settings(
        _env_file=None,
        shared_calendar_id="shared@example.test",
        google_client_id="test-client-id",
        google_client_secret="test-client-secret",
        fernet_key=Fernet.generate_key().decode("ascii"),
    )


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def install_token_stub(monkeypatch: pytest.MonkeyPatch, token: str = "fresh-access-token") -> list[tuple[Any, ...]]:
    calls: list[tuple[Any, ...]] = []

    async def fake_get_valid_access_token(users: Any, user_id: Any, cfg: Settings, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        calls.append((users, user_id, cfg, kwargs))
        return token, {"_id": user_id, "refresh_token_encrypted": "encrypted-only"}

    monkeypatch.setattr(gateway_module, "get_valid_access_token", fake_get_valid_access_token)
    return calls


def test_list_events_uses_existing_token_service_and_paginates(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls = install_token_stub(monkeypatch)
    collection = mongomock.MongoClient().db.users
    pages = FakeEvents(
        pages=[
            {"items": [{"id": "event-1", "status": "confirmed"}], "nextPageToken": "next-page"},
            {"items": [{"id": "event-2", "status": "cancelled"}]},
        ]
    )
    factory_calls: list[str] = []

    def service_factory(token: str) -> FakeService:
        factory_calls.append(token)
        return FakeService(pages)

    gateway = GoogleCalendarGateway(collection, settings(), service_factory=service_factory, now_fn=lambda: NOW)
    events = run(gateway.list_events(USER_ID, START, END))

    assert [event["id"] for event in events] == ["event-1", "event-2"]
    assert [call.get("pageToken") for call in pages.calls] == [None, "next-page"]
    first = pages.calls[0]
    assert first["calendarId"] == "shared@example.test"
    assert first["timeMin"] == START.isoformat()
    assert first["timeMax"] == END.isoformat()
    assert first["singleEvents"] is True
    assert first["orderBy"] == "startTime"
    assert first["showDeleted"] is True
    assert first["maxResults"] == MAX_RESULTS_PER_PAGE == 2500
    assert factory_calls == ["fresh-access-token"]
    assert token_calls[0][1] == USER_ID
    assert token_calls[0][3]["now"] == NOW


def test_google_client_uses_only_the_resolved_access_token(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}
    sentinel_service = object()
    sentinel_http = object()
    sentinel_authorized_http = object()

    def fake_http(*, timeout: float) -> object:
        captured["timeout"] = timeout
        return sentinel_http

    def fake_authorized_http(credentials: Any, *, http: Any) -> object:
        captured["credentials"] = credentials
        captured["transport"] = http
        return sentinel_authorized_http

    def fake_build(service_name: str, version: str, **kwargs: Any) -> object:
        captured.update({"service_name": service_name, "version": version, **kwargs})
        return sentinel_service

    monkeypatch.setattr(gateway_module, "build", fake_build)
    monkeypatch.setattr(gateway_module.httplib2, "Http", fake_http)
    monkeypatch.setattr(gateway_module, "AuthorizedHttp", fake_authorized_http)
    assert gateway_module._build_calendar_service(
        "resolved-access-token", timeout_seconds=6.5
    ) is sentinel_service
    assert captured["service_name"] == "calendar"
    assert captured["version"] == "v3"
    assert captured["credentials"].token == "resolved-access-token"
    assert set(captured["credentials"].scopes) == set(gateway_module.CALENDAR_SCOPES)
    assert captured["timeout"] == 6.5
    assert captured["transport"] is sentinel_http
    assert captured["http"] is sentinel_authorized_http
    assert captured["cache_discovery"] is False


def test_gateway_wires_configured_request_timeout_to_default_service_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, float]] = []

    def fake_builder(token: str, *, timeout_seconds: float) -> object:
        calls.append((token, timeout_seconds))
        return object()

    monkeypatch.setattr(gateway_module, "_build_calendar_service", fake_builder)
    cfg = Settings(
        _env_file=None,
        shared_calendar_id="shared@example.test",
        google_calendar_request_timeout_seconds=4.25,
    )
    gateway = GoogleCalendarGateway(mongomock.MongoClient().db.users, cfg)
    gateway._service_factory("resolved-access-token")
    assert calls == [("resolved-access-token", 4.25)]


def test_expired_access_token_refreshes_through_existing_encrypted_oauth_storage() -> None:
    cfg = token_settings()
    users = mongomock.MongoClient(tz_aware=True).db.users
    users.insert_one(
        {
            "_id": USER_ID,
            "access_token_encrypted": encrypt_token("expired-access-token", cfg),
            "access_token_expires_at": NOW - timedelta(seconds=1),
            "refresh_token_encrypted": encrypt_token("stored-refresh-token", cfg),
            "refresh_expires_at": NOW + timedelta(days=2),
            "needs_reauth": False,
        }
    )

    async def refresh_handler(request: httpx.Request) -> httpx.Response:
        form = request.content.decode("ascii")
        assert "refresh_token=stored-refresh-token" in form
        assert "client_secret=test-client-secret" in form
        return httpx.Response(200, json={"access_token": "refreshed-access-token", "expires_in": 3600})

    pages = FakeEvents(pages=[{"items": [{"id": "after-refresh"}]}])
    gateway = GoogleCalendarGateway(
        users,
        cfg,
        service_factory=lambda token: (
            FakeService(pages)
            if token == "refreshed-access-token"
            else pytest.fail("Calendar API received an expired access token")
        ),
        now_fn=lambda: NOW,
        token_transport=httpx.MockTransport(refresh_handler),
    )

    assert run(gateway.list_events(USER_ID, START, END)) == [{"id": "after-refresh"}]
    saved_user = users.find_one({"_id": USER_ID})
    assert decrypt_token(saved_user["access_token_encrypted"], cfg) == "refreshed-access-token"
    assert saved_user["access_token_expires_at"] > NOW


def test_calendar_401_forces_one_refresh_and_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls = install_token_stub(monkeypatch)
    pages = FakeEvents(
        pages=[{"items": [{"id": "retried"}]}],
        errors=[HttpError(Response({"status": 401}), b"invalid credentials")],
    )
    factory_tokens: list[str] = []

    def service_factory(token: str) -> FakeService:
        factory_tokens.append(token)
        return FakeService(pages)

    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=service_factory,
        now_fn=lambda: NOW,
    )

    assert run(gateway.list_events(USER_ID, START, END)) == [{"id": "retried"}]
    assert len(token_calls) == 2
    assert factory_tokens == ["fresh-access-token", "fresh-access-token"]


def test_invalid_grant_during_gateway_refresh_requires_reauthentication() -> None:
    cfg = token_settings()
    users = mongomock.MongoClient(tz_aware=True).db.users
    users.insert_one(
        {
            "_id": USER_ID,
            "access_token_encrypted": encrypt_token("expired-access-token", cfg),
            "access_token_expires_at": NOW - timedelta(seconds=1),
            "refresh_token_encrypted": encrypt_token("revoked-refresh-token", cfg),
            "refresh_expires_at": NOW + timedelta(days=2),
            "needs_reauth": False,
        }
    )

    async def revoked_refresh(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    gateway = GoogleCalendarGateway(
        users,
        cfg,
        service_factory=lambda _: pytest.fail("Calendar API should not run after invalid_grant"),
        now_fn=lambda: NOW,
        token_transport=httpx.MockTransport(revoked_refresh),
    )

    with pytest.raises(ReauthRequired, match="reauth_required"):
        run(gateway.list_events(USER_ID, START, END))
    saved_user = users.find_one({"_id": USER_ID})
    assert saved_user["needs_reauth"] is True
    assert "refresh_token_encrypted" not in saved_user


@pytest.mark.parametrize(
    ("status", "error_type"),
    [
        (401, ReauthRequired),
        (403, CalendarPermissionError),
        (404, CalendarUnavailableError),
        (429, CalendarProviderUnavailableError),
        (503, CalendarProviderUnavailableError),
        (400, CalendarProviderResponseError),
    ],
)
def test_google_http_errors_are_mapped_without_leaking_provider_details(
    monkeypatch: pytest.MonkeyPatch, status: int, error_type: type[Exception]
) -> None:
    install_token_stub(monkeypatch)
    error_count = 2 if status == 401 else 1
    events = FakeEvents(
        errors=[HttpError(Response({"status": status}), b"private google response") for _ in range(error_count)]
    )
    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=lambda _: FakeService(events),
        now_fn=lambda: NOW,
    )

    with pytest.raises(error_type) as raised:
        run(gateway.list_events(USER_ID, START, END))
    assert "private google response" not in str(raised.value)


def test_network_failure_is_safely_mapped(monkeypatch: pytest.MonkeyPatch) -> None:
    install_token_stub(monkeypatch)
    events = FakeEvents(errors=[OSError("private transport detail")])
    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=lambda _: FakeService(events),
        now_fn=lambda: NOW,
    )
    with pytest.raises(CalendarProviderUnavailableError, match="google_calendar_unavailable"):
        run(gateway.list_events(USER_ID, START, END))


def test_missing_calendar_configuration_fails_before_token_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls = install_token_stub(monkeypatch)
    gateway = GoogleCalendarGateway(mongomock.MongoClient().db.users, settings(" "), now_fn=lambda: NOW)
    with pytest.raises(CalendarConfigurationError, match="SHARED_CALENDAR_ID"):
        run(gateway.list_events(USER_ID, START, END))
    assert token_calls == []


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (datetime(2026, 1, 5), END),
        (START, datetime(2026, 1, 6)),
        (END, START),
        (START, START),
    ],
)
def test_invalid_event_window_is_rejected_before_authentication(
    monkeypatch: pytest.MonkeyPatch, start: datetime, end: datetime
) -> None:
    token_calls = install_token_stub(monkeypatch)
    gateway = GoogleCalendarGateway(mongomock.MongoClient().db.users, settings(), now_fn=lambda: NOW)
    with pytest.raises(ValueError):
        run(gateway.list_events(USER_ID, start, end))
    assert token_calls == []


def test_repeated_page_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    install_token_stub(monkeypatch)
    events = FakeEvents(
        pages=[{"items": [], "nextPageToken": "same"}, {"items": [], "nextPageToken": "same"}]
    )
    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=lambda _: FakeService(events),
        now_fn=lambda: NOW,
    )
    with pytest.raises(CalendarProviderResponseError, match="invalid_google_calendar_pagination"):
        run(gateway.list_events(USER_ID, START, END))


def test_gateway_supports_create_get_patch_and_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    install_token_stub(monkeypatch)
    events = FakeEvents(
        pages=[
            {"id": "created1", "summary": "Created"},
            {"id": "event1", "summary": "Existing"},
            {"id": "event1", "summary": "Changed"},
            None,
        ]
    )
    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=lambda _: FakeService(events),
        now_fn=lambda: NOW,
    )
    body = {"summary": "Created", "start": {"dateTime": START.isoformat()}, "end": {"dateTime": END.isoformat()}}

    created = run(gateway.create_event(USER_ID, body))
    fetched = run(gateway.get_event(USER_ID, "event1"))
    updated = run(gateway.update_event(USER_ID, "event1", {"summary": "Changed"}))
    assert run(gateway.delete_event(USER_ID, "event1")) is None

    assert created["id"] == "created1"
    assert fetched["summary"] == "Existing"
    assert updated["summary"] == "Changed"
    assert [operation for operation, _ in events.operations] == ["insert", "get", "patch", "delete"]
    for _, kwargs in events.operations:
        assert kwargs["calendarId"] == "shared@example.test"
    assert events.operations[0][1]["body"] == body
    assert events.operations[0][1]["sendUpdates"] == "none"
    assert events.operations[2][1]["eventId"] == "event1"
    assert events.operations[2][1]["sendUpdates"] == "none"


def test_gateway_rejects_invalid_event_ids_before_token_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls = install_token_stub(monkeypatch)
    gateway = GoogleCalendarGateway(mongomock.MongoClient().db.users, settings(), now_fn=lambda: NOW)
    with pytest.raises(ValueError, match="invalid_event_id"):
        run(gateway.get_event(USER_ID, "../event"))
    assert token_calls == []


def test_event_not_found_is_distinct_from_calendar_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    install_token_stub(monkeypatch)
    events = FakeEvents(errors=[HttpError(Response({"status": 404}), b"not found")])
    gateway = GoogleCalendarGateway(
        mongomock.MongoClient().db.users,
        settings(),
        service_factory=lambda _: FakeService(events),
        now_fn=lambda: NOW,
    )
    with pytest.raises(gateway_module.CalendarEventNotFoundError, match="calendar_event_not_found"):
        run(gateway.get_event(USER_ID, "event1"))
