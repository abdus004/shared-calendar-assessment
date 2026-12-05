# Shared Calendar G2 Demo Script (3–5 minutes)

**Status:** Prepared, not performed. Use only after G2 prerequisites are ready. Do not present this procedure as evidence of a live demo.

## Preconditions

- The current integrated backend and frontend builds are deployed and their `/health` and `/openapi.json` responses are verified.
- Alice and Bob are dedicated allow-listed test accounts with access to a disposable shared test calendar.
- The backend uses a separate test database. The Claude connector is configured with the intended user's issued MCP credential; never show the credential on screen.
- Both browser sessions work, and the system clock/calendar timezone is `Asia/Kolkata`.
- Use a unique title prefix such as `G2-DEMO-<date-time>` and record only event IDs created during this demo. Never clean up by deleting a broad date range.

## Run of show

1. **(30–45 sec) Alice identity and calendar:** Show Alice signed in to the frontend. In Claude, call `whoami`, `get_current_time`, and `list_events` for the demo window. Confirm the displayed identity and IST offsets; do not reveal token settings.
2. **(45 sec) Create and synchronize:** Ask Claude to create a uniquely named event at a free test time. Confirm the tool reports success, the event appears in Google Calendar, and the frontend refresh shows the same event with Alice as creator.
3. **(45–60 sec) Conflict:** Switch to Bob's dedicated Claude credential/session. Request an overlapping event. Show the returned conflict owner and time and the backend-provided alternatives. Do not claim the rejected booking was created.
4. **(30–45 sec) Alternative booking:** Ask Bob to book one returned alternative. Confirm success and refresh the frontend; show both shared events and their creator labels.
5. **(30–45 sec) Update and authorization:** Update a demo event with the owning/authorized user, verify creator attribution remains stable, then demonstrate a read-only-user write rejection if a dedicated read-only test identity is configured.
6. **(30–45 sec) Deletion and cleanup:** Ask for explicit confirmation, delete only the uniquely identified events created by this demo, and verify deletion in the API, Google Calendar, and frontend. Leave pre-existing events untouched.

## Evidence to record after the live run

Record the actual deployment commit and URLs; Alice/Bob identities using non-secret labels; tool names invoked; event IDs created by the run; conflict and alternative results; Google Calendar and frontend observations; authorization result; audit record presence; cleanup result; and exact command/test outputs. Redact cookies, bearer keys, OAuth credentials, and secret environment values from screenshots and logs.

If any precondition is absent, stop before creating or changing events and report the missing prerequisite.
