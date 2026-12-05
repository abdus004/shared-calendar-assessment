from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import mongomock
import pytest

from app.config import Settings
from app.main import create_app
from app.routers import events as events_module
from app.security.mcp_keys import MongoMcpAuthService, issue_mcp_key
from app.services.calendar_gateway import CalendarEventNotFoundError, CalendarProviderUnavailableError

PEPPER = "test-mcp-pepper-value-longer-than-32-bytes"
IST = ZoneInfo("Asia/Kolkata")
NOW = datetime.now(UTC)
TEST_DAY = (NOW.astimezone(IST).date() + timedelta(days=3)).isoformat()


class FakeGateway:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, Any]] = []
        self.emails = {"alice-id": "alice@example.test", "bob-id": "bob@example.test", "reader-id": "reader@example.test"}
        self.next_id = 1
        self.fail_create = False
        self.delay_create = False
        self.create_started = asyncio.Event()
        self.release_create = asyncio.Event()

    async def list_events(self, user_id: Any, start: datetime, end: datetime) -> list[dict[str, Any]]:
        self.calls.append(("list", user_id))
        return [dict(event) for event in self.events.values()]

    async def get_event(self, user_id: Any, event_id: str) -> dict[str, Any]:
        self.calls.append(("get", user_id))
        if event_id not in self.events:
            raise CalendarEventNotFoundError("event not found")
        return dict(self.events[event_id])

    async def create_event(self, user_id: Any, body: dict[str, Any]) -> dict[str, Any]:
        if self.delay_create:
            self.create_started.set()
            await self.release_create.wait()
        if self.fail_create:
            raise CalendarProviderUnavailableError("private provider details")
        event_id = f"event-{self.next_id}"
        self.next_id += 1
        event = {
            "id": event_id,
            "summary": body["summary"],
            "description": body.get("description"),
            "start": dict(body["start"]),
            "end": dict(body["end"]),
            "creator": {"email": self.emails[user_id]},
            "extendedProperties": body.get("extendedProperties", {"private": {}}),
            "status": "confirmed",
        }
        self.events[event_id] = event
        self.calls.append(("create", user_id))
        return dict(event)

    async def update_event(self, user_id: Any, event_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if event_id not in self.events:
            raise CalendarEventNotFoundError("event not found")
        for key in ("summary", "description", "start", "end", "extendedProperties"):
            if key in body:
                self.events[event_id][key] = body[key]
        self.calls.append(("update", user_id))
        return dict(self.events[event_id])

    async def delete_event(self, user_id: Any, event_id: str) -> None:
        if self.events.pop(event_id, None) is None:
            raise CalendarEventNotFoundError("event not found")
        self.calls.append(("delete", user_id))


def setup_app(monkeypatch):
    settings = Settings(
        _env_file=None,
        mcp_key_pepper=PEPPER,
        allowed_emails="alice@example.test,bob@example.test,reader@example.test",
        frontend_origin="http://testserver",
        shared_calendar_id="shared@example.test",
        calendar_tz="Asia/Kolkata",
    )
    db = mongomock.MongoClient(tz_aware=True).mcp_tools
    roles = {"alice-id": ("alice@example.test", "writer"), "bob-id": ("bob@example.test", "writer"), "reader-id": ("reader@example.test", "reader")}
    for user_id, (email, role) in roles.items():
        db.users.insert_one({"_id": user_id, "email": email, "google_sub": f"verified-{user_id}", "disabled": False, "access_role": role})
    tokens: dict[str, str] = {}
    for index, (user_id, (email, _role)) in enumerate(roles.items(), 1):
        issued = issue_mcp_key(
            email, "test", db.users, db.mcp_credentials, pepper=PEPPER,
            allowed_emails=frozenset(settings.allowed_emails_list), now=NOW,
            key_id_factory=lambda index=index: f"{index:016x}",
            secret_bytes_factory=lambda index=index: bytes([index]) * 32,
        )
        tokens[user_id] = issued.plaintext_key
    gateway = FakeGateway()
    monkeypatch.setattr(events_module, "get_database", lambda _settings: db)
    monkeypatch.setattr(events_module, "GoogleCalendarGateway", lambda *_args, **_kwargs: gateway)
    auth = MongoMcpAuthService(settings, database_provider=lambda _settings: db, now_fn=lambda: NOW)
    return create_app(settings, mcp_auth_service=auth), db, gateway, tokens


def call_result(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    for block in result.get("content", []):
        try:
            parsed = json.loads(block.get("text", ""))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise AssertionError(f"No structured MCP result: {result!r}")


async def call_tool(client: httpx.AsyncClient, token: str, call_id: int, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    response = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
        json={"jsonrpc": "2.0", "id": call_id, "method": "tools/call", "params": {"name": name, "arguments": args or {}}},
    )
    return call_result(response)


def test_mcp_tool_discovery_and_real_api_workflows(monkeypatch) -> None:
    app, db, gateway, tokens = setup_app(monkeypatch)
    alice, bob = tokens["alice-id"], tokens["bob-id"]

    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                discovered = await client.post(
                    "/mcp", headers={"Authorization": f"Bearer {alice}", "Accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
                tool_schemas = {tool["name"]: tool["inputSchema"] for tool in discovered.json()["result"]["tools"]}
                names = set(tool_schemas)
                assert names == {"ping", "whoami", "get_current_time", "list_events", "create_event", "update_event", "delete_event", "suggest_slots"}
                assert {"title", "start", "end", "time_zone"} <= set(tool_schemas["create_event"]["required"])
                assert {"event_id"} <= set(tool_schemas["update_event"]["required"])
                assert {"event_id"} <= set(tool_schemas["delete_event"]["required"])
                assert {"date", "duration_minutes"} <= set(tool_schemas["suggest_slots"]["required"])
                assert all(
                    "user_id" not in schema["properties"] and "email" not in schema["properties"]
                    for schema in tool_schemas.values()
                )

                ping = await call_tool(client, alice, 12, "ping")
                assert "pong" in str(ping)
                identity = await call_tool(client, bob, 13, "whoami")
                assert identity == {"user_id": "bob-id", "email": "bob@example.test"}

                now = await call_tool(client, alice, 2, "get_current_time")
                assert now["time_zone"] == "Asia/Kolkata"
                assert datetime.fromisoformat(now["datetime"]).utcoffset() is not None

                bad = await call_tool(client, alice, 3, "create_event", {
                    "title": "Invalid", "start": "2030-01-01T10:00:00", "end": "2030-01-01T11:00:00+05:30", "time_zone": "Asia/Kolkata",
                })
                assert bad["ok"] is False and bad["error"] == "invalid_request"
                assert not gateway.events

                day = datetime.fromisoformat(TEST_DAY).date()
                start = datetime.combine(day, time(11), IST)
                end = start + timedelta(hours=1)
                created = await call_tool(client, alice, 4, "create_event", {
                    "title": "Alice planning", "description": "Agenda", "start": start.isoformat(), "end": end.isoformat(), "time_zone": "Asia/Kolkata",
                })
                assert created["ok"] is True
                alice_event = created["data"]
                assert alice_event["created_by"] == "alice@example.test" and alice_event["is_mine"] is True

                listed = await call_tool(client, bob, 5, "list_events", {
                    "start": datetime.combine(day, time.min, IST).isoformat(),
                    "end": datetime.combine(day + timedelta(days=1), time.min, IST).isoformat(),
                })
                assert listed["ok"] is True and listed["data"]["count"] == 1
                assert listed["data"]["events"][0]["created_by"] == "alice@example.test"
                assert listed["data"]["events"][0]["is_mine"] is False

                conflict = await call_tool(client, bob, 6, "create_event", {
                    "title": "Overlap", "start": (start + timedelta(minutes=30)).isoformat(),
                    "end": (end + timedelta(minutes=30)).isoformat(), "time_zone": "Asia/Kolkata",
                })
                assert conflict["ok"] is False and conflict["error"] == "conflict"
                assert conflict["conflicts"][0]["owner_email"] == "alice@example.test"
                assert len(conflict["alternatives"]) >= 2 and len(gateway.events) == 1

                bob_event = await call_tool(client, bob, 7, "create_event", {
                    "title": "Bob planning", "start": (end + timedelta(hours=1)).isoformat(),
                    "end": (end + timedelta(hours=2)).isoformat(), "time_zone": "Asia/Kolkata",
                })
                assert bob_event["ok"] is True
                event_id = bob_event["data"]["id"]
                updated = await call_tool(client, alice, 8, "update_event", {"event_id": event_id, "title": "Edited by Alice"})
                assert updated["ok"] is True
                assert updated["data"]["created_by"] == "bob@example.test"
                assert updated["data"]["updated_by"] == "alice@example.test"

                suggestions = await call_tool(client, bob, 9, "suggest_slots", {"date": TEST_DAY, "duration_minutes": 30, "around": "09:00"})
                assert suggestions["ok"] is True
                assert suggestions["data"]["working_hours"]["time_zone"] == "Asia/Kolkata"

                removed = await call_tool(client, alice, 10, "delete_event", {"event_id": event_id})
                assert removed == {"ok": True, "data": None}
                repeated = await call_tool(client, alice, 11, "delete_event", {"event_id": event_id})
                assert repeated["ok"] is False and repeated["status"] == 404
                assert {user_id for operation, user_id in gateway.calls if operation in {"list", "create", "update", "delete"}} <= {"alice-id", "bob-id"}
                assert db.mcp_audit.count_documents({}) >= 10

    asyncio.run(scenario())


def test_mcp_api_user_revalidation_fails_closed_on_database_error(monkeypatch) -> None:
    app, db, _gateway, tokens = setup_app(monkeypatch)
    users = db.users
    original_find_one = users.find_one
    alice_lookups = 0

    def fail_router_revalidation(query, *args, **kwargs):
        nonlocal alice_lookups
        if query.get("_id") == "alice-id":
            alice_lookups += 1
            if alice_lookups == 3:
                from pymongo.errors import PyMongoError

                raise PyMongoError("sensitive database detail")
        return original_find_one(query, *args, **kwargs)

    users.find_one = fail_router_revalidation

    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                result = await call_tool(client, tokens["alice-id"], 31, "list_events")
                assert result["ok"] is False and result["error"] == "service_unavailable"
                assert result["status"] == 503
                assert "sensitive database detail" not in str(result)

    asyncio.run(scenario())


def test_concurrent_mcp_bookings_are_serialized_by_backend_lock(monkeypatch) -> None:
    app, db, gateway, tokens = setup_app(monkeypatch)
    gateway.delay_create = True

    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                day = datetime.fromisoformat(TEST_DAY).date()
                start = datetime.combine(day, time(14), IST)
                payload = {
                    "title": "Competing booking",
                    "start": start.isoformat(),
                    "end": (start + timedelta(minutes=30)).isoformat(),
                    "time_zone": "Asia/Kolkata",
                }
                alice_task = asyncio.create_task(call_tool(client, tokens["alice-id"], 21, "create_event", payload))
                await asyncio.wait_for(gateway.create_started.wait(), timeout=3)
                bob_task = asyncio.create_task(call_tool(client, tokens["bob-id"], 22, "create_event", payload))
                await asyncio.sleep(0.1)
                assert not bob_task.done()
                gateway.release_create.set()
                results = await asyncio.gather(alice_task, bob_task)
                assert sum(result.get("ok") is True for result in results) == 1
                assert sum(result.get("error") == "conflict" for result in results) == 1
                assert len(gateway.events) == 1
                assert db.locks.count_documents({}) == 0

    asyncio.run(scenario())


def test_mcp_tool_auth_permissions_and_provider_error_handling(monkeypatch) -> None:
    app, db, gateway, tokens = setup_app(monkeypatch)
    db.mcp_credentials.update_one({"key_id": tokens["alice-id"].split("_")[1]}, {"$set": {"expires_at": NOW - timedelta(seconds=1)}})
    db.mcp_credentials.update_one({"key_id": tokens["bob-id"].split("_")[1]}, {"$set": {"revoked_at": NOW}})
    reader, alice = tokens["reader-id"], tokens["alice-id"]

    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                for token in (alice, "mcp_0000000000000001_" + "x" * 43, tokens["bob-id"]):
                    denied = await client.post(
                        "/mcp", headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
                        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                    )
                    assert denied.status_code == 401

                start = datetime.combine(datetime.fromisoformat(TEST_DAY).date(), time(15), IST)
                denied_write = await call_tool(client, reader, 2, "create_event", {
                    "title": "Reader cannot write", "start": start.isoformat(),
                    "end": (start + timedelta(minutes=30)).isoformat(), "time_zone": "Asia/Kolkata",
                })
                assert denied_write["ok"] is False and denied_write["error"] == "forbidden"
                assert not gateway.events

                db.users.update_one({"_id": "reader-id"}, {"$set": {"access_role": "writer"}})
                gateway.events["all-day"] = {
                    "id": "all-day",
                    "summary": "All-day event",
                    "start": {"date": TEST_DAY},
                    "end": {"date": (datetime.fromisoformat(TEST_DAY).date() + timedelta(days=1)).isoformat()},
                    "status": "confirmed",
                }
                all_day_update = await call_tool(client, reader, 4, "update_event", {"event_id": "all-day", "title": "Not permitted"})
                assert all_day_update["ok"] is False and all_day_update["error"] == "all_day_not_editable"
                assert gateway.events["all-day"]["summary"] == "All-day event"

                gateway.fail_create = True
                provider_start = start + timedelta(days=1)
                provider_error = await call_tool(client, reader, 3, "create_event", {
                    "title": "Provider failure", "start": provider_start.isoformat(),
                    "end": (provider_start + timedelta(minutes=30)).isoformat(), "time_zone": "Asia/Kolkata",
                })
                assert provider_error["ok"] is False and provider_error["error"] == "provider_unavailable"
                assert "private provider details" not in str(provider_error)

    asyncio.run(scenario())
