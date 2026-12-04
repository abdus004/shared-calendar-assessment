"""ASGI middleware for /mcp path normalization and database-backed bearer auth."""

import json
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.security.mcp_keys import (
    McpAuthUnavailable,
    McpAuthServiceProtocol,
    reset_current_mcp_principal,
    set_current_mcp_principal,
)

DEFAULT_MAX_MCP_REQUEST_BODY_BYTES = 1_048_576
MAX_MCP_EMPTY_BODY_CHUNKS = 1024

_AUDIT_METHODS = frozenset(
    {
        "initialize",
        "notifications/initialized",
        "notifications/cancelled",
        "ping",
        "tools/list",
        "tools/call",
        "resources/list",
        "resources/read",
        "prompts/list",
        "prompts/get",
    }
)
_AUDIT_TOOLS = frozenset(
    {
        "ping",
        "whoami",
        "get_current_time",
        "list_events",
        "create_event",
        "update_event",
        "delete_event",
        "suggest_slots",
    }
)


def _is_mcp_path(path: str) -> bool:
    """Return True when the request targets /mcp or any path beneath /mcp/."""
    return path == "/mcp" or path.startswith("/mcp/")


class McpPathNormalizerMiddleware:
    """Rewrite exact /mcp requests to /mcp/ in-process to avoid HTTP redirects."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("path") == "/mcp":
            scope = dict(scope)
            scope["path"] = "/mcp/"
            if scope.get("raw_path") == b"/mcp":
                scope["raw_path"] = b"/mcp/"
        await self.app(scope, receive, send)


class McpBearerAuthMiddleware:
    """Authenticate every MCP HTTP request and expose only the resolved principal."""

    def __init__(
        self,
        app: ASGIApp,
        auth_service: McpAuthServiceProtocol,
        *,
        body_reader: Callable[..., Awaitable[tuple[bytes, Receive]]] | None = None,
        max_request_body_bytes: int = DEFAULT_MAX_MCP_REQUEST_BODY_BYTES,
    ) -> None:
        if max_request_body_bytes <= 0:
            raise ValueError("max_request_body_bytes must be positive")
        self.app = app
        self.auth_service = auth_service
        self.body_reader = body_reader or _read_request_body
        self.max_request_body_bytes = max_request_body_bytes

    async def _reject(
        self, scope: Scope, receive: Receive, send: Send, status_code: int, message: str
    ) -> None:
        response = JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    400: "bad_request",
                    401: "unauthorized",
                    413: "request_too_large",
                    503: "service_unavailable",
                }.get(status_code, "request_rejected"),
                "message": message,
            },
            headers={"WWW-Authenticate": "Bearer"} if status_code == 401 else None,
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and _is_mcp_path(scope.get("path", "")):
            raw_headers = scope.get("headers", [])
            authorization_values = [value for name, value in raw_headers if name.lower() == b"authorization"]
            if len(authorization_values) > 1:
                await self._reject(scope, receive, send, 400, "Multiple Authorization headers are not allowed")
                return
            try:
                declared_length = _declared_content_length(raw_headers, self.max_request_body_bytes)
            except RequestBodyTooLarge:
                await self._reject(scope, receive, send, 413, "MCP request body exceeds the configured limit")
                return
            except MalformedRequestBody:
                await self._reject(scope, receive, send, 400, "Malformed MCP request body headers")
                return
            headers = Headers(scope=scope)
            try:
                principal = self.auth_service.authenticate(headers.get("authorization"))
            except McpAuthUnavailable:
                await self._reject(scope, receive, send, 503, "MCP authentication is temporarily unavailable")
                return
            if principal is None:
                await self._reject(scope, receive, send, 401, "Missing or invalid MCP bearer token")
                return

            try:
                body, replay_receive = await self.body_reader(
                    receive,
                    max_bytes=self.max_request_body_bytes,
                    declared_length=declared_length,
                )
            except RequestBodyTooLarge:
                await self._reject(scope, receive, send, 413, "MCP request body exceeds the configured limit")
                return
            except MalformedRequestBody:
                await self._reject(scope, receive, send, 400, "Malformed MCP request body")
                return
            scope = dict(scope)
            scope_state = dict(scope.get("state", {}))
            scope_state["mcp_principal"] = principal
            scope["state"] = scope_state
            try:
                self.auth_service.record_audit(principal, _audit_action(body))
            except McpAuthUnavailable:
                await self._reject(scope, replay_receive, send, 503, "MCP audit store is temporarily unavailable")
                return

            principal_token = set_current_mcp_principal(principal)
            try:
                await self.app(scope, replay_receive, send)
            finally:
                reset_current_mcp_principal(principal_token)
            return
        await self.app(scope, receive, send)


class RequestBodyTooLarge(ValueError):
    """Raised as soon as streamed MCP request bytes exceed the configured cap."""


class MalformedRequestBody(ValueError):
    """Raised for invalid or inconsistent content-length headers/body streams."""


def _declared_content_length(headers: list[tuple[bytes, bytes]], max_bytes: int) -> int | None:
    values = [value for name, value in headers if name.lower() == b"content-length"]
    transfer_encoding = [value for name, value in headers if name.lower() == b"transfer-encoding"]
    if len(values) > 1 or (values and transfer_encoding):
        raise MalformedRequestBody
    if not values:
        return None
    raw = values[0]
    if not raw or not raw.isdigit():
        raise MalformedRequestBody
    length = int(raw)
    if length > max_bytes:
        raise RequestBodyTooLarge
    return length


async def _read_request_body(
    receive: Receive,
    *,
    max_bytes: int = DEFAULT_MAX_MCP_REQUEST_BODY_BYTES,
    declared_length: int | None = None,
) -> tuple[bytes, Receive]:
    """Bound body memory while reading, then replay it for MCP without logging payloads."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    body_buffer = bytearray()
    total_bytes = 0
    empty_chunk_count = 0
    while True:
        message = await receive()
        if message["type"] == "http.request":
            chunk = message.get("body", b"")
            if not chunk:
                empty_chunk_count += 1
                if empty_chunk_count > MAX_MCP_EMPTY_BODY_CHUNKS:
                    raise MalformedRequestBody
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise RequestBodyTooLarge
            body_buffer.extend(chunk)
            if not message.get("more_body", False):
                break
        elif message["type"] == "http.disconnect":
            raise MalformedRequestBody
        else:
            raise MalformedRequestBody

    if declared_length is not None and total_bytes != declared_length:
        raise MalformedRequestBody

    body = bytes(body_buffer)
    replayed = False

    async def replay_receive() -> dict[str, Any]:
        nonlocal replayed
        if not replayed:
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return body, replay_receive


def _audit_action(body: bytes) -> str:
    """Extract only a method/tool label; never persist client arguments or headers."""
    try:
        message = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "mcp_request"
    if not isinstance(message, dict):
        return "mcp_request"
    method = message.get("method")
    if not isinstance(method, str):
        return "mcp_request"
    if method not in _AUDIT_METHODS:
        return "mcp_request"
    if method == "tools/call":
        params = message.get("params")
        tool_name = params.get("name") if isinstance(params, dict) else None
        return tool_name if isinstance(tool_name, str) and tool_name in _AUDIT_TOOLS else "unknown_tool"
    return method
