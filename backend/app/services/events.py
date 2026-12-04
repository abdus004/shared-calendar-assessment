"""Calendar event validation and application-level operations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import Settings
from app.security.oauth_google import require_calendar_write_access
from app.services.calendar_gateway import CalendarEventNotFoundError, GoogleCalendarGateway


class CreateEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=1024)
    description: str | None = Field(default=None, max_length=8192)
    start: datetime
    end: datetime
    time_zone: str = Field(min_length=1, max_length=128)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("time_zone")
    @classmethod
    def validate_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("time_zone is invalid") from None
        return value

    @model_validator(mode="after")
    def validate_window(self) -> CreateEventRequest:
        if self.start.tzinfo is None or self.start.utcoffset() is None:
            raise ValueError("start must be timezone-aware")
        if self.end.tzinfo is None or self.end.utcoffset() is None:
            raise ValueError("end must be timezone-aware")
        if self.end.astimezone(UTC) <= self.start.astimezone(UTC):
            raise ValueError("end must be after start")
        return self


class UpdateEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=1024)
    description: str | None = Field(default=None, max_length=8192)
    start: datetime | None = None
    end: datetime | None = None
    time_zone: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("time_zone")
    @classmethod
    def validate_time_zone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("time_zone is invalid") from None
        return value

    @model_validator(mode="after")
    def validate_patch(self) -> UpdateEventRequest:
        if not self.model_fields_set:
            raise ValueError("at least one field must be updated")
        for field in ("start", "end"):
            value = getattr(self, field)
            if field in self.model_fields_set and value is None:
                raise ValueError(f"{field} cannot be null")
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{field} must be timezone-aware")
        return self


class AllDayEventNotEditable(ValueError):
    """All-day event mutations are limited to deletion in v1."""


def _timed_value(value: Any, fallback_zone: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("calendar event has invalid time data")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("calendar event time must include an offset")
    return parsed


def _timed_event_part(value: datetime, zone_name: str) -> dict[str, str]:
    zone = ZoneInfo(zone_name)
    return {"dateTime": value.astimezone(zone).isoformat(), "timeZone": zone_name}


def _is_all_day(event: dict[str, Any]) -> bool:
    start = event.get("start") or {}
    end = event.get("end") or {}
    return "date" in start or "date" in end


class CalendarEventService:
    """Translate validated API requests into Google Calendar event operations."""

    def __init__(self, gateway: GoogleCalendarGateway, settings: Settings, *, now_fn: Any) -> None:
        self._gateway = gateway
        self._settings = settings
        self._now_fn = now_fn

    def _serialize(self, event: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
        start_data = event.get("start") or {}
        end_data = event.get("end") or {}
        private = ((event.get("extendedProperties") or {}).get("private") or {})
        creator = event.get("creator") or {}
        creator_email = creator.get("email")
        email = str(user.get("email", "")).casefold()
        return {
            "id": event["id"],
            "title": event.get("summary", ""),
            "description": event.get("description"),
            "start": start_data.get("dateTime") or start_data.get("date"),
            "end": end_data.get("dateTime") or end_data.get("date"),
            "time_zone": start_data.get("timeZone") or self._settings.calendar_tz,
            "all_day": _is_all_day(event),
            "status": event.get("status", "confirmed"),
            "created_by": creator_email or private.get("created_by") or "external",
            "updated_by": private.get("updated_by") or "unknown",
            "is_mine": isinstance(creator_email, str) and creator_email.casefold() == email,
        }

    async def list_events(self, user: dict[str, Any], start: datetime, end: datetime) -> list[dict[str, Any]]:
        events = await self._gateway.list_events(user["_id"], start, end)
        return [self._serialize(event, user) for event in events]

    async def get_event(self, user: dict[str, Any], event_id: str) -> dict[str, Any]:
        event = await self._gateway.get_event(user["_id"], event_id)
        return self._serialize(event, user)

    async def create_event(self, user: dict[str, Any], request: CreateEventRequest) -> dict[str, Any]:
        require_calendar_write_access(str(user.get("access_role", "")))
        zone = ZoneInfo(request.time_zone)
        private = {
            "created_by": user["email"],
            "updated_by": user["email"],
            "updated_at": self._now_fn().astimezone(UTC).isoformat(),
        }
        body: dict[str, Any] = {
            "summary": request.title,
            "start": _timed_event_part(request.start, request.time_zone),
            "end": _timed_event_part(request.end, request.time_zone),
            "extendedProperties": {"private": private},
        }
        if request.description is not None:
            body["description"] = request.description
        event = await self._gateway.create_event(user["_id"], body)
        return self._serialize(event, user)

    async def update_event(
        self, user: dict[str, Any], event_id: str, request: UpdateEventRequest
    ) -> dict[str, Any]:
        require_calendar_write_access(str(user.get("access_role", "")))
        existing = await self._gateway.get_event(user["_id"], event_id)
        if _is_all_day(existing):
            raise AllDayEventNotEditable("all_day_not_editable")

        updates = request.model_dump(exclude_unset=True)
        body: dict[str, Any] = {}
        if "title" in updates:
            body["summary"] = updates["title"]
        if "description" in updates:
            body["description"] = updates["description"] or ""
        time_fields = {"start", "end", "time_zone"}
        if time_fields.intersection(updates):
            start_data = existing.get("start") or {}
            end_data = existing.get("end") or {}
            zone_name = updates.get("time_zone") or start_data.get("timeZone") or self._settings.calendar_tz
            try:
                ZoneInfo(zone_name)
                start = updates.get("start") or _timed_value(start_data.get("dateTime"), zone_name)
                end = updates.get("end") or _timed_value(end_data.get("dateTime"), zone_name)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("calendar event has invalid time data") from None
            if end.astimezone(UTC) <= start.astimezone(UTC):
                raise ValueError("end must be after start")
            body["start"] = _timed_event_part(start, zone_name)
            body["end"] = _timed_event_part(end, zone_name)

        private = {
            **(((existing.get("extendedProperties") or {}).get("private")) or {}),
            "updated_by": user["email"],
            "updated_at": self._now_fn().astimezone(UTC).isoformat(),
        }
        body["extendedProperties"] = {"private": private}
        event = await self._gateway.update_event(user["_id"], event_id, body)
        return self._serialize(event, user)

    async def delete_event(self, user: dict[str, Any], event_id: str) -> None:
        require_calendar_write_access(str(user.get("access_role", "")))
        # Preserve the deletion audit metadata for T-009C to write before removing the event.
        await self._gateway.delete_event(user["_id"], event_id)
