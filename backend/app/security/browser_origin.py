"""Same-origin validation for state-changing browser API requests."""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class BrowserOriginMiddleware:
    """Require the configured frontend Origin on non-GET /api requests."""

    def __init__(self, app: ASGIApp, frontend_origin: str) -> None:
        self.app = app
        self.frontend_origin = frontend_origin.rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        if scope.get("method") == "GET":
            await self.app(scope, receive, send)
            return
        origins = [value.decode("latin-1") for name, value in scope.get("headers", []) if name.lower() == b"origin"]
        if not self.frontend_origin or len(origins) != 1 or origins[0].rstrip("/") != self.frontend_origin:
            response = JSONResponse({"detail": "origin_forbidden"}, status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
