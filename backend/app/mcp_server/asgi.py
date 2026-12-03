"""ASGI middleware for /mcp path normalization and temporary bearer format auth."""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


def _is_mcp_path(path: str) -> bool:
    """Return True when the request targets /mcp or any path beneath /mcp/."""
    return path == "/mcp" or path.startswith("/mcp/")


def _has_valid_temp_bearer_format(authorization: str | None) -> bool:
    """Temporary G1a format-only check: require 'Bearer mcp_<non-empty>'."""
    if not authorization:
        return False
    scheme, sep, token = authorization.partition(" ")
    if sep != " " or scheme.lower() != "bearer":
        return False
    token = token.strip()
    if not token.startswith("mcp_") or len(token) <= len("mcp_"):
        return False
    return not any(ch.isspace() for ch in token)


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


class TempMcpBearerAuthMiddleware:
    """Temporary G1a middleware enforcing MCP bearer key format (replaced at G1)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and _is_mcp_path(scope.get("path", "")):
            headers = Headers(scope=scope)
            if not _has_valid_temp_bearer_format(headers.get("authorization")):
                response = JSONResponse(
                    status_code=401,
                    content={
                        "error": "unauthorized",
                        "message": "Missing or invalid MCP bearer token",
                    },
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
