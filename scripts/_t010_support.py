"""Shared safe configuration and HTTP helpers for the opt-in T-010 live checks."""

from __future__ import annotations

import argparse
import math
import os
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Sequence
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

GRID_MINUTES = 30
WORK_START = time(9, 0)
WORK_END = time(18, 0)


class ConfigurationUnavailable(RuntimeError):
    """The requested live check lacks required local configuration."""


class LiveCheckFailure(RuntimeError):
    """A configured live check reached the application and failed its assertions."""


@dataclass(frozen=True)
class LiveConfig:
    base_url: str
    frontend_origin: str
    alice_session: str
    bob_session: str
    cookie_name: str
    calendar_tz: str
    timeout_seconds: float
    mongo_uri: str | None = None
    mongo_database: str | None = None
    shared_calendar_id: str | None = None


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--base-url",
        default=os.environ.get("T010_BASE_URL"),
        help="Backend base URL (defaults to T010_BASE_URL; no credentials in the URL).",
    )
    try:
        timeout_default = float(os.environ.get("T010_TIMEOUT_SECONDS", "15"))
    except ValueError:
        timeout_default = float("nan")
    parser.add_argument(
        "--timeout",
        type=float,
        default=timeout_default,
        help="Per-request timeout in seconds (default: 15).",
    )
    parser.add_argument(
        "--confirm-live-test-target",
        action="store_true",
        help="Confirm the configured URL/calendar/database is a dedicated test target; the checks create and delete marked events.",
    )


def load_config(
    args: argparse.Namespace,
    *,
    require_mongo: bool = False,
    require_live_confirmation: bool = True,
) -> LiveConfig:
    missing: list[str] = []
    base_url = args.base_url or ""
    frontend_origin = os.environ.get("T010_FRONTEND_ORIGIN") or os.environ.get("FRONTEND_ORIGIN", "")
    alice_session = os.environ.get("T010_ALICE_SESSION", "")
    bob_session = os.environ.get("T010_BOB_SESSION", "")
    for name, value in (
        ("T010_BASE_URL or --base-url", base_url),
        ("T010_FRONTEND_ORIGIN or FRONTEND_ORIGIN", frontend_origin),
        ("T010_ALICE_SESSION", alice_session),
        ("T010_BOB_SESSION", bob_session),
    ):
        if not value:
            missing.append(name)
    # The race check deliberately requires the explicitly test-scoped URI; it never falls back
    # to the application's ordinary MONGODB_URI.
    mongo_uri = os.environ.get("MONGODB_TEST_URI")
    mongo_database = os.environ.get("T010_MONGODB_DB") or os.environ.get("MONGODB_DB")
    shared_calendar_id = os.environ.get("T010_SHARED_CALENDAR_ID") or os.environ.get("SHARED_CALENDAR_ID")
    if require_mongo:
        for name, value in (
            ("MONGODB_TEST_URI", mongo_uri),
            ("T010_MONGODB_DB or MONGODB_DB", mongo_database),
            ("T010_SHARED_CALENDAR_ID or SHARED_CALENDAR_ID", shared_calendar_id),
        ):
            if not value:
                missing.append(name)
    if require_live_confirmation and not getattr(args, "confirm_live_test_target", False):
        missing.append("--confirm-live-test-target")
    if missing:
        raise ConfigurationUnavailable("missing required configuration: " + ", ".join(missing))

    _validate_url(base_url, allow_path=False, label="T010_BASE_URL")
    _validate_url(frontend_origin, allow_path=False, label="T010_FRONTEND_ORIGIN")
    cookie_name = os.environ.get("T010_SESSION_COOKIE_NAME") or os.environ.get("SESSION_COOKIE_NAME", "__Host-session")
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", cookie_name):
        raise ConfigurationUnavailable("T010_SESSION_COOKIE_NAME has invalid syntax")
    if any(char in value for value in (alice_session, bob_session) for char in "\r\n; "):
        raise ConfigurationUnavailable("a configured session cookie has invalid syntax")
    try:
        calendar_tz = os.environ.get("T010_CALENDAR_TZ") or os.environ.get("CALENDAR_TZ", "Asia/Kolkata")
        ZoneInfo(calendar_tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigurationUnavailable("T010_CALENDAR_TZ is not a valid timezone") from None
    if not math.isfinite(args.timeout) or args.timeout <= 0 or args.timeout > 120:
        raise ConfigurationUnavailable("--timeout must be greater than 0 and at most 120 seconds")
    return LiveConfig(
        base_url=base_url.rstrip("/"),
        frontend_origin=frontend_origin.rstrip("/"),
        alice_session=alice_session,
        bob_session=bob_session,
        cookie_name=cookie_name,
        calendar_tz=calendar_tz,
        timeout_seconds=args.timeout,
        mongo_uri=mongo_uri,
        mongo_database=mongo_database,
        shared_calendar_id=shared_calendar_id,
    )


def _validate_url(value: str, *, allow_path: bool, label: str) -> None:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ConfigurationUnavailable(f"{label} is invalid") from None
    if not host or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ConfigurationUnavailable(f"{label} must be an origin/base URL without credentials or query data")
    if not allow_path and parsed.path not in ("", "/"):
        raise ConfigurationUnavailable(f"{label} must be an origin without a path")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}):
        raise ConfigurationUnavailable(f"{label} must use HTTPS except for loopback development")
    if port is not None and not 1 <= port <= 65535:
        raise ConfigurationUnavailable(f"{label} has an invalid port")


class SessionApi:
    """An HTTP client that attaches one opaque browser session without logging it."""

    def __init__(self, config: LiveConfig, session_id: str) -> None:
        self._client = httpx.Client(
            base_url=config.base_url,
            headers={
                "Cookie": f"{config.cookie_name}={session_id}",
                "Origin": config.frontend_origin,
                "Accept": "application/json",
            },
            timeout=config.timeout_seconds,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._client.request(method, path, **kwargs)
        except httpx.TimeoutException:
            raise LiveCheckFailure(f"{method} {path} timed out") from None
        except httpx.RequestError as error:
            raise LiveCheckFailure(f"{method} {path} transport failed ({type(error).__name__})") from None


def json_body(response: httpx.Response, *, label: str) -> Any:
    try:
        return response.json()
    except ValueError:
        raise LiveCheckFailure(f"{label} returned non-JSON data (HTTP {response.status_code})") from None


def require_status(response: httpx.Response, expected: int, *, label: str) -> Any:
    if response.status_code != expected:
        detail = ""
        try:
            body = response.json()
            value = body.get("detail") if isinstance(body, dict) else None
            if isinstance(value, str) and re.fullmatch(r"[a-z0-9_]{1,64}", value):
                detail = f", detail={value}"
        except ValueError:
            pass
        raise LiveCheckFailure(f"{label} expected HTTP {expected}, got {response.status_code}{detail}")
    return json_body(response, label=label) if response.content else None


def read_user(api: SessionApi, *, label: str) -> tuple[str, bool]:
    payload = require_status(api.request("GET", "/api/me"), 200, label=f"{label} session check")
    user = payload.get("user") if isinstance(payload, dict) else None
    calendar = payload.get("calendar") if isinstance(payload, dict) else None
    email = user.get("email") if isinstance(user, dict) else None
    can_write = calendar.get("can_write") if isinstance(calendar, dict) else None
    if not isinstance(email, str) or not isinstance(can_write, bool):
        raise LiveCheckFailure(f"{label} session response did not match the /api/me contract")
    return email, can_write


def list_events(api: SessionApi, start: datetime, end: datetime, *, label: str) -> list[dict[str, Any]]:
    payload = require_status(
        api.request("GET", "/api/events", params={"start": start.isoformat(), "end": end.isoformat()}),
        200,
        label=f"{label} shared-calendar list",
    )
    if not isinstance(payload, list) or any(not isinstance(event, dict) for event in payload):
        raise LiveCheckFailure(f"{label} event list did not match the API contract")
    return payload


def event_interval(event: dict[str, Any], zone: ZoneInfo) -> tuple[datetime, datetime] | None:
    if event.get("status") == "cancelled":
        return None
    start_value, end_value = event.get("start"), event.get("end")
    if not isinstance(start_value, str) or not isinstance(end_value, str):
        return None
    try:
        if event.get("all_day"):
            start_date, end_date = date.fromisoformat(start_value), date.fromisoformat(end_value)
            start = datetime.combine(start_date, time.min, zone)
            end = datetime.combine(end_date, time.min, zone)
        else:
            start = datetime.fromisoformat(start_value.replace("Z", "+00:00"))
            end = datetime.fromisoformat(end_value.replace("Z", "+00:00"))
            if start.tzinfo is None or end.tzinfo is None:
                return None
    except ValueError:
        return None
    return start.astimezone(UTC), end.astimezone(UTC)


def find_free_slots(
    events: Sequence[dict[str, Any]],
    zone: ZoneInfo,
    now: datetime,
    *,
    count: int,
    horizon_days: int = 90,
    duration_minutes: int = 30,
) -> list[tuple[datetime, datetime]]:
    busy = [interval for event in events if (interval := event_interval(event, zone)) is not None]
    now_local = now.astimezone(zone)
    slots: list[tuple[datetime, datetime]] = []
    for offset in range(horizon_days):
        day = now_local.date() + timedelta(days=offset)
        start_of_day = datetime.combine(day, WORK_START, zone)
        for grid_index in range(18):
            candidate_start = start_of_day + timedelta(minutes=GRID_MINUTES * grid_index)
            candidate_end = candidate_start + timedelta(minutes=duration_minutes)
            if candidate_start.astimezone(UTC) < now.astimezone(UTC) or candidate_end.time() > WORK_END:
                continue
            start_utc, end_utc = candidate_start.astimezone(UTC), candidate_end.astimezone(UTC)
            if all(start_utc >= busy_end or busy_start >= end_utc for busy_start, busy_end in busy):
                slots.append((candidate_start, candidate_end))
                if len(slots) >= count:
                    return slots
    return slots


def safe_http_detail(response: httpx.Response) -> str | None:
    """Return only a whitelisted public error detail; never echo arbitrary response text."""
    try:
        payload = response.json()
    except ValueError:
        return None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    allowed = {
        "authentication_required",
        "reauth_required",
        "forbidden",
        "calendar_busy",
        "calendar_lock_unavailable",
        "google_calendar_unavailable",
        "event_not_found",
        "calendar_unavailable",
    }
    return detail if isinstance(detail, str) and detail in allowed else None
