"""Opt-in live smoke check for the deployed Shared Calendar API.

Sessions and deployment settings come from local environment variables only. This script deletes
only the event whose unique marker it created, or can positively identify after a timeout.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from _t010_support import (
    ConfigurationUnavailable,
    LiveCheckFailure,
    SessionApi,
    add_common_arguments,
    event_interval,
    find_free_slots,
    list_events,
    load_config,
    read_user,
    require_status,
)


def _range_for_days(now: datetime, zone: ZoneInfo, days: int = 45) -> tuple[datetime, datetime]:
    local = now.astimezone(zone)
    start = datetime.combine(local.date(), datetime.min.time(), zone)
    end = datetime.combine(local.date() + timedelta(days=days), datetime.min.time(), zone)
    return start, end


def _identify_own_event(
    api: SessionApi,
    start: datetime,
    end: datetime,
    marker: str,
    owner_email: str,
) -> str | None:
    events = list_events(api, start - timedelta(hours=1), end + timedelta(hours=1), label="smoke cleanup")
    matches = []
    for event in events:
        bounds = event_interval(event, start.tzinfo)
        if (
            event.get("title") == marker
            and event.get("description") == marker
            and isinstance(event.get("created_by"), str)
            and event["created_by"].casefold() == owner_email.casefold()
            and bounds is not None
            and bounds[0] == start.astimezone(UTC)
            and bounds[1] == end.astimezone(UTC)
            and isinstance(event.get("id"), str)
        ):
            matches.append(event)
    if len(matches) > 1:
        raise LiveCheckFailure("cleanup found multiple events with this run's unique marker; none were deleted")
    return matches[0]["id"] if matches else None


def _cleanup(
    api: SessionApi,
    event_id: str | None,
    start: datetime,
    end: datetime,
    marker: str,
    owner_email: str,
) -> None:
    try:
        identified_id = event_id or _identify_own_event(api, start, end, marker, owner_email)
    except LiveCheckFailure:
        raise LiveCheckFailure(
            f"cleanup could not confirm the outcome for this run's unique event marker {marker}"
        ) from None
    if identified_id is None:
        return
    response = api.request("DELETE", f"/api/events/{identified_id}")
    if response.status_code not in (204, 404):
        raise LiveCheckFailure(f"cleanup of this run's event failed (HTTP {response.status_code})")
    verify = api.request("GET", f"/api/events/{identified_id}")
    if verify.status_code != 404:
        raise LiveCheckFailure("cleanup verification failed for this run's event")


def run_smoke() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_arguments(parser)
    args = parser.parse_args()
    config = load_config(args)
    zone = ZoneInfo(config.calendar_tz)
    alice = SessionApi(config, config.alice_session)
    bob = SessionApi(config, config.bob_session)
    marker = f"T010-SMOKE-{uuid.uuid4().hex}"
    event_id: str | None = None
    event_start: datetime | None = None
    event_end: datetime | None = None
    owner_email = ""
    try:
        health = require_status(alice.request("GET", "/health"), 200, label="health")
        if not isinstance(health, dict) or health.get("status") != "ok":
            raise LiveCheckFailure("health response did not report status=ok")
        print("PASS health")

        owner_email, can_write = read_user(alice, label="Alice")
        bob_email, bob_can_write = read_user(bob, label="Bob")
        if owner_email.casefold() == bob_email.casefold():
            raise LiveCheckFailure("Alice and Bob sessions resolved to the same identity")
        if not can_write or not bob_can_write:
            raise LiveCheckFailure("both configured smoke-test users must have shared-calendar write access")

        now = datetime.now(UTC)
        range_start, range_end = _range_for_days(now, zone)
        alice_events = list_events(alice, range_start, range_end, label="Alice")
        bob_events = list_events(bob, range_start, range_end, label="Bob")
        if {event.get("id") for event in alice_events} != {event.get("id") for event in bob_events}:
            raise LiveCheckFailure("Alice and Bob did not see the same shared-calendar event set")
        slots = find_free_slots(alice_events, zone, now, count=1, horizon_days=45)
        if not slots:
            raise ConfigurationUnavailable("no safe 30-minute test slot was found in the next 45 days")
        event_start, event_end = slots[0]
        print("PASS authenticated sessions and shared-calendar reads")

        suggestion = require_status(
            alice.request(
                "GET",
                "/api/slots/suggest",
                params={
                    "date": event_start.date().isoformat(),
                    "duration_minutes": 30,
                    "around": event_start.strftime("%H:%M"),
                },
            ),
            200,
            label="slot suggestion",
        )
        working_hours = suggestion.get("working_hours") if isinstance(suggestion, dict) else None
        if not isinstance(working_hours, dict) or working_hours.get("time_zone") != config.calendar_tz:
            raise LiveCheckFailure("slot suggestion did not return the configured calendar timezone")
        print("PASS slot suggestions")

        created = require_status(
            alice.request(
                "POST",
                "/api/events",
                json={
                    "title": marker,
                    "description": marker,
                    "start": event_start.isoformat(),
                    "end": event_end.isoformat(),
                    "time_zone": config.calendar_tz,
                },
            ),
            201,
            label="create test event",
        )
        event_id = created.get("id") if isinstance(created, dict) else None
        if not isinstance(event_id, str) or not event_id:
            raise LiveCheckFailure("create response did not include an event id")
        if not isinstance(created.get("created_by"), str) or created["created_by"].casefold() != owner_email.casefold():
            raise LiveCheckFailure("created event attribution did not match the authenticated user")

        fetched = require_status(alice.request("GET", f"/api/events/{event_id}"), 200, label="read test event")
        if not isinstance(fetched, dict) or fetched.get("id") != event_id or fetched.get("title") != marker:
            raise LiveCheckFailure("event read did not return the event created by this run")
        bob_view = require_status(bob.request("GET", f"/api/events/{event_id}"), 200, label="Bob shared read")
        if not isinstance(bob_view, dict) or bob_view.get("id") != event_id:
            raise LiveCheckFailure("Bob could not read Alice's shared-calendar event")

        updated_title = f"{marker}-UPDATED"
        updated = require_status(
            alice.request("PATCH", f"/api/events/{event_id}", json={"title": updated_title}),
            200,
            label="update test event",
        )
        created_by = updated.get("created_by") if isinstance(updated, dict) else None
        if (
            not isinstance(updated, dict)
            or updated.get("title") != updated_title
            or not isinstance(created_by, str)
            or created_by.casefold() != owner_email.casefold()
        ):
            raise LiveCheckFailure("update changed the event title incorrectly or changed creator attribution")
        deleted = alice.request("DELETE", f"/api/events/{event_id}")
        if deleted.status_code != 204:
            raise LiveCheckFailure(f"delete test event expected HTTP 204, got {deleted.status_code}")
        event_id = None
        repeated_delete = alice.request("DELETE", f"/api/events/{created['id']}")
        if repeated_delete.status_code != 404:
            raise LiveCheckFailure("repeated delete did not return HTTP 404")
        print("PASS create/read/update/delete and cleanup")
    finally:
        try:
            if event_start is not None and event_end is not None and owner_email:
                _cleanup(alice, event_id, event_start, event_end, marker, owner_email)
        finally:
            alice.close()
            bob.close()


def main() -> int:
    try:
        run_smoke()
    except ConfigurationUnavailable as error:
        print(f"UNAVAILABLE: {error}", file=sys.stderr)
        return 2
    except LiveCheckFailure as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"FAIL: unexpected {type(error).__name__}; details suppressed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
