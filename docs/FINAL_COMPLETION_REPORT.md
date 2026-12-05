# Final Completion Report and Submission Pack

Date: 2026-12-05 (Asia/Calcutta)

## Overall status

**NOT READY.** Both production deployments and the frontend-origin OAuth callback are live. The end-to-end browser login returned authenticated profile data, but the profile maps to calendar role `owner` and has not been independently identified as dedicated Alice. Live event mutations, Bob identity, Atlas isolated integration, authenticated MCP tools, and Claude connector execution remain unverified or blocked. Do not present this as completed G2 acceptance.

## Repository and deployment

- Branch: `integration/calendar-full-stack`
- OAuth implementation commit: `f27a4ec2a34cb491649e4321e63fe146ee88616d`
- Backend production alias: https://shared-calendar-backend-ten.vercel.app
- Backend deployment: https://shared-calendar-backend-8666l40k6-salah-ent.vercel.app (deployment `dpl_EPKT3zqiZPBk4zTHYgX3RYPjCJsV`)
- Frontend: https://shared-calendar-frontend-lovat.vercel.app
- Backend and frontend Vercel projects remain Git-disconnected. No push or merge was performed.
- The callback is `https://shared-calendar-frontend-lovat.vercel.app/api/auth/google/callback`; the frontend rewrite forwards `/api/(.*)` to the backend's same `/api/$1` route.

## Evidence matrix

| Requirement | Status | Evidence / limitation |
| --- | --- | --- |
| Production backend deployment | VERIFIED | Vercel deployment READY and existing production alias updated. |
| Frontend deployment | VERIFIED | Existing production frontend returned HTTP 200. |
| Backend health and OpenAPI | VERIFIED | `/health` 200; `/openapi.json` returned the auth, event, slot and health routes. |
| OAuth redirect and PKCE | VERIFIED | Frontend-proxy login returned Google authorization redirect with exact frontend callback, state, and S256 challenge. |
| Google Cloud callback allowlist | VERIFIED | Existing Web Client shows the exact frontend callback while retaining the existing entries. |
| Production variables | VERIFIED | Required names present; expected callback, frontend origin, production, cookie, host, timezone, scheduling, lease and timeout settings matched without displaying values. OAuth client ID matched the existing Web Client. |
| Frontend-origin callback proxy | VERIFIED | Callback without state reached backend validation and returned `400 oauth_state_invalid`, not Vercel NOT_FOUND. |
| Browser session accepted | VERIFIED | The frontend returned authenticated profile/calendar JSON and showed signed-in controls. The profile role is `owner`; it is not confirmed as Alice. The cookie value was not read. |
| Exact `/api/me` HTTP status and Alice mapping | BLOCKED | Authenticated profile JSON was observed, but the numeric status was not captured and the identity is not mapped to dedicated Alice. |
| Session cookie attributes | VERIFIED | Code uses `__Host-session` in production, Secure, HttpOnly, SameSite=Lax, Path=/, and no Domain; local callback test asserts these. The production Set-Cookie attributes were not directly captured. |
| Logout and post-logout rejection | NOT TESTED | Not performed because the active session is not confirmed to be the dedicated Alice test identity. |
| Bob authentication / separation | BLOCKED | Dedicated Bob browser session not established. |
| Google Calendar CRUD / conflicts | BLOCKED | Disposable shared-calendar status is not confirmed. No live event was deliberately created, updated, or deleted. The frontend auto-loaded its calendar view during login; no event was changed. |
| Atlas persistence / locking | BLOCKED | No isolated `MONGODB_TEST_URI` is available in the integration worktree. Historical read-only Atlas ping does not constitute current isolated integration verification. |
| MCP authentication | PARTIAL | Unauthenticated initialize returned 401. No valid dedicated bearer was available for initialize, tools/list, or tool calls. |
| Claude connector | NOT TESTED | No authenticated remote connector invocation was performed. |

## Test and check results

- Backend suite previously completed on the integrated source: **229 passed, 2 skipped**. Skips require `MONGODB_TEST_URI` and live MCP URL/bearer configuration. This suite was not rerun after the commit in this execution.
- Focused callback regression command attempted: `.venv\Scripts\python.exe -m pytest tests/integration/test_auth_routes.py::test_callback_persists_only_verified_google_subject_and_sets_secure_cookie -q`. It stalled without output and was interrupted (exit 1); do not count it as passed.
- Earlier integrated frontend baseline: **19 tests passed**; TypeScript typecheck and production build passed. Not rerun in this execution because frontend code did not change.
- Earlier `compileall` and `pip check` passed. `git diff --check` passed after the OAuth commit; only existing LF/CRLF warnings were emitted for unstaged docs.
- Live probes: health 200; OpenAPI 200; frontend 200; proxy login 302 with correct callback/state/PKCE; proxy callback without state 400; anonymous `/api/me` 401; unauthenticated MCP initialize 401. Authenticated `/api/me` returned a profile, but its numeric HTTP status was not captured from DevTools and is not claimed as an observed status code here.

## Architecture overview

Google OAuth Authorization Code + PKCE and verified ID-token claims establish the browser user. The backend stores hashed opaque sessions and encrypted refresh tokens in MongoDB. The frontend uses same-origin `/api/*` rewrites and browser credentials. Event routes delegate to the shared Google Calendar gateway and event service, which apply permissions, validation, overlap detection and MongoDB locking. MCP uses separate DB-backed bearer keys and invokes the same services; the key determines identity. Google Calendar is the source of truth; frontend code does not store OAuth tokens.

## Local commands

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pip check
```

From `frontend/`:

```powershell
npm ci
npm test -- --reporter=dot
npm run typecheck
npm run build
```

Show the safe opt-in live-test help from repository root:

```powershell
.\backend\.venv\Scripts\python.exe scripts\smoke_test.py --help
.\backend\.venv\Scripts\python.exe scripts\race_test.py --help
```

Do not run live smoke/race commands until the target calendar and database are confirmed disposable and the required dedicated session variables are configured.

## Required owner actions

1. Confirm whether the authenticated `owner` profile in the browser is the intended dedicated Alice assessment account; if not, use the correct dedicated Alice account and return to the frontend.
2. Establish a separate dedicated Bob session and confirm the shared calendar's Alice/Bob roles.
3. Confirm that `SHARED_CALENDAR_ID` refers to a disposable assessment calendar before any event tests.
4. Configure an isolated Atlas test database and `MONGODB_TEST_URI` locally; do not send the URI in chat.
5. Issue a dedicated MCP key for the authenticated test user. From `backend/`, use `python -m scripts.issue_mcp_key <test-email> --label assessment`; keep the one-time output in a secure local terminal and put it into the local `MCP_TEST_BEARER_TOKEN` setting. Never put it in chat or Git.
6. Configure `T010_BASE_URL`, `T010_FRONTEND_ORIGIN`, `T010_ALICE_SESSION`, `T010_BOB_SESSION`, `T010_MONGODB_DB`, `T010_SHARED_CALENDAR_ID`, `MCP_TEST_BASE_URL`, and `MCP_TEST_BEARER_TOKEN` only in secure local test configuration.
7. Connect Claude's custom remote MCP connector only after valid tool discovery works with a dedicated test key.

## Demo script (3–5 minutes, gated on the actions above)

**0:00–0:30 — Show the deployed app.** Open the frontend and backend health/OpenAPI in tabs. Say: “This is the deployed shared-calendar application. Google Calendar is the source of truth, and times are presented in Asia/Kolkata.” Show Alice's verified test profile only after the account mapping is confirmed.

**0:30–1:10 — Alice checks availability in Claude.** Prompt: “Show my calendar for tomorrow.” Then: “Check whether a 30-minute meeting at 11:00 AM Asia/Kolkata is available. If it conflicts, show the conflicting owner and time and only alternatives returned by the backend. Do not book yet.”

**1:10–2:00 — Alice books a disposable event.** After inspecting availability, prompt: “Book the demo meeting at [selected available slot] with title ‘Assessment demo — Alice’.” Show the successful result in the frontend and Google Calendar. Use only a unique event created for this recording.

**2:00–2:50 — Bob demonstrates conflict handling.** Switch to Bob's separate session and request the same interval. Say: “The backend rejects overlapping bookings and returns the conflicting event details and genuine available alternatives. I will select one of those returned times.” Book only after selecting an alternative.

**2:50–3:40 — Synchronization and safe mutation.** Show both test users seeing data according to their permissions. Update or delete only an event created during this demo, then verify the result in the frontend and Google Calendar. Do not touch pre-existing events.

**3:40–4:20 — MCP behavior.** Show authenticated `ping`, `whoami`, `get_current_time`, `list_events`, and `suggest_slots`; show one safe demo event mutation only if the test calendar and key are verified. Never display connector authorization fields or tokens.

**4:20–5:00 — Close.** State the actual test counts and any remaining limitations. Do not claim a feature live-verified if the corresponding step was not completed.

## Windows recording and cleanup

Use Windows Game Bar if already enabled: open the intended browser/app, press `Win+G`, enable microphone capture, then `Win+Alt+R` to start and stop. Alternatively use an already installed OBS profile. Before recording, close Vercel/Google Cloud settings, environment editors, DevTools, and any screen containing cookies or keys; disable notifications. Use a unique demo prefix. Record only IDs created during the run and delete only those events. Stop immediately if the test target cannot be confirmed.

## Likely technical questions

- **How are conflicts detected?** The backend compares timezone-aware intervals with strict overlap (`a.start < b.end && b.start < a.end`), ignores cancelled and transparent/free events, and treats all-day ranges as exclusive-end date intervals.
- **How are races prevented?** Mutations acquire the shared-calendar MongoDB lease, validate ownership/fencing, recheck conflicts, bound provider requests, and safely release; Google Calendar itself does not enforce the MongoDB fencing token.
- **How is identity protected?** Browser sessions are opaque and hashed; MCP keys are separate HMAC-verified credentials bound to one user. Client arguments do not select the user.
- **What remains unverified?** Dedicated Alice/Bob sessions, isolated Atlas locking tests, live CRUD/conflict/race, authenticated MCP tools, and Claude connector execution.

## Submission email draft (do not send automatically)

Subject: Shared Calendar Assessment — submission status

Hello,

The integrated Shared Calendar application is deployed at https://shared-calendar-frontend-lovat.vercel.app with backend API at https://shared-calendar-backend-ten.vercel.app. The verified deployment and local test evidence are documented in `docs/FINAL_COMPLETION_REPORT.md`.

The project is not yet marked fully ready: dedicated Alice/Bob acceptance, isolated Atlas concurrency tests, live Google Calendar CRUD/conflict tests, authenticated MCP tool calls, and Claude connector execution remain outstanding. I will provide the final recording and acceptance evidence after those checks are completed.

Repository branch/commit: `integration/calendar-full-stack` / `f27a4ec2a34cb491649e4321e63fe146ee88616d`.

Regards,
[Name]