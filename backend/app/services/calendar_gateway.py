"""Read-only Google Calendar API access for an authenticated application user."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
from google.auth.exceptions import TransportError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error
from pymongo.collection import Collection

from app.config import Settings
from app.security.oauth_google import ReauthRequired, get_valid_access_token

CALENDAR_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
)
MAX_RESULTS_PER_PAGE = 2500


class CalendarGatewayError(RuntimeError):
    """Base class for safe-to-handle calendar provider failures."""


class CalendarConfigurationError(CalendarGatewayError):
    """The shared calendar is not configured."""


class CalendarPermissionError(CalendarGatewayError):
    """Google denied access to the shared calendar."""


class CalendarUnavailableError(CalendarGatewayError):
    """The configured shared calendar is missing or unavailable to this user."""


class CalendarProviderUnavailableError(CalendarGatewayError):
    """Google Calendar could not be reached or returned a transient failure."""


class CalendarProviderResponseError(CalendarGatewayError):
    """Google Calendar returned a response that cannot be safely consumed."""


class _ListRequest(Protocol):
    def execute(self) -> Mapping[str, Any]: ...


class _EventsResource(Protocol):
    def list(self, **kwargs: Any) -> _ListRequest: ...


class _CalendarService(Protocol):
    def events(self) -> _EventsResource: ...


ServiceFactory = Callable[[str], _CalendarService]
Clock = Callable[[], datetime]


def _build_calendar_service(access_token: str) -> _CalendarService:
    credentials = Credentials(token=access_token, scopes=CALENDAR_SCOPES)
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _validate_window(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must be timezone-aware")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must be timezone-aware")
    if end <= start:
        raise ValueError("end must be after start")


def _raise_provider_error(error: HttpError) -> None:
    status = getattr(getattr(error, "resp", None), "status", None)
    if status == 401:
        raise ReauthRequired("reauth_required") from None
    if status == 403:
        raise CalendarPermissionError("calendar_access_forbidden") from None
    if status == 404:
        raise CalendarUnavailableError("shared_calendar_unavailable") from None
    if status == 429 or (isinstance(status, int) and status >= 500):
        raise CalendarProviderUnavailableError("google_calendar_unavailable") from None
    raise CalendarProviderResponseError("google_calendar_request_failed") from None


class GoogleCalendarGateway:
    """Fetch raw Google event resources for the user identified by ``user_id``.

    The users collection and identity are supplied by the authenticated caller. Tokens are
    resolved and refreshed through the existing OAuth service; this gateway never accepts a
    token from request data or persists credentials itself.
    """

    def __init__(
        self,
        users: Collection,
        settings: Settings,
        *,
        service_factory: ServiceFactory = _build_calendar_service,
        now_fn: Clock | None = None,
        token_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._users = users
        self._settings = settings
        self._service_factory = service_factory
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._token_transport = token_transport

    async def list_events(self, user_id: Any, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """Return every event in ``[start, end)`` using the user's stored Google credentials."""
        _validate_window(start, end)
        calendar_id = self._settings.shared_calendar_id.strip()
        if not calendar_id:
            raise CalendarConfigurationError("SHARED_CALENDAR_ID is required")

        access_token, token_user = await get_valid_access_token(
            self._users,
            user_id,
            self._settings,
            now=self._now_fn(),
            transport=self._token_transport,
        )
        service = self._service_factory(access_token)
        events: list[dict[str, Any]] = []
        page_token: str | None = None
        seen_page_tokens: set[str] = set()
        token_refreshed_after_401 = False

        while True:
            params: dict[str, Any] = {
                "calendarId": calendar_id,
                "timeMin": start.isoformat(),
                "timeMax": end.isoformat(),
                "singleEvents": True,
                "orderBy": "startTime",
                "showDeleted": True,
                "maxResults": MAX_RESULTS_PER_PAGE,
            }
            if page_token is not None:
                params["pageToken"] = page_token
            try:
                request = service.events().list(**params)
                response = await asyncio.to_thread(request.execute)
            except HttpError as error:
                if getattr(getattr(error, "resp", None), "status", None) == 401:
                    if token_refreshed_after_401:
                        raise ReauthRequired("reauth_required") from None
                    cached_ciphertext = token_user.get("access_token_encrypted")
                    if isinstance(cached_ciphertext, str) and cached_ciphertext:
                        now_utc = self._now_fn().astimezone(UTC)
                        self._users.update_one(
                            {
                                "_id": user_id,
                                "access_token_encrypted": cached_ciphertext,
                                "needs_reauth": {"$ne": True},
                            },
                            {
                                "$set": {
                                    "access_token_expires_at": now_utc - timedelta(seconds=1),
                                    "updated_at": now_utc,
                                }
                            },
                        )
                    access_token, token_user = await get_valid_access_token(
                        self._users,
                        user_id,
                        self._settings,
                        now=self._now_fn(),
                        transport=self._token_transport,
                    )
                    service = self._service_factory(access_token)
                    token_refreshed_after_401 = True
                    try:
                        response = await asyncio.to_thread(
                            service.events().list(**params).execute
                        )
                    except HttpError as retry_error:
                        if getattr(getattr(retry_error, "resp", None), "status", None) == 401:
                            raise ReauthRequired("reauth_required") from None
                        _raise_provider_error(retry_error)
                    except (TransportError, HttpLib2Error, OSError, TimeoutError):
                        raise CalendarProviderUnavailableError("google_calendar_unavailable") from None
                else:
                    _raise_provider_error(error)
            except (TransportError, HttpLib2Error, OSError, TimeoutError):
                raise CalendarProviderUnavailableError("google_calendar_unavailable") from None

            if not isinstance(response, Mapping):
                raise CalendarProviderResponseError("invalid_google_calendar_response")
            page_items = response.get("items", [])
            if not isinstance(page_items, list) or any(not isinstance(item, Mapping) for item in page_items):
                raise CalendarProviderResponseError("invalid_google_calendar_response")
            events.extend(dict(item) for item in page_items)

            next_page = response.get("nextPageToken")
            if next_page is None:
                break
            if not isinstance(next_page, str) or not next_page or next_page in seen_page_tokens:
                raise CalendarProviderResponseError("invalid_google_calendar_pagination")
            seen_page_tokens.add(next_page)
            page_token = next_page

        return events
