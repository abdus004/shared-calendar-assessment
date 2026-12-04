"""Integration tests for FastAPI /health and stateless Streamable HTTP /mcp mount."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx
import mongomock

from app.config import Settings
from app.main import create_app
from app.security.mcp_keys import MongoMcpAuthService, issue_mcp_key

TEST_NOW = datetime(2026, 1, 1, tzinfo=UTC)
TEST_PEPPER = "unit-test-pepper-value-at-least-32-bytes"
TEST_EMAIL = "alice@example.test"


def _test_auth(settings: Settings | None = None):
    cfg = settings or Settings(_env_file=None, mcp_key_pepper=TEST_PEPPER, allowed_emails=TEST_EMAIL)
    client = mongomock.MongoClient(tz_aware=True)
    database = client["test_shared_calendar"]
    user_id = database["users"].insert_one(
        {"email": TEST_EMAIL, "google_sub": "google-sub-1", "disabled": False}
    ).inserted_id
    issued = issue_mcp_key(
        TEST_EMAIL,
        "unit-test",
        database["users"],
        database["mcp_credentials"],
        pepper=TEST_PEPPER,
        allowed_emails=frozenset({TEST_EMAIL}),
        now=TEST_NOW,
        key_id_factory=lambda: "0123456789abcdef",
        secret_bytes_factory=lambda size: b"x" * size,
    )
    service = MongoMcpAuthService(
        cfg,
        database_provider=lambda _settings: database,
        now_fn=lambda: TEST_NOW,
    )
    return service, issued.plaintext_key, database, user_id


def _mcp_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }


def _run(coro: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(coro())


def test_health_endpoint() -> None:
    async def scenario() -> None:
        settings = Settings(_env_file=None, mcp_key_pepper=TEST_PEPPER)
        database = mongomock.MongoClient(tz_aware=True)["isolated_health_test"]
        database_provider_calls: list[Settings] = []

        def isolated_database_provider(cfg: Settings):
            database_provider_calls.append(cfg)
            return database

        auth_service = MongoMcpAuthService(settings, database_provider=isolated_database_provider)
        test_app = create_app(settings, mcp_auth_service=auth_service)
        async with test_app.router.lifespan_context(test_app):
            transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                resp = await client.get("/health")
                assert resp.status_code == 200
                assert resp.json() == {"status": "ok"}
        assert len(database_provider_calls) == 1
        assert "key_id_1" in database["mcp_credentials"].index_information()

    _run(scenario)


def test_mcp_requires_valid_database_credential() -> None:
    async def scenario() -> None:
        service, token, _, _ = _test_auth()
        settings = Settings(_env_file=None, mcp_key_pepper=TEST_PEPPER, allowed_emails=TEST_EMAIL)
        test_app = create_app(settings, mcp_auth_service=service)
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "0.1.0"},
            },
        }
        async with test_app.router.lifespan_context(test_app):
            transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                missing = await client.post("/mcp", json=init_payload)
                assert missing.status_code == 401

                for bad_header in (
                    "Basic dGVzdDp0ZXN0",
                    "Bearer wrong_prefix",
                    "Bearer mcp_",
                    "Bearer mcp_has space",
                    "Bearer mcp_ffffffffffffffff_" + "y" * 43,
                ):
                    bad = await client.post(
                        "/mcp/",
                        json=init_payload,
                        headers={
                            "Authorization": bad_header,
                            "Accept": "application/json, text/event-stream",
                        },
                    )
                    assert bad.status_code == 401

                valid = await client.post(
                    "/mcp/",
                    json=init_payload,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
                )
                assert valid.status_code == 200

    _run(scenario)


def test_mcp_initialize_list_and_ping_without_redirect() -> None:
    async def scenario() -> None:
        settings = Settings(_env_file=None, mcp_key_pepper=TEST_PEPPER, allowed_emails=TEST_EMAIL)
        service, token, database, user_id = _test_auth(settings)
        test_app = create_app(settings, mcp_auth_service=service)
        async with test_app.router.lifespan_context(test_app):
            transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                follow_redirects=False,
            ) as client:
                init_resp = await client.post(
                    "/mcp",
                    headers=_mcp_headers(token),
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-03-26",
                            "capabilities": {},
                            "clientInfo": {"name": "pytest", "version": "0.1.0"},
                        },
                    },
                )
                assert init_resp.status_code == 200
                assert init_resp.history == []
                init_data = init_resp.json()
                assert init_data["result"]["serverInfo"]["name"] == "shared-calendar"

                list_resp = await client.post(
                    "/mcp",
                    headers=_mcp_headers(token),
                    json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                )
                assert list_resp.status_code == 200
                assert list_resp.history == []
                tool_names = [t["name"] for t in list_resp.json()["result"]["tools"]]
                assert "ping" in tool_names
                assert "whoami" in tool_names

                call_resp = await client.post(
                    "/mcp",
                    headers=_mcp_headers(token),
                    json={
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "ping", "arguments": {}},
                    },
                )
                assert call_resp.status_code == 200
                assert call_resp.history == []
                content = call_resp.json()["result"]["content"]
                assert any(item.get("text") == "pong" for item in content)

                identity_resp = await client.post(
                    "/mcp",
                    headers=_mcp_headers(token),
                    json={
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "whoami", "arguments": {}},
                    },
                )
                assert identity_resp.status_code == 200
                identity_result = identity_resp.json()["result"]
                identity_text = " ".join(item.get("text", "") for item in identity_result["content"])
                assert TEST_EMAIL in identity_text

                spoofed_identity = await client.post(
                    "/mcp",
                    headers={**_mcp_headers(token), "X-User": "attacker@example.test"},
                    json={
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {"name": "whoami", "arguments": {"email": "attacker@example.test"}},
                    },
                )
                assert spoofed_identity.status_code == 200
                spoofed_result = spoofed_identity.json()["result"]
                if spoofed_result.get("isError"):
                    assert "attacker@example.test" not in str(spoofed_result)
                else:
                    spoofed_text = " ".join(item.get("text", "") for item in spoofed_result["content"])
                    assert TEST_EMAIL in spoofed_text
                    assert "attacker@example.test" not in spoofed_text

                audit_rows = list(database["mcp_audit"].find({"user": str(user_id)}))
                assert audit_rows
                assert any(row["tool"] == "ping" for row in audit_rows)
                assert all(token not in str(row) for row in audit_rows)

    _run(scenario)


def test_mcp_allowed_hosts_configuration() -> None:
    async def scenario() -> None:
        settings = Settings(
            _env_file=None,
            mcp_allowed_hosts="backend.vercel.app",
            mcp_key_pepper=TEST_PEPPER,
            allowed_emails=TEST_EMAIL,
        )
        service, token, _, _ = _test_auth(settings)
        restricted_app = create_app(settings, mcp_auth_service=service)
        headers = _mcp_headers(token)
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {},
        }
        async with restricted_app.router.lifespan_context(restricted_app):
            transport = httpx.ASGITransport(app=restricted_app)
            async with httpx.AsyncClient(transport=transport) as client:
                blocked = await client.post(
                    "http://evil.example/mcp",
                    headers=headers,
                    json=payload,
                )
                assert blocked.status_code == 421

                allowed = await client.post(
                    "http://backend.vercel.app/mcp",
                    headers=headers,
                    json=payload,
                )
                assert allowed.status_code == 200

    _run(scenario)


def test_session_cookie_does_not_authenticate_mcp() -> None:
    async def scenario() -> None:
        settings = Settings(_env_file=None, mcp_key_pepper=TEST_PEPPER, allowed_emails=TEST_EMAIL)
        service, _, _, _ = _test_auth(settings)
        test_app = create_app(settings, mcp_auth_service=service)
        async with test_app.router.lifespan_context(test_app):
            transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                response = await client.post(
                    "/mcp",
                    headers={"Cookie": "session=not-an-mcp-key", "Accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
                assert response.status_code == 401
                browser_route = await client.post("/auth/logout", headers=_mcp_headers("mcp_0123456789abcdef_" + "s" * 43))
                assert browser_route.status_code == 404  # No browser auth routes exist before T-006.

    _run(scenario)
