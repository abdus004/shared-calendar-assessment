"""Thin MCP tools that delegate all calendar behavior to existing API routes."""

from datetime import UTC, date as Date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mcp.server.fastmcp import Context, FastMCP

from app.config import Settings, get_settings
from app.mcp_server.client import McpBackendClient, event_path
from app.security.mcp_keys import get_current_mcp_principal


def _invalid(message: str) -> dict[str, Any]:
    return {"ok": False, "error": "invalid_request", "message": message}


def _valid_zone(value: str) -> bool:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def _aware_iso(value: str, name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a UTC offset")
    return parsed


def register_tools(
    mcp: FastMCP,
    settings: Settings | None = None,
    app_provider: Any | None = None,
) -> None:
    """Register the stable identity tools and six calendar operations."""
    cfg = settings or get_settings()
    if app_provider is None:
        def app_provider() -> Any:
            # Lazy import avoids a main -> server -> tools -> main import cycle.
            from app.main import app

            return app

    backend = McpBackendClient(cfg, app_provider)

    @mcp.tool(description="Connectivity check. Returns pong and does not access calendar data.")
    def ping() -> str:
        """Return 'pong' to verify MCP mount connectivity."""
        return "pong"

    @mcp.tool(description="Return the current instant in the configured shared-calendar timezone.")
    def get_current_time() -> dict[str, str]:
        """Return an ISO-8601 timestamp with offset and the IANA timezone."""
        zone = ZoneInfo(cfg.calendar_tz)
        now = datetime.now(UTC).astimezone(zone)
        return {
            "datetime": now.isoformat(),
            "time_zone": zone.key,
            "utc_offset": now.strftime("%z"),
        }

    @mcp.tool(
        description=(
            "List events visible to the authenticated MCP user. Defaults to today through the "
            "next seven calendar days in the configured timezone. Supply both start and end as "
            "offset-aware ISO-8601 timestamps to choose another range. Google pagination is "
            "handled by the backend."
        )
    )
    async def list_events(
        ctx: Context,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        """List shared-calendar events; identity always comes from the bearer credential."""
        zone = ZoneInfo(cfg.calendar_tz)
        local_now = datetime.now(UTC).astimezone(zone)
        if start is None and end is None:
            range_start = datetime.combine(local_now.date(), time.min, zone)
            range_end = datetime.combine(local_now.date() + timedelta(days=7), time.min, zone)
        elif start is None or end is None:
            return _invalid("Provide both start and end, or omit both for the default seven-day range.")
        else:
            try:
                range_start = _aware_iso(start, "start")
                range_end = _aware_iso(end, "end")
            except ValueError as error:
                return _invalid(str(error))
        if range_end.astimezone(UTC) <= range_start.astimezone(UTC):
            return _invalid("end must be after start")
        response = await backend.request(
            ctx,
            "GET",
            "/api/events",
            params={"start": range_start.isoformat(), "end": range_end.isoformat()},
        )
        if response.get("ok") and isinstance(response.get("data"), list):
            events = response["data"]
            response["data"] = {"events": events, "count": len(events)}
        return response

    @mcp.tool(
        description=(
            "Create a timed event in the configured shared calendar. start and end must be "
            "offset-aware ISO-8601 timestamps; time_zone must be an IANA timezone. The backend "
            "enforces writer permission, conflicts, alternatives, and mutation locks."
        )
    )
    async def create_event(
        ctx: Context,
        title: str,
        start: str,
        end: str,
        time_zone: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create through the backend's validated, locked event service."""
        try:
            start_value = _aware_iso(start, "start")
            end_value = _aware_iso(end, "end")
        except ValueError as error:
            return _invalid(str(error))
        if end_value.astimezone(UTC) <= start_value.astimezone(UTC):
            return _invalid("end must be after start")
        if not title.strip():
            return _invalid("title must not be blank")
        if not _valid_zone(time_zone):
            return _invalid("time_zone must be a valid IANA timezone")
        payload: dict[str, Any] = {
            "title": title,
            "start": start_value.isoformat(),
            "end": end_value.isoformat(),
            "time_zone": time_zone,
        }
        if description is not None:
            payload["description"] = description
        return await backend.request(ctx, "POST", "/api/events", payload=payload)

    @mcp.tool(
        description=(
            "Update permitted fields on an existing timed event. Provide event_id and at least "
            "one of title, description, start, end, or time_zone. Time values must be "
            "offset-aware ISO-8601. All-day event updates are rejected by the backend."
        )
    )
    async def update_event(
        ctx: Context,
        event_id: str,
        title: str | None = None,
        description: str | None = None,
        start: str | None = None,
        end: str | None = None,
        time_zone: str | None = None,
    ) -> dict[str, Any]:
        """Patch an event; backend preserves creator attribution and performs conflict checks."""
        try:
            path = event_path(event_id)
            start_value = _aware_iso(start, "start") if start is not None else None
            end_value = _aware_iso(end, "end") if end is not None else None
        except ValueError as error:
            return _invalid(str(error))
        if (
            start_value is not None
            and end_value is not None
            and end_value.astimezone(UTC) <= start_value.astimezone(UTC)
        ):
            return _invalid("end must be after start")
        if time_zone is not None and not _valid_zone(time_zone):
            return _invalid("time_zone must be a valid IANA timezone")
        payload: dict[str, Any] = {}
        for field, value in (
            ("title", title),
            ("description", description),
            ("start", start_value.isoformat() if start_value is not None else None),
            ("end", end_value.isoformat() if end_value is not None else None),
            ("time_zone", time_zone),
        ):
            if value is not None:
                payload[field] = value
        if not payload:
            return _invalid("At least one update field is required.")
        if title is not None and not title.strip():
            return _invalid("title must not be blank")
        return await backend.request(ctx, "PATCH", path, payload=payload)

    @mcp.tool(
        description=(
            "Delete an event from the configured shared calendar. Confirm with the user before "
            "deleting an event created by another calendar member. The backend enforces write "
            "permissions and the existing lock policy."
        )
    )
    async def delete_event(ctx: Context, event_id: str) -> dict[str, Any]:
        """Delete through the backend's permission-checked locked service."""
        try:
            path = event_path(event_id)
        except ValueError as error:
            return _invalid(str(error))
        return await backend.request(ctx, "DELETE", path)

    @mcp.tool(
        description=(
            "Suggest free times on a calendar date. Uses the shared calendar's availability, "
            "09:00-18:00 working hours, configured grid and timezone. around is local HH:MM; "
            "the backend returns only checked alternatives and any next-day suggestions."
        )
    )
    async def suggest_slots(
        ctx: Context,
        date: str,
        duration_minutes: int,
        around: str | None = None,
    ) -> dict[str, Any]:
        """Delegate availability calculation to the existing slot service."""
        try:
            requested_date = Date.fromisoformat(date)
        except (TypeError, ValueError):
            return _invalid("date must use YYYY-MM-DD")
        if not 0 < duration_minutes <= 1440:
            return _invalid("duration_minutes must be between 1 and 1440")
        if around is not None:
            try:
                if len(around) != 5 or time.fromisoformat(around).tzinfo is not None:
                    raise ValueError
                parsed_time = time.fromisoformat(around)
            except (TypeError, ValueError):
                return _invalid("around must use local HH:MM")
            if parsed_time.second or parsed_time.microsecond:
                return _invalid("around must use local HH:MM")
        params: dict[str, str | int] = {
            "date": requested_date.isoformat(),
            "duration_minutes": duration_minutes,
        }
        if around is not None:
            params["around"] = around
        return await backend.request(ctx, "GET", "/api/slots/suggest", params=params)

    @mcp.tool(description="Return the authenticated MCP credential's user identity.")
    def whoami(ctx: Context) -> dict[str, str]:
        """Return the identity resolved from the authenticated MCP credential."""
        del ctx  # FastMCP injects this context; identity is request-scoped middleware state.
        principal = get_current_mcp_principal()
        if principal is None:
            raise RuntimeError("authenticated MCP identity is unavailable")
        return {"user_id": str(principal.user_id), "email": principal.user_email}
