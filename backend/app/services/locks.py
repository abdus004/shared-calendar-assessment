"""Atomic Mongo-compatible calendar leases with owner fencing."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable
from uuid import uuid4

try:
    from pymongo.errors import DuplicateKeyError
except ImportError:  # Keep the module importable before backend dependencies are installed.
    class DuplicateKeyError(Exception):
        """Fallback used only when pymongo is unavailable."""


NowFn = Callable[[], datetime]


def _now(now_fn: NowFn) -> datetime:
    value = now_fn()
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now_fn must return a timezone-aware datetime")
    return value


def acquire(coll: Any, key: str, lease_s: int | float, now_fn: NowFn) -> str | None:
    """Atomically acquire an absent or expired lease; return its fencing owner."""
    if lease_s <= 0:
        raise ValueError("lease_s must be positive")
    now = _now(now_fn)
    owner = str(uuid4())
    try:
        coll.update_one(
            {"_id": key, "expires_at": {"$lte": now}},
            {"$set": {
                "owner": owner,
                "acquired_at": now,
                "expires_at": now + timedelta(seconds=lease_s),
            }},
            upsert=True,
        )
    except DuplicateKeyError:
        return None
    return owner


def extend(
    coll: Any, key: str, owner: str, lease_s: int | float, now_fn: NowFn
) -> bool:
    """Extend only a currently active lease held by owner."""
    if lease_s <= 0:
        raise ValueError("lease_s must be positive")
    now = _now(now_fn)
    result = coll.update_one(
        {"_id": key, "owner": owner, "expires_at": {"$gt": now}},
        {"$set": {"expires_at": now + timedelta(seconds=lease_s)}},
    )
    return result.matched_count == 1


def release(coll: Any, key: str, owner: str) -> bool:
    """Delete a lease only when the supplied owner still holds it."""
    result = coll.delete_one({"_id": key, "owner": owner})
    return result.deleted_count == 1
