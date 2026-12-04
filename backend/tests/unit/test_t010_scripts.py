from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

SCRIPTS_PATH = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

import _t010_support as support  # noqa: E402
import race_test  # noqa: E402
import smoke_test  # noqa: E402


def _args(
    base_url: str | None = "https://api.example.test", *, confirmed: bool = True
) -> argparse.Namespace:
    return argparse.Namespace(base_url=base_url, timeout=15.0, confirm_live_test_target=confirmed)


def _set_live_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T010_FRONTEND_ORIGIN", "https://calendar.example.test")
    monkeypatch.setenv("T010_ALICE_SESSION", "alice-session-test-value")
    monkeypatch.setenv("T010_BOB_SESSION", "bob-session-test-value")


def test_live_configuration_reports_missing_names_without_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "T010_BASE_URL",
        "T010_FRONTEND_ORIGIN",
        "T010_ALICE_SESSION",
        "T010_BOB_SESSION",
        "MONGODB_TEST_URI",
        "T010_MONGODB_DB",
        "T010_SHARED_CALENDAR_ID",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(support.ConfigurationUnavailable) as error:
        support.load_config(_args(None, confirmed=False), require_mongo=True)
    message = str(error.value)
    assert "T010_BASE_URL" in message
    assert "MONGODB_TEST_URI" in message
    assert "--confirm-live-test-target" in message
    assert "alice-session-test-value" not in message


def test_live_configuration_accepts_https_and_rejects_embedded_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_live_env(monkeypatch)
    config = support.load_config(_args())
    assert config.base_url == "https://api.example.test"
    assert config.calendar_tz == "Asia/Kolkata"
    assert config.alice_session == "alice-session-test-value"

    with pytest.raises(support.ConfigurationUnavailable) as error:
        support.load_config(_args("https://alice:private@example.test"))
    assert "private" not in str(error.value)


def test_event_interval_and_free_slot_search_respect_utc_ist_and_all_day_boundaries() -> None:
    zone = ZoneInfo("Asia/Kolkata")
    events = [
        {
            "id": "utc-event",
            "start": "2026-01-06T08:30:00Z",
            "end": "2026-01-06T09:30:00Z",
            "all_day": False,
            "status": "confirmed",
        },
        {
            "id": "all-day",
            "start": "2026-01-07",
            "end": "2026-01-08",
            "all_day": True,
            "status": "confirmed",
        },
        {
            "id": "cancelled",
            "start": "2026-01-08T09:00:00+05:30",
            "end": "2026-01-08T10:00:00+05:30",
            "all_day": False,
            "status": "cancelled",
        },
    ]
    busy = support.event_interval(events[0], zone)
    assert busy == (
        datetime(2026, 1, 6, 8, 30, tzinfo=UTC),
        datetime(2026, 1, 6, 9, 30, tzinfo=UTC),
    )
    slots = support.find_free_slots(
        events,
        zone,
        datetime(2026, 1, 6, 0, tzinfo=UTC),
        count=4,
        horizon_days=3,
    )
    assert len(slots) == 4
    assert all(not (start.date() == datetime(2026, 1, 7).date()) for start, _ in slots)
    assert all(
        not (start.astimezone(UTC) < busy[1] and busy[0] < end.astimezone(UTC))
        for start, end in slots
    )


def test_race_retries_only_the_public_calendar_busy_response(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeApi:
        def __init__(self) -> None:
            self.responses = [
                httpx.Response(503, json={"detail": "calendar_busy"}, headers={"Retry-After": "0"}),
                httpx.Response(409, json={"error": "conflict"}),
            ]
            self.calls = 0

        def request(self, method: str, path: str, **kwargs):
            self.calls += 1
            return self.responses.pop(0)

    monkeypatch.setattr(race_test.time, "sleep", lambda _seconds: None)
    api = FakeApi()
    response = race_test._request_with_lock_busy_retry(api, {"title": "test"})
    assert response.status_code == 409
    assert api.calls == 2


def test_http_failure_does_not_echo_arbitrary_provider_detail() -> None:
    response = httpx.Response(502, json={"detail": "private-token-value"})
    with pytest.raises(support.LiveCheckFailure) as error:
        support.require_status(response, 200, label="smoke check")
    assert "private-token-value" not in str(error.value)


def test_race_lock_verification_uses_exact_calendar_id() -> None:
    class FakeCollection:
        def __init__(self) -> None:
            self.queries = []

        def find_one(self, query, projection):
            self.queries.append(query)
            return None

    collection = FakeCollection()
    race_test._assert_no_lock(collection, "calendar:shared-id", phase="test")
    assert collection.queries == [{"_id": "calendar:shared-id"}]


def test_smoke_cleanup_deletes_only_the_exact_unique_script_marker() -> None:
    start = datetime(2026, 1, 5, 9, tzinfo=ZoneInfo("Asia/Kolkata"))
    end = start + timedelta(minutes=30)
    marker = "T010-SMOKE-unique-test-marker"

    class FakeApi:
        def __init__(self) -> None:
            self.deletes: list[str] = []

        def request(self, method, path, **kwargs):
            if method == "GET" and path == "/api/events":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": "created-by-smoke",
                            "title": marker,
                            "description": marker,
                            "created_by": "alice@example.test",
                            "start": start.isoformat(),
                            "end": end.isoformat(),
                            "all_day": False,
                        },
                        {
                            "id": "unrelated-event",
                            "title": "Keep this event",
                            "description": "unrelated",
                            "created_by": "bob@example.test",
                            "start": start.isoformat(),
                            "end": end.isoformat(),
                            "all_day": False,
                        },
                    ],
                )
            if method == "DELETE":
                self.deletes.append(path)
                return httpx.Response(204)
            if method == "GET" and path == "/api/events/created-by-smoke":
                return httpx.Response(404, json={"detail": "event_not_found"})
            raise AssertionError(f"unexpected fake API request {method} {path}")

    api = FakeApi()
    smoke_test._cleanup(api, None, start, end, marker, "alice@example.test")
    assert api.deletes == ["/api/events/created-by-smoke"]
