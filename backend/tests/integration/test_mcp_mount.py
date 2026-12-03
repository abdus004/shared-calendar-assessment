"""Integration tests for FastAPI /health and stateless Streamable HTTP /mcp mount."""

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from app.config import Settings
from app.main import app, create_app

MCP_HEADERS = {
    "Authorization": "Bearer mcp_test_key_12345",
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _run(coro: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(coro())


def test_health_endpoint() -> None:
    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                resp = await client.get("/health")
                assert resp.status_code == 200
                assert resp.json() == {"status": "ok"}

    _run(scenario)


def test_mcp_requires_temp_bearer_format() -> None:
    async def scenario() -> None:
        test_app = create_app(Settings())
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

    _run(scenario)


def test_mcp_initialize_list_and_ping_without_redirect() -> None:
    async def scenario() -> None:
        test_app = create_app(Settings())
        async with test_app.router.lifespan_context(test_app):
            transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                follow_redirects=False,
            ) as client:
                init_resp = await client.post(
                    "/mcp",
                    headers=MCP_HEADERS,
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
                    headers=MCP_HEADERS,
                    json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                )
                assert list_resp.status_code == 200
                assert list_resp.history == []
                tool_names = [t["name"] for t in list_resp.json()["result"]["tools"]]
                assert "ping" in tool_names

                call_resp = await client.post(
                    "/mcp",
                    headers=MCP_HEADERS,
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

    _run(scenario)


def test_mcp_allowed_hosts_configuration() -> None:
    async def scenario() -> None:
        restricted_app = create_app(Settings(mcp_allowed_hosts="backend.vercel.app"))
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
                    headers=MCP_HEADERS,
                    json=payload,
                )
                assert blocked.status_code == 421

                allowed = await client.post(
                    "http://backend.vercel.app/mcp",
                    headers=MCP_HEADERS,
                    json=payload,
                )
                assert allowed.status_code == 200

    _run(scenario)
