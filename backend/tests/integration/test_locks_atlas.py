"""Optional real Atlas lock verification, enabled only by MONGODB_TEST_URI."""

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("MONGODB_TEST_URI"),
    reason="MONGODB_TEST_URI is not configured",
)


def test_lock_acquire_expire_extend_release_on_atlas():
    pymongo = pytest.importorskip("pymongo")
    client = pymongo.MongoClient(os.environ["MONGODB_TEST_URI"], serverSelectionTimeoutMS=5000)
    coll = client.get_database("shared_calendar_lock_tests").get_collection(
        f"locks_{uuid.uuid4().hex}"
    )
    now = datetime.now(timezone.utc)
    try:
        try:
            from app.services.locks import acquire, extend, release
        except ModuleNotFoundError:
            from backend.app.services.locks import acquire, extend, release

        owner = acquire(coll, "calendar:atlas-test", 1, lambda: now)
        assert owner is not None
        assert acquire(coll, "calendar:atlas-test", 15, lambda: now) is None
        later = now + timedelta(seconds=1)
        second = acquire(coll, "calendar:atlas-test", 15, lambda: later)
        assert second and second != owner
        assert not extend(coll, "calendar:atlas-test", owner, 15, lambda: later)
        assert extend(coll, "calendar:atlas-test", second, 20, lambda: later)
        assert not release(coll, "calendar:atlas-test", owner)
        assert release(coll, "calendar:atlas-test", second)
    finally:
        coll.drop()
        client.close()
