# Shared Calendar G2 Demo Script (3–5 minutes)

**Status:** Prepared, not performed. This is a rehearsal outline, not evidence of a live demo.

## Do not start until these preconditions pass

- Backend and frontend integrated builds are deployed and verified. The current backend deployment
  responds to `/health` but exposes only `/health` in OpenAPI; the frontend project has no
  deployment URL. Therefore the live demo is currently blocked.
- Alice and Bob are dedicated allow-listed assessment accounts with access to a disposable shared
  test calendar; the backend uses an isolated test database.
- Each Claude connector uses the correct user's MCP credential. Never display a credential,
  cookie, OAuth page containing codes, or environment-variable editor.
- Confirm both sessions and calendar permissions before creating events. Use
  `Asia/Kolkata` throughout. If any check fails, stop before mutating calendar data.
- Use a unique prefix such as `G2-DEMO-<run-id>`. Record only event IDs created by this demo.

## Windows and recording setup

Arrange three windows: Claude, the frontend, and Google Calendar. Keep the browser signed in as the
user being demonstrated and keep the test calendar visible. Start the recording only after closing
terminal windows and settings pages that might show secrets. Use the machine's approved recorder
(Windows Game Bar is an option if enabled). Narrate the event times as India Standard Time (IST).

## Timed run of show and sample prompts

1. **Identity and availability (30–45 seconds).** Show Alice's authenticated frontend profile.
   In Claude ask: “Who am I, what time is it in India, and list my events for tomorrow.” Confirm
   `whoami`, `get_current_time`, and `list_events` return the same user and the intended IST window.

2. **Create and sync (45 seconds).** Ask: “Create a 30-minute event titled
   `G2-DEMO-<run-id>-Alice` tomorrow at 11:00 AM India time, with description `assessment demo`.”
   Confirm the tool reports success, record its returned event ID, then show the same event in
   Google Calendar and the frontend with Alice as creator.

3. **Conflict (45–60 seconds).** Switch to Bob's dedicated connector/session. Ask: “Schedule
   `G2-DEMO-<run-id>-Bob` tomorrow from 11:00 to 11:30 AM India time.” Show the rejected conflict,
   the conflicting owner and time, and only the alternative slots returned by the backend. Make
   clear the overlapping event was not created.

4. **Book a returned alternative (30–45 seconds).** Ask: “Book the second alternative you just
   returned for `G2-DEMO-<run-id>-Bob`.” Confirm the selected time matches the backend response,
   then refresh the frontend and show both events with distinct owner labels.

5. **Update and ownership (30–45 seconds).** Ask Alice to move her demo event to a free test time.
   Verify the event ID and creator attribution remain unchanged. If a separately prepared
   read-only identity exists, show its write rejection; do not alter Alice/Bob permissions for the
   demonstration.

6. **Delete and cleanup (30–45 seconds).** After verbal confirmation, delete only the Alice and
   Bob event IDs created above. Verify each is absent through the API, Google Calendar, and
   refreshed frontend. Leave all pre-existing events untouched.

These prompts assume the listed tool behavior and live configuration; they are examples to use
only after the backend's actual `tools/list` schema and deployed routes have been verified. Do not
claim a step succeeded until you observe it in the live system.

## Evidence to capture

Record the deployed commit and both URLs, the non-secret Alice/Bob labels, test resource labels,
tools invoked, event IDs created during the run, returned conflict details and alternatives,
selected alternative, Google Calendar/frontend observations, authorization result, audit record
presence, and deletion verification. Save exact test commands and exit codes separately from the
video. Review screenshots, logs, and recording for tokens, cookies, OAuth codes, and settings
before sharing.

## Recovery and stop rules

- If login expires, stop the event flow and sign in again through the configured Google OAuth link.
- If event listing, permissions, or cleanup verification fails, do not retry with a broader delete.
  Record the event ID and failure, then ask the owner to inspect the test calendar.
- If the conflict response contains no valid alternative, do not invent one; report what the
  backend returned.
- If any service is unavailable or live preconditions are missing, show no fabricated UI or logs.
  End the recording or present the blocker as an unverified item.
