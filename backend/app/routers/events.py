"""Browser-session protected calendar event endpoints."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.config import Settings
from app.db import MongoConfigurationError, get_database
from app.security.browser_auth import resolve_browser_user, session_cookie_name
from app.security.oauth_google import OAuthRequestError, ReauthRequired
from app.services.calendar_gateway import (
    CalendarConfigurationError,
    CalendarEventNotFoundError,
    CalendarGatewayError,
    CalendarPermissionError,
    CalendarProviderResponseError,
    CalendarProviderUnavailableError,
    CalendarUnavailableError,
    GoogleCalendarGateway,
)
from app.services.events import (
    AllDayEventNotEditable,
    CalendarConflictDetected,
    CalendarEventService,
    CalendarLockBusy,
    CalendarLockLost,
    CalendarLockUnavailable,
    CreateEventRequest,
    UpdateEventRequest,
)

DatabaseProvider = Callable[[Settings], Any]
GatewayFactory = Callable[[Any, Settings, Callable[[], datetime]], GoogleCalendarGateway]


def create_events_router(
    settings: Settings,
    *,
    database_provider: DatabaseProvider | None = None,
    gateway_factory: GatewayFactory | None = None,
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> APIRouter:
    router = APIRouter(prefix="/api")
    provide_database = database_provider or get_database

    def get_database_or_503() -> Any:
        try:
            return provide_database(settings)
        except (MongoConfigurationError, PyMongoError):
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None

    def authenticated_context(request: Request) -> tuple[Any, dict[str, Any]]:
        db = get_database_or_503()
        session_id = request.cookies.get(session_cookie_name(settings), "")
        try:
            user = resolve_browser_user(db, session_id, settings, now=now_fn())
        except PyMongoError:
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None
        if user is None:
            raise HTTPException(status_code=401, detail="authentication_required")
        return db, user

    def service(db: Any) -> CalendarEventService:
        gateway = (
            gateway_factory(db, settings, now_fn)
            if gateway_factory is not None
            else GoogleCalendarGateway(db["users"], settings, now_fn=now_fn)
        )
        return CalendarEventService(
            gateway,
            settings,
            now_fn=now_fn,
            locks_collection=db["locks"],
            conflict_logs=db["conflict_logs"],
            event_meta=db["event_meta"],
        )

    def api_error_response(error: Exception) -> JSONResponse | None:
        if isinstance(error, CalendarConflictDetected):
            conflicts = [CalendarEventService._conflict_detail(interval) for interval in error.conflicts]
            return JSONResponse(
                status_code=409,
                content={
                    "error": "conflict",
                    "message": "requested time conflicts with an existing calendar event",
                    "conflicts": conflicts,
                    **error.suggestions,
                },
            )
        if isinstance(error, CalendarLockBusy):
            raise HTTPException(
                status_code=503,
                detail="calendar_busy",
                headers={"Retry-After": "1"},
            ) from None
        if isinstance(error, (CalendarLockLost, CalendarLockUnavailable)):
            raise HTTPException(status_code=503, detail="calendar_lock_unavailable") from None
        if isinstance(error, ReauthRequired):
            raise HTTPException(status_code=401, detail="reauth_required") from None
        if isinstance(error, PermissionError):
            raise HTTPException(status_code=403, detail="forbidden") from None
        if isinstance(error, CalendarEventNotFoundError):
            raise HTTPException(status_code=404, detail="event_not_found") from None
        if isinstance(error, CalendarUnavailableError):
            raise HTTPException(status_code=404, detail="calendar_unavailable") from None
        if isinstance(error, CalendarConfigurationError):
            raise HTTPException(status_code=503, detail="calendar_unavailable") from None
        if isinstance(error, (CalendarPermissionError,)):
            raise HTTPException(status_code=403, detail="forbidden") from None
        if isinstance(error, (CalendarProviderUnavailableError, CalendarProviderResponseError, OAuthRequestError)):
            raise HTTPException(status_code=502, detail="google_calendar_unavailable") from None
        if isinstance(error, CalendarGatewayError):
            raise HTTPException(status_code=502, detail="google_calendar_request_failed") from None
        if isinstance(error, AllDayEventNotEditable):
            raise HTTPException(status_code=422, detail="all_day_not_editable") from None
        if isinstance(error, ValueError):
            raise HTTPException(status_code=422, detail=str(error)) from None
        if isinstance(error, PyMongoError):
            raise HTTPException(status_code=503, detail="calendar_storage_unavailable") from None
        raise error

    @router.get("/slots/suggest")
    async def suggest_slots(
        request: Request,
        requested_date: date = Query(..., alias="date"),
        duration_minutes: int = Query(..., gt=0, le=1440),
        around: time | None = Query(default=None),
    ) -> dict[str, Any]:
        db, user = authenticated_context(request)
        try:
            return await service(db).suggest_slots(user, requested_date, duration_minutes, around)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise

    @router.get("/events")
    async def list_events(
        request: Request,
        start: datetime = Query(...),
        end: datetime = Query(...),
    ) -> list[dict[str, Any]]:
        db, user = authenticated_context(request)
        try:
            return await service(db).list_events(user, start, end)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise

    @router.get("/events/{event_id}")
    async def get_event(event_id: str, request: Request) -> dict[str, Any]:
        db, user = authenticated_context(request)
        try:
            return await service(db).get_event(user, event_id)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise

    @router.post("/events", status_code=status.HTTP_201_CREATED)
    async def create_event(payload: CreateEventRequest, request: Request) -> dict[str, Any]:
        db, user = authenticated_context(request)
        try:
            return await service(db).create_event(user, payload)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise

    @router.patch("/events/{event_id}")
    async def update_event(
        event_id: str, payload: UpdateEventRequest, request: Request
    ) -> dict[str, Any]:
        db, user = authenticated_context(request)
        try:
            return await service(db).update_event(user, event_id, payload)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise

    @router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_event(event_id: str, request: Request) -> Response:
        db, user = authenticated_context(request)
        try:
            await service(db).delete_event(user, event_id)
        except Exception as error:
            response = api_error_response(error)
            if response is not None:
                return response
            raise
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router
