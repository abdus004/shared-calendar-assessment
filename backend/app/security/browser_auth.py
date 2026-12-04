"""Shared browser-session identity resolution for API routers."""

from datetime import datetime
from typing import Any

from pymongo.database import Database

from app.config import Settings
from app.security.oauth_google import normalize_email
from app.security.sessions import find_active_session


def session_cookie_name(settings: Settings) -> str:
    """Return the required host-only cookie name in production."""
    if settings.app_env == "production" or settings.vercel_env == "production":
        return "__Host-session"
    return settings.session_cookie_name


def resolve_browser_user(
    database: Database,
    session_id: str,
    settings: Settings,
    *,
    now: datetime,
) -> dict[str, Any] | None:
    """Resolve a current, allow-listed user exclusively from a server-side session."""
    session = find_active_session(database["sessions"], session_id, now=now)
    if session is None:
        return None
    user = database["users"].find_one({"_id": session.get("user_id")})
    if (
        user is None
        or type(user.get("disabled")) is not bool
        or user["disabled"] is not False
        or not isinstance(user.get("google_sub"), str)
        or not user["google_sub"].strip()
        or normalize_email(str(user.get("email", ""))) not in settings.allowed_emails_list
    ):
        return None
    return user
