"""Calendar event validation and application-level operations."""

from __future__ import annotations

import asyncio
import random
import time
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time as datetime_time, timedelta
from typing import Any, AsyncIterator, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pymongo.collection import Collection

from app.config import Settings
from app.security.oauth_google import require_calendar_write_access
from app.services.calendar_gateway import CalendarEventNotFoundError, GoogleCalendarGateway
from app.services.conflicts import Interval, busy_from_events, find_conflicts
from app.services import locks
from app.services.slots import next_day_alternatives, suggest

LOCK_WAIT_SECONDS = 5.0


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
        for field in ("title", "time_zone"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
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
        parsed = parsed.replace(tzinfo=ZoneInfo(fallback_zone))
    return parsed


def _timed_event_part(value: datetime, zone_name: str) -> dict[str, str]:
    zone = ZoneInfo(zone_name)
    return {"dateTime": value.astimezone(zone).isoformat(), "timeZone": zone_name}


def _is_all_day(event: dict[str, Any]) -> bool:
    start = event.get("start") or {}
    end = event.get("end") or {}
    return "date" in start or "date" in end


class CalendarConflictDetected(RuntimeError):
    def __init__(self, conflicts: list[Interval], suggestions: dict[str, Any]) -> None:
        super().__init__("calendar_conflict")
        self.conflicts = conflicts
        self.suggestions = suggestions


class CalendarLockBusy(RuntimeError):
    """The calendar remained locked until the bounded wait elapsed."""


class CalendarLockLost(RuntimeError):
    """The request lost its lease before writing to Google Calendar."""


class CalendarLockUnavailable(RuntimeError):
    """A lock collection was not supplied; mutations must fail closed."""


class CalendarLockReleaseFailed(CalendarLockLost):
    """The mutation scope could not verify that its owned lease was released."""


class CalendarEventService:
    """Translate validated API requests into Google Calendar event operations."""

    def __init__(
        self,
        gateway: GoogleCalendarGateway,
        settings: Settings,
        *,
        now_fn: Callable[[], datetime],
        locks_collection: Collection | None = None,
        conflict_logs: Collection | None = None,
        event_meta: Collection | None = None,
        sleep_fn: Callable[[float], Any] = asyncio.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        jitter_fn: Callable[[float, float], float] = random.uniform,
        lock_wait_seconds: float = LOCK_WAIT_SECONDS,
        lease_seconds: int | None = None,
    ) -> None:
        self._gateway = gateway
        self._settings = settings
        self._now_fn = now_fn
        self._locks = locks_collection
        self._conflict_logs = conflict_logs
        self._event_meta = event_meta
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._jitter = jitter_fn
        self._lock_wait_seconds = lock_wait_seconds
        self._lease_seconds = settings.lock_lease_seconds if lease_seconds is None else lease_seconds
        if self._lease_seconds <= 0:
            raise ValueError("LOCK_LEASE_SECONDS must be positive")

    def _lock_key(self) -> str:
        calendar_id = self._settings.shared_calendar_id.strip()
        if not calendar_id:
            raise ValueError("SHARED_CALENDAR_ID is required")
        return f"calendar:{calendar_id}"

    async def _acquire_calendar_lock(self) -> tuple[str, str]:
        if self._locks is None:
            raise CalendarLockUnavailable("calendar_lock_unavailable")
        key = self._lock_key()
        deadline = self._monotonic() + self._lock_wait_seconds
        while True:
            owner = locks.acquire(self._locks, key, self._lease_seconds, self._now_fn)
            if owner is not None:
                return key, owner
            remaining = deadline - self._monotonic()
            if remaining <= 0:
                raise CalendarLockBusy("calendar_busy")
            delay = min(self._jitter(0.1, 0.25), remaining)
            await self._sleep(delay)

    def _assert_lock_active(
        self, key: str, owner: str, lock_lost: asyncio.Event | None = None
    ) -> None:
        if (lock_lost is not None and lock_lost.is_set()) or self._locks is None or not locks.extend(
            self._locks, key, owner, self._lease_seconds, self._now_fn
        ):
            if lock_lost is not None:
                lock_lost.set()
            raise CalendarLockLost("calendar_lock_lost")

    def _release_calendar_lock(self, key: str, owner: str) -> None:
        try:
            released = self._locks is not None and locks.release(self._locks, key, owner)
        except Exception:
            raise CalendarLockReleaseFailed("calendar_lock_release_failed") from None
        if not released:
            raise CalendarLockReleaseFailed("calendar_lock_release_failed")

    async def _renew_calendar_lock(self, key: str, owner: str, lock_lost: asyncio.Event) -> None:
        interval = min(5.0, self._lease_seconds / 3)
        try:
            while True:
                await asyncio.sleep(interval)
                if self._locks is None or not locks.extend(
                    self._locks, key, owner, self._lease_seconds, self._now_fn
                ):
                    lock_lost.set()
                    return
        except asyncio.CancelledError:
            raise
        except Exception:
            # Do not let a transient storage error silently turn an unrenewed lease into
            # permission to continue reporting a successful mutation.
            lock_lost.set()

    @asynccontextmanager
    async def _calendar_mutation_lock(self) -> AsyncIterator[tuple[str, str, asyncio.Event]]:
        key, owner = await self._acquire_calendar_lock()
        lock_lost = asyncio.Event()
        heartbeat = asyncio.create_task(self._renew_calendar_lock(key, owner, lock_lost))
        try:
            yield key, owner, lock_lost
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
            self._release_calendar_lock(key, owner)

    async def _check_conflicts(
        self,
        user: dict[str, Any],
        candidate: Interval,
        *,
        exclude_event_id: str | None = None,
    ) -> tuple[list[Interval], list[Interval]]:
        zone = ZoneInfo(self._settings.calendar_tz)
        local_day = candidate.start.astimezone(zone).date()
        window_start = datetime.combine(local_day, datetime_time.min, zone)
        window_end = datetime.combine(local_day + timedelta(days=8), datetime_time.min, zone)
        events = await self._gateway.list_events(user["_id"], window_start, window_end)
        busy = busy_from_events(events, self._settings.calendar_tz)
        conflicts = find_conflicts(candidate, busy, exclude_event_id=exclude_event_id)
        if conflicts:
            self._record_conflict(user, conflicts)
        return conflicts, busy

    def _suggest_for_candidate(self, candidate: Interval, busy: list[Interval]) -> dict[str, Any]:
        now = self._now_fn()
        zone = ZoneInfo(self._settings.calendar_tz)
        same_day = suggest(
            candidate,
            busy,
            zone,
            now,
            work_start=self._settings.workday_start,
            work_end=self._settings.workday_end,
            grid_minutes=self._settings.slot_grid_minutes,
            max_results=3,
        )
        alternatives = [
            slot for slot in same_day.alternatives if not find_conflicts(slot, busy)
        ][:3]
        insufficient = len(alternatives) < 2
        next_day: list[Interval] = []
        if insufficient:
            generated = next_day_alternatives(
                candidate,
                busy,
                zone,
                now,
                work_start=self._settings.workday_start,
                work_end=self._settings.workday_end,
                grid_minutes=self._settings.slot_grid_minutes,
                max_results=3,
                days=7,
            )
            next_day = [slot for slot in generated if not find_conflicts(slot, busy)][:3]
            if len(next_day) < 2:
                next_day = []
        return {
            "alternatives": [self._slot_wire(slot) for slot in alternatives],
            "insufficient_slots": insufficient,
            "next_day_alternatives": [self._slot_wire(slot) for slot in next_day],
            "working_hours": {
                "start": self._settings.workday_start.isoformat(timespec="minutes"),
                "end": self._settings.workday_end.isoformat(timespec="minutes"),
                "time_zone": self._settings.calendar_tz,
            },
        }

    @staticmethod
    def _slot_wire(slot: Interval) -> dict[str, str]:
        return {"start": slot.start.isoformat(), "end": slot.end.isoformat()}

    async def suggest_slots(
        self,
        user: dict[str, Any],
        requested_date: date,
        duration_minutes: int,
        around: datetime_time | None = None,
    ) -> dict[str, Any]:
        if duration_minutes <= 0:
            raise ValueError("duration_minutes must be positive")
        now = self._now_fn()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        zone = ZoneInfo(self._settings.calendar_tz)
        if around is not None and around.tzinfo is not None:
            raise ValueError("around must be a local time without an offset")
        if around is None:
            if requested_date == now.astimezone(zone).date():
                current = now.astimezone(zone).time().replace(tzinfo=None)
                around = max(self._settings.workday_start, min(current, self._settings.workday_end))
            else:
                around = self._settings.workday_start
        candidate_start = datetime.combine(requested_date, around, zone)
        candidate = Interval(
            candidate_start,
            candidate_start + timedelta(minutes=duration_minutes),
        )
        local_day = requested_date
        window_start = datetime.combine(local_day, datetime_time.min, zone)
        window_end = datetime.combine(local_day + timedelta(days=8), datetime_time.min, zone)
        events = await self._gateway.list_events(user["_id"], window_start, window_end)
        busy = busy_from_events(events, self._settings.calendar_tz)
        return self._suggest_for_candidate(candidate, busy)

    def _record_conflict(self, user: dict[str, Any], conflicts: list[Interval]) -> None:
        if self._conflict_logs is None:
            return
        records = [self._conflict_detail(interval) for interval in conflicts]
        self._conflict_logs.insert_one(
            {
                "user_id": user["_id"],
                "user_email": user["email"],
                "time": self._now_fn(),
                "conflicts": records,
            }
        )

    @staticmethod
    def _conflict_detail(interval: Interval) -> dict[str, Any]:
        event = dict(interval.event or {})
        creator = event.get("creator") if isinstance(event.get("creator"), dict) else {}
        start = event.get("start") if isinstance(event.get("start"), dict) else {}
        end = event.get("end") if isinstance(event.get("end"), dict) else {}
        return {
            "event_id": interval.event_id,
            "title": event.get("summary", ""),
            "owner_name": creator.get("displayName") or creator.get("email") or "external",
            "owner_email": creator.get("email"),
            "start": start.get("dateTime") or start.get("date"),
            "end": end.get("dateTime") or end.get("date"),
            "all_day": "date" in start or "date" in end,
        }

    def _record_event_meta(self, event: dict[str, Any], user: dict[str, Any], *, deleted: bool = False) -> None:
        if self._event_meta is None:
            return
        now = self._now_fn().astimezone(UTC)
        creator = event.get("creator") if isinstance(event.get("creator"), dict) else {}
        extended = event.get("extendedProperties")
        private = extended.get("private") if isinstance(extended, dict) else {}
        private = private if isinstance(private, dict) else {}
        created_by = creator.get("email") or private.get("created_by") or "external"
        created_by_user_id = user["_id"] if str(created_by).casefold() == str(user["email"]).casefold() else None
        set_values: dict[str, Any] = {
            "calendar_id": self._settings.shared_calendar_id,
            "updated_by": user["email"],
            "updated_by_user_id": user["_id"],
            "updated_at": now,
        }
        if deleted:
            set_values.update({"deleted_by": user["email"], "deleted_at": now})
        self._event_meta.update_one(
            {"_id": event["id"]},
            {
                "$setOnInsert": {
                    "created_by": created_by,
                    "created_by_user_id": created_by_user_id,
                    "created_at": now,
                },
                "$set": set_values,
            },
            upsert=True,
        )

    def _serialize(self, event: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
        start_data = event.get("start") if isinstance(event.get("start"), dict) else {}
        end_data = event.get("end") if isinstance(event.get("end"), dict) else {}
        extended = event.get("extendedProperties")
        private_value = extended.get("private") if isinstance(extended, dict) else None
        private = private_value if isinstance(private_value, dict) else {}
        creator_value = event.get("creator")
        creator = creator_value if isinstance(creator_value, dict) else {}
        creator_email = creator.get("email")
        email = str(user.get("email", "")).casefold()
        return {
            "id": event["id"],
            "title": event.get("summary") if isinstance(event.get("summary"), str) else "",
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
        async with self._calendar_mutation_lock() as (key, owner, lock_lost):
            candidate = Interval(request.start, request.end)
            conflicts, busy = await self._check_conflicts(user, candidate)
            if conflicts:
                raise CalendarConflictDetected(conflicts, self._suggest_for_candidate(candidate, busy))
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
            self._assert_lock_active(key, owner, lock_lost)
            event = await self._gateway.create_event(user["_id"], body)
            self._assert_lock_active(key, owner, lock_lost)
            self._record_event_meta(event, user)
            return self._serialize(event, user)

    async def update_event(
        self, user: dict[str, Any], event_id: str, request: UpdateEventRequest
    ) -> dict[str, Any]:
        require_calendar_write_access(str(user.get("access_role", "")))
        async with self._calendar_mutation_lock() as (key, owner, lock_lost):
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
                candidate = Interval(start, end, event_id=event_id)
                conflicts, busy = await self._check_conflicts(user, candidate, exclude_event_id=event_id)
                if conflicts:
                    raise CalendarConflictDetected(conflicts, self._suggest_for_candidate(candidate, busy))

            private = {
                **(((existing.get("extendedProperties") or {}).get("private")) or {}),
                "updated_by": user["email"],
                "updated_at": self._now_fn().astimezone(UTC).isoformat(),
            }
            body["extendedProperties"] = {"private": private}
            self._assert_lock_active(key, owner, lock_lost)
            event = await self._gateway.update_event(user["_id"], event_id, body)
            self._assert_lock_active(key, owner, lock_lost)
            self._record_event_meta(event, user)
            return self._serialize(event, user)

    async def delete_event(self, user: dict[str, Any], event_id: str) -> None:
        require_calendar_write_access(str(user.get("access_role", "")))
        async with self._calendar_mutation_lock() as (key, owner, lock_lost):
            existing = await self._gateway.get_event(user["_id"], event_id)
            self._assert_lock_active(key, owner, lock_lost)
            await self._gateway.delete_event(user["_id"], event_id)
            self._assert_lock_active(key, owner, lock_lost)
            self._record_event_meta(existing, user, deleted=True)
