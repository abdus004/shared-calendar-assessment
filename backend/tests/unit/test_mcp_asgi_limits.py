"""Bounded-body and header validation tests for the MCP ASGI gate."""

from __future__ import annotations

import asyncio
import pytest

from app.mcp_server.asgi import (
    MAX_MCP_EMPTY_BODY_CHUNKS,
    MalformedRequestBody,
    McpBearerAuthMiddleware,
    RequestBodyTooLarge,
    _read_request_body,
)
from app.security.mcp_keys import McpPrincipal


PRINCIPAL = McpPrincipal("0123456789abcdef", "user-1", "alice@example.test", "google-sub-1")


class AuthService:
    def __init__(self) -> None:
        self.authorization_values: list[str | None] = []

    def authenticate(self, authorization: str | None) -> McpPrincipal | None:
        self.authorization_values.append(authorization)
        return PRINCIPAL if authorization == "Bearer valid-token" else None

    def record_audit(self, principal: McpPrincipal, tool: str) -> None:
        return None


async def _invoke_middleware(body_chunks: list[tuple[bytes, bool]], headers: list[tuple[bytes, bytes]]):
    messages = [
        {"type": "http.request", "body": body, "more_body": more}
        for body, more in body_chunks
    ]
    status: list[int] = []

    async def receive():
        return messages.pop(0) if messages else {"type": "http.request", "body": b"", "more_body": False}

    async def downstream(scope, downstream_receive, send):
        await downstream_receive()
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def send(message):
        if message["type"] == "http.response.start":
            status.append(message["status"])

    service = AuthService()
    middleware = McpBearerAuthMiddleware(downstream, service, max_request_body_bytes=4)
    scope = {
        "type": "http",
        "path": "/mcp/",
        "raw_path": b"/mcp/",
        "headers": headers,
        "state": {},
    }
    await middleware(scope, receive, send)
    return status[0], service


def test_body_limit_accepts_exact_size_and_rejects_one_byte_over() -> None:
    async def scenario() -> None:
        async def exact_receive():
            return {"type": "http.request", "body": b"1234", "more_body": False}

        body, replay = await _read_request_body(exact_receive, max_bytes=4, declared_length=4)
        assert body == b"1234"
        assert (await replay())["body"] == b"1234"

        async def over_receive():
            return {"type": "http.request", "body": b"12345", "more_body": False}

        with pytest.raises(RequestBodyTooLarge):
            await _read_request_body(over_receive, max_bytes=4, declared_length=4)

    asyncio.run(scenario())


def test_many_non_empty_body_chunks_are_not_rejected_by_empty_chunk_guard() -> None:
    async def scenario() -> None:
        chunks = [b"x"] * (MAX_MCP_EMPTY_BODY_CHUNKS + 1)
        index = 0

        async def receive():
            nonlocal index
            body = chunks[index]
            index += 1
            return {
                "type": "http.request",
                "body": body,
                "more_body": index < len(chunks),
            }

        body, _ = await _read_request_body(
            receive,
            max_bytes=len(chunks),
            declared_length=len(chunks),
        )
        assert body == b"x" * len(chunks)

    asyncio.run(scenario())


def test_excessive_empty_chunks_are_rejected() -> None:
    async def scenario() -> None:
        chunk_count = MAX_MCP_EMPTY_BODY_CHUNKS + 1
        index = 0

        async def receive():
            nonlocal index
            index += 1
            return {
                "type": "http.request",
                "body": b"",
                "more_body": index < chunk_count,
            }

        with pytest.raises(MalformedRequestBody):
            await _read_request_body(receive, max_bytes=8, declared_length=0)

    asyncio.run(scenario())


def test_chunked_oversized_body_and_misleading_length_cannot_bypass_limit() -> None:
    async def scenario() -> None:
        headers = [(b"authorization", b"Bearer valid-token")]
        status, _ = await _invoke_middleware([(b"12", True), (b"345", False)], headers)
        assert status == 413

        misleading = headers + [(b"content-length", b"2")]
        status, _ = await _invoke_middleware([(b"12345", False)], misleading)
        assert status == 413

    asyncio.run(scenario())


def test_invalid_or_oversized_content_length_is_rejected_safely() -> None:
    async def scenario() -> None:
        auth = [(b"authorization", b"Bearer valid-token")]
        status, _ = await _invoke_middleware([(b"", False)], auth + [(b"content-length", b"nope")])
        assert status == 400
        status, _ = await _invoke_middleware([(b"", False)], auth + [(b"content-length", b"5")])
        assert status == 413
        duplicated = auth + [(b"content-length", b"0"), (b"content-length", b"0")]
        status, _ = await _invoke_middleware([(b"", False)], duplicated)
        assert status == 400

    asyncio.run(scenario())


def test_duplicate_and_missing_authorization_headers_are_rejected() -> None:
    async def scenario() -> None:
        duplicate = [
            (b"authorization", b"Bearer valid-token"),
            (b"authorization", b"Bearer another-token"),
        ]
        status, service = await _invoke_middleware([(b"{}", False)], duplicate)
        assert status == 400
        assert service.authorization_values == []

        status, service = await _invoke_middleware([(b"{}", False)], [])
        assert status == 401
        assert service.authorization_values == [None]

        status, service = await _invoke_middleware(
            [(b"1234", False)], [(b"authorization", b"Bearer valid-token"), (b"content-length", b"4")]
        )
        assert status == 204
        assert service.authorization_values == ["Bearer valid-token"]

    asyncio.run(scenario())
