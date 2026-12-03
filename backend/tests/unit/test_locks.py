from datetime import datetime, timedelta, timezone

import mongomock

try:  # Support pytest from either the repository root or backend/.
    from app.services.locks import acquire, extend, release
except ModuleNotFoundError:
    from backend.app.services.locks import acquire, extend, release


class Clock:
    def __init__(self, now):
        self.value = now

    def __call__(self):
        return self.value


def collection():
    # PyMongo defaults to naive datetime reads; lock logic requires aware UTC.
    return mongomock.MongoClient(tz_aware=True).db.locks


def test_acquire_creates_lease_with_unique_owner_and_fencing_fields():
    coll = collection()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    owner = acquire(coll, "calendar:shared", 15, lambda: now)
    assert owner
    row = coll.find_one({"_id": "calendar:shared"})
    assert row["owner"] == owner
    assert row["acquired_at"] == now
    assert row["expires_at"] == now + timedelta(seconds=15)
    assert acquire(coll, "calendar:shared", 15, lambda: now) is None


def test_expired_lease_is_reclaimed_with_new_fencing_owner():
    coll = collection()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    old_owner = acquire(coll, "calendar:shared", 2, lambda: now)
    later = now + timedelta(seconds=2)
    new_owner = acquire(coll, "calendar:shared", 15, lambda: later)
    assert new_owner and new_owner != old_owner
    assert coll.find_one({"_id": "calendar:shared"})["owner"] == new_owner
    assert release(coll, "calendar:shared", old_owner) is False


def test_extend_requires_active_lease_and_matching_owner():
    coll = collection()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    owner = acquire(coll, "calendar:shared", 15, lambda: now)
    assert extend(coll, "calendar:shared", owner, 30, lambda: now + timedelta(seconds=5))
    assert coll.find_one({"_id": "calendar:shared"})["expires_at"] == now + timedelta(seconds=35)
    assert not extend(coll, "calendar:shared", "wrong-owner", 30, lambda: now)
    assert not extend(coll, "calendar:shared", owner, 30, lambda: now + timedelta(seconds=35))


def test_release_is_owner_checked_and_idempotence_safe():
    coll = collection()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    owner = acquire(coll, "calendar:shared", 15, lambda: now)
    assert release(coll, "calendar:shared", "wrong-owner") is False
    assert coll.find_one({"_id": "calendar:shared"}) is not None
    assert release(coll, "calendar:shared", owner) is True
    assert release(coll, "calendar:shared", owner) is False


def test_lost_lease_cannot_extend_or_release_reclaimed_lease():
    coll = collection()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first = acquire(coll, "calendar:shared", 1, lambda: now)
    second = acquire(coll, "calendar:shared", 10, lambda: now + timedelta(seconds=1))
    assert second != first
    assert not extend(coll, "calendar:shared", first, 15, lambda: now + timedelta(seconds=1))
    assert not release(coll, "calendar:shared", first)
    assert coll.find_one({"_id": "calendar:shared"})["owner"] == second
