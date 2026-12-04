"""Opt-in 20-round Alice/Bob conflict race against a dedicated live test environment.

This script reads the exact calendar lock row directly from MongoDB to verify cleanup. It never
adds a public lock-inspection API, and it deletes only events returned by or uniquely matched to
this run's own requests.
"""

from __future__ import annotations

import argparse
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from pymongo import MongoClient, ReadPreference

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
    safe_http_detail,
)

ROUNDS = 20


def _request_with_lock_busy_retry(api: SessionApi, payload: dict[str, str]):
    for attempt in range(4):
        response = api.request("POST", "/api/events", json=payload)
        if response.status_code != 503 or safe_http_detail(response) != "calendar_busy" or attempt == 3:
            return response
        retry_after = response.headers.get("retry-after", "1")
        try:
            delay = min(max(float(retry_after), 0.1), 5.0)
        except ValueError:
            delay = 1.0
        time.sleep(delay)
    raise AssertionError("unreachable retry loop")


def _read_lock_collection(config):
    client = None
    try:
        client = MongoClient(
            config.mongo_uri,
            serverSelectionTimeoutMS=5000,
            tz_aware=True,
            readPreference=ReadPreference.PRIMARY,
        )
        database = client[config.mongo_database]
        collection = database["locks"]
        collection.find_one({"_id": f"calendar:{config.shared_calendar_id}"}, {"_id": 1})
        return client, collection
    except Exception as error:
        if client is not None:
            client.close()
        raise ConfigurationUnavailable(
            f"MongoDB lock verification is unavailable ({type(error).__name__}); no event requests were sent"
        ) from None


def _assert_no_lock(collection, lock_id: str, *, phase: str) -> None:
    try:
        leftover = collection.find_one({"_id": lock_id}, {"_id": 1})
    except Exception as error:
        raise LiveCheckFailure(f"MongoDB lock verification failed during {phase} ({type(error).__name__})") from None
    if leftover is not None:
        raise LiveCheckFailure(f"calendar mutation lock remained after {phase}; no lock data was printed")


def _cleanup_ids(apis: tuple[SessionApi, SessionApi], ids: set[str]) -> list[str]:
    failures: list[str] = []
    for event_id in ids:
        deleted = False
        for api in apis:
            try:
                response = api.request("DELETE", f"/api/events/{event_id}")
            except LiveCheckFailure:
                continue
            if response.status_code in (204, 404):
                try:
                    deleted = api.request("GET", f"/api/events/{event_id}").status_code == 404
                except LiveCheckFailure:
                    deleted = False
                break
        if not deleted:
            failures.append(event_id)
    return failures


def _event_id(response) -> str | None:
    if response.status_code != 201:
        return None
    try:
        payload = response.json()
    except ValueError:
        return None
    value = payload.get("id") if isinstance(payload, dict) else None
    return value if isinstance(value, str) and value else None


def _matches_slot(event: dict, start: datetime, end: datetime) -> bool:
    interval = event_interval(event, start.tzinfo)
    if interval is None:
        return False
    return interval[0] < end.astimezone(UTC) and start.astimezone(UTC) < interval[1]


def _script_event_ids(events: list[dict], marker: str, emails: set[str]) -> set[str]:
    titles = {f"{marker}-ALICE", f"{marker}-BOB"}
    return {
        event["id"]
        for event in events
        if event.get("title") in titles
        and event.get("description") == marker
        and isinstance(event.get("created_by"), str)
        and event["created_by"].casefold() in emails
        and isinstance(event.get("id"), str)
    }


def run_race() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_arguments(parser)
    args = parser.parse_args()
    config = load_config(args, require_mongo=True)
    zone = ZoneInfo(config.calendar_tz)
    alice = SessionApi(config, config.alice_session)
    bob = SessionApi(config, config.bob_session)
    mongo_client = None
    passed = 0
    failed = 0
    run_marker = uuid.uuid4().hex
    try:
        alice_email, alice_can_write = read_user(alice, label="Alice")
        bob_email, bob_can_write = read_user(bob, label="Bob")
        if alice_email.casefold() == bob_email.casefold():
            raise LiveCheckFailure("Alice and Bob sessions resolved to the same identity")
        if not alice_can_write or not bob_can_write:
            raise LiveCheckFailure("both race-test users must have shared-calendar write access")

        mongo_client, locks = _read_lock_collection(config)
        lock_id = f"calendar:{config.shared_calendar_id}"
        initial_lock = locks.find_one({"_id": lock_id}, {"_id": 1, "expires_at": 1})
        if initial_lock is not None:
            expiry = initial_lock.get("expires_at")
            if not isinstance(expiry, datetime) or expiry.tzinfo is None:
                raise ConfigurationUnavailable("the shared calendar lock is already held; refusing to start live races")
            if expiry > datetime.now(UTC):
                raise ConfigurationUnavailable("the shared calendar lock is already held; refusing to start live races")

        now = datetime.now(UTC)
        local_now = now.astimezone(zone)
        range_start = datetime.combine(local_now.date(), datetime.min.time(), zone)
        range_end = datetime.combine(local_now.date() + timedelta(days=90), datetime.min.time(), zone)
        alice_events = list_events(alice, range_start, range_end, label="Alice")
        bob_events = list_events(bob, range_start, range_end, label="Bob")
        if {event.get("id") for event in alice_events} != {event.get("id") for event in bob_events}:
            raise LiveCheckFailure("Alice and Bob did not see the same shared-calendar event set")
        slots = find_free_slots(alice_events + bob_events, zone, now, count=ROUNDS, horizon_days=90)
        if len(slots) < ROUNDS:
            raise ConfigurationUnavailable(
                f"only {len(slots)} safe 30-minute slots are free in the next 90 days; no race requests were sent"
            )

        print(f"Starting {ROUNDS} rounds against configured live environment; run marker: {run_marker}")
        for round_number, (start, end) in enumerate(slots, 1):
            marker = f"T010-RACE-{run_marker}-R{round_number:02d}"
            payloads = (
                {
                    "title": f"{marker}-ALICE",
                    "description": marker,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "time_zone": config.calendar_tz,
                },
                {
                    "title": f"{marker}-BOB",
                    "description": marker,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "time_zone": config.calendar_tz,
                },
            )
            pair = (alice, bob)
            responses = []
            transport_errors: list[str] = []
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [executor.submit(_request_with_lock_busy_retry, api, payload) for api, payload in zip(pair, payloads)]
                for future in futures:
                    try:
                        responses.append(future.result())
                    except LiveCheckFailure as error:
                        responses.append(None)
                        transport_errors.append(str(error))
                    except Exception as error:
                        responses.append(None)
                        transport_errors.append(type(error).__name__)

            created_ids = {
                event_id
                for response in responses
                if response is not None and (event_id := _event_id(response)) is not None
            }
            round_error: str | None = None
            statuses = [response.status_code if response is not None else 0 for response in responses]
            if transport_errors:
                round_error = "one or more booking requests had a transport failure"
            if sorted(statuses) != [201, 409]:
                round_error = round_error or f"expected one 201 and one 409, got {statuses}"
            else:
                winner_index = statuses.index(201)
                loser_index = statuses.index(409)
                winner_id = _event_id(responses[winner_index])
                try:
                    loser_payload = responses[loser_index].json()
                except (AttributeError, ValueError):
                    loser_payload = None
                conflict_ids = {
                    item.get("event_id")
                    for item in (loser_payload.get("conflicts", []) if isinstance(loser_payload, dict) else [])
                    if isinstance(item, dict)
                }
                if winner_id is None or winner_id not in conflict_ids:
                    round_error = "losing response did not identify the winning event as its conflict"

            try:
                alice_after = list_events(alice, start - timedelta(minutes=1), end + timedelta(minutes=1), label="Alice verification")
                bob_after = list_events(bob, start - timedelta(minutes=1), end + timedelta(minutes=1), label="Bob verification")
                created_ids.update(_script_event_ids(alice_after, marker, {alice_email.casefold(), bob_email.casefold()}))
                created_ids.update(_script_event_ids(bob_after, marker, {alice_email.casefold(), bob_email.casefold()}))
                alice_matching = [event for event in alice_after if _matches_slot(event, start, end)]
                bob_matching = [event for event in bob_after if _matches_slot(event, start, end)]
                if len(alice_matching) != 1 or len(bob_matching) != 1:
                    round_error = round_error or "the race did not produce exactly one visible event in the target slot"
                elif alice_matching[0].get("id") != bob_matching[0].get("id"):
                    round_error = round_error or "Alice and Bob saw different event ids in the target slot"
                elif created_ids and alice_matching[0].get("id") not in created_ids:
                    round_error = round_error or "the visible event was not returned by this run's successful request"
            except LiveCheckFailure as error:
                if transport_errors:
                    cleanup_failures = _cleanup_ids(pair, created_ids)
                    if cleanup_failures:
                        raise LiveCheckFailure(
                            f"request outcome was ambiguous; cleanup by returned event id failed in round {round_number}"
                        ) from None
                    raise LiveCheckFailure(
                        f"request outcome was ambiguous and event verification failed in round {round_number}; "
                        f"inspect only this run marker if cleanup is needed: {run_marker}"
                    ) from None
                round_error = round_error or str(error)

            try:
                _assert_no_lock(locks, lock_id, phase=f"round {round_number}")
            except LiveCheckFailure as error:
                round_error = round_error or str(error)

            cleanup_failures = _cleanup_ids(pair, created_ids)
            if cleanup_failures:
                raise LiveCheckFailure(f"round {round_number} cleanup failed for a script-created event; stopping safely")
            if created_ids:
                winner_api = pair[statuses.index(201)] if statuses.count(201) == 1 else alice
                for event_id in created_ids:
                    verification = winner_api.request("GET", f"/api/events/{event_id}")
                    if verification.status_code != 404:
                        round_error = round_error or "script-created event remained after cleanup"
            _assert_no_lock(locks, lock_id, phase=f"round {round_number} cleanup")

            if round_error:
                failed += 1
                print(f"FAIL round {round_number:02d}: {round_error}")
            else:
                passed += 1
                print(f"PASS round {round_number:02d}: one create, one conflict, one event, no lock")

        print(f"Race summary: {passed}/{ROUNDS} passed, {failed} failed.")
        return 0 if failed == 0 else 1
    finally:
        if mongo_client is not None:
            mongo_client.close()
        alice.close()
        bob.close()


def main() -> int:
    try:
        return run_race()
    except ConfigurationUnavailable as error:
        print(f"UNAVAILABLE: {error}", file=sys.stderr)
        return 2
    except LiveCheckFailure as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"FAIL: unexpected {type(error).__name__}; details suppressed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
