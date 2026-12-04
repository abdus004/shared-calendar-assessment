"""Opaque browser session storage and lookup helpers."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo.collection import Collection


SESSION_TTL = timedelta(hours=24)


def session_digest(session_id: str) -> str:
    """Hash a browser session ID before it is persisted."""
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


def create_session(
    sessions: Collection,
    user_id: Any,
    *,
    now: datetime,
    ttl_hours: int = 24,
) -> str:
    """Create a random 24-hour session and return its one-time cookie value."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if ttl_hours != 24:
        raise ValueError("browser sessions must expire after 24 hours")
    session_id = secrets.token_urlsafe(32)
    sessions.insert_one(
        {
            "session_id_hash": session_digest(session_id),
            "user_id": user_id,
            "created_at": now.astimezone(UTC),
            "expires_at": now.astimezone(UTC) + SESSION_TTL,
            "revoked_at": None,
        }
    )
    return session_id


def find_active_session(sessions: Collection, session_id: str, *, now: datetime) -> dict[str, Any] | None:
    """Return an unrevoked, unexpired session by hashing the supplied cookie."""
    if not session_id or now.tzinfo is None or now.utcoffset() is None:
        return None
    return sessions.find_one(
        {
            "session_id_hash": session_digest(session_id),
            "revoked_at": {"$exists": True, "$eq": None},
            "expires_at": {"$gt": now.astimezone(UTC)},
        }
    )


def revoke_session(sessions: Collection, session_id: str, *, now: datetime) -> bool:
    """Revoke only the session identified by the supplied opaque cookie."""
    if not session_id or now.tzinfo is None or now.utcoffset() is None:
        return False
    result = sessions.update_one(
        {
            "session_id_hash": session_digest(session_id),
            "revoked_at": {"$exists": True, "$eq": None},
        },
        {"$set": {"revoked_at": now.astimezone(UTC)}},
    )
    return result.matched_count == 1
