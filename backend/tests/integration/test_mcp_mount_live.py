"""Live G1a checks for the deployed backend MCP mount."""

from __future__ import annotations

import os

import httpx
import pytest


BASE_URL = os.environ.get("MCP_TEST_BASE_URL", "").rstrip("/")
MCP_TEST_BEARER_TOKEN = os.environ.get("MCP_TEST_BEARER_TOKEN", "")
pytestmark = pytest.mark.skipif(
    not BASE_URL or not MCP_TEST_BEARER_TOKEN,
    reason="MCP_TEST_BASE_URL and a locally issued MCP_TEST_BEARER_TOKEN are required",
)

MCP_HEADERS = {
    "Authorization": f"Bearer {MCP_TEST_BEARER_TOKEN}",
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def test_deployed_health_and_stateless_mcp_mount() -> None:
    """Verify the live HTTPS origin, auth gate, no redirect, tool list, and ping."""
    assert BASE_URL.startswith("https://"), "MCP_TEST_BASE_URL must use HTTPS"
    timeout = httpx.Timeout(30.0)
    with httpx.Client(base_url=BASE_URL, follow_redirects=False, timeout=timeout) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        initialize = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-live", "version": "1.0"},
            },
        }
        missing_auth = client.post(
            "/mcp",
            headers={"Accept": "application/json, text/event-stream"},
            json=initialize,
        )
        assert missing_auth.status_code == 401
        assert missing_auth.history == []

        invalid_auth = client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Authorization": "Bearer invalid"},
            json=initialize,
        )
        assert invalid_auth.status_code == 401
        assert invalid_auth.history == []

        initialized = client.post("/mcp", headers=MCP_HEADERS, json=initialize)
        assert initialized.status_code == 200
        assert initialized.history == []
        assert initialized.json()["result"]["serverInfo"]["name"] == "shared-calendar"

        listed = client.post(
            "/mcp",
            headers=MCP_HEADERS,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert listed.status_code == 200
        assert listed.history == []
        tool_names = [item["name"] for item in listed.json()["result"]["tools"]]
        assert "ping" in tool_names

        ping = client.post(
            "/mcp",
            headers=MCP_HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "ping", "arguments": {}},
            },
        )
        assert ping.status_code == 200
        assert ping.history == []
        assert any(content.get("text") == "pong" for content in ping.json()["result"]["content"])
