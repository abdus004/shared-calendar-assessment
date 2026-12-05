"""In-process MCP-to-FastAPI client with bearer forwarding and safe errors."""

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx
from mcp.server.fastmcp import Context
from starlette.requests import Request

from app.config import Settings
from app.security.mcp_keys import get_current_mcp_principal


class McpBackendClient:
    """Call the existing API routes in-process; the API revalidates the MCP key."""

    def __init__(self, settings: Settings, app_provider: Callable[[], Any]) -> None:
        self._settings = settings
        self._app_provider = app_provider

    async def request(
        self,
        ctx: Context,
        method: str,
        path: str,
        *,
        params: dict[str, str | int] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        principal = get_current_mcp_principal()
        request = ctx.request_context.request
        if principal is None or not isinstance(request, Request):
            return _tool_error("authentication_required", "A verified MCP identity is required.")

        authorization = request.headers.get("authorization")
        if not authorization:
            return _tool_error("authentication_required", "A verified MCP bearer credential is required.")

        headers = {"Authorization": authorization, "Accept": "application/json"}
        if method.upper() != "GET":
            if not self._settings.frontend_origin:
                return _tool_error("service_unavailable", "The API origin configuration is unavailable.")
            # Server configuration satisfies the API's Origin check; caller input is never trusted.
            headers["Origin"] = self._settings.frontend_origin

        try:
            transport = httpx.ASGITransport(app=self._app_provider())
            async with httpx.AsyncClient(
                transport=transport,
                base_url=str(request.base_url).rstrip("/"),
                follow_redirects=False,
                timeout=15.0,
            ) as client:
                response = await client.request(
                    method,
                    path,
                    params=params,
                    json=payload,
                    headers=headers,
                )
        except (httpx.HTTPError, RuntimeError):
            return _tool_error("service_unavailable", "The calendar API is temporarily unavailable.")

        if response.status_code == 204:
            return {"ok": True, "data": None}
        try:
            body = response.json()
        except ValueError:
            body = None

        if 200 <= response.status_code < 300:
            return {"ok": True, "data": body}
        return _api_error(response.status_code, body)


def _tool_error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message}


def _api_error(status_code: int, body: Any) -> dict[str, Any]:
    detail = body.get("detail") if isinstance(body, dict) else None
    if status_code == 409 and isinstance(body, dict) and body.get("error") == "conflict":
        # Preserve the backend's authoritative conflict details and alternatives verbatim.
        return {"ok": False, "status": 409, **body}
    if status_code == 401:
        code = detail if detail in {"reauth_required", "authentication_required"} else "unauthorized"
        message = (
            "Google sign-in is required again for this account."
            if code == "reauth_required"
            else "The MCP credential is not authorized for this request."
        )
    elif status_code == 403:
        code, message = "forbidden", "The authenticated user does not have permission for this operation."
    elif status_code == 404:
        code = detail if detail in {"event_not_found", "calendar_unavailable"} else "not_found"
        message = "The requested calendar event or calendar was not found."
    elif status_code == 422:
        if detail == "all_day_not_editable":
            code, message = "all_day_not_editable", "All-day events cannot be updated; deletion is supported."
        else:
            code, message = "invalid_request", "The calendar API rejected the supplied event data."
    elif status_code == 502:
        code, message = "provider_unavailable", "Google Calendar could not complete the request."
    elif status_code == 503:
        code = detail if detail in {"calendar_busy", "calendar_lock_unavailable"} else "service_unavailable"
        message = "The calendar service is temporarily unavailable; retry after checking the current calendar."
    else:
        code, message = "request_failed", "The calendar API could not complete the request."
    return _tool_error(code, message) | {"status": status_code}


def event_path(event_id: str) -> str:
    """Build an escaped existing event route, rejecting empty identifiers."""
    if not event_id.strip():
        raise ValueError("event_id is required")
    return f"/api/events/{quote(event_id, safe='')}"
