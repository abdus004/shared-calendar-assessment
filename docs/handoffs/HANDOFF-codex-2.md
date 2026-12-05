# T-013 Handoff — MCP Calendar Tools

## Status

**LOCALLY TESTED.** T-013 MCP tools and Claude skill integration are implemented on `integration/calendar-full-stack`. This does not complete G2 and has not been deployed, pushed, or verified against live Google Calendar or MongoDB Atlas.

## Implemented

- Preserved `ping` and `whoami`; registered `get_current_time`, `list_events`, `create_event`, `update_event`, `delete_event`, and `suggest_slots` with discoverable MCP schemas.
- Added an in-process `httpx.ASGITransport` client that forwards the original MCP Authorization header to the existing FastAPI event/slot routes. It uses the same app instance and supplies the configured `FRONTEND_ORIGIN` for internal state-changing calls; it never trusts caller identity or Origin to construct the internal request.
- Enabled database-backed MCP bearer authentication on the existing event and slot routes. Each API call revalidates the credential, user status, normalized email, and bound Google subject before deriving the event-service user. Browser-cookie auth remains available for the web routes; auth routes are unchanged.
- Tools delegate event CRUD, availability, permissions, conflict detection, locks, and Google operations to existing backend services. Errors are returned as sanitized structured results, preserving the backend's authoritative 409 conflict and alternative-slot data.
- Added fake-gateway MCP integration tests for tool discovery/schema, identity isolation, timed CRUD, owner attribution, conflict details/alternatives, slot delegation, read-only permission denial, expiry/revocation/invalid credentials, sanitized provider and database failures, and competing bookings during a deliberately delayed provider write. The concurrency test confirms a single event and no leftover lock.
- Replaced the placeholder `skill/shared-calendar/SKILL.md` with actual tool schemas and safe scheduling/confirmation guidance. Added `docs/MCP_CONNECTOR.md` with connector setup and live-testing boundaries.

## Files changed

- `backend/app/main.py`
- `backend/app/mcp_server/server.py`
- `backend/app/mcp_server/tools.py`
- `backend/app/mcp_server/client.py` (new)
- `backend/app/routers/events.py`
- `backend/tests/integration/test_mcp_calendar_tools.py` (new)
- `skill/shared-calendar/SKILL.md`
- `docs/MCP_CONNECTOR.md` (new)
- `docs/handoffs/HANDOFF-codex-2.md` (new)
- `README.md`
- `docs/G2_READINESS_REPORT.md`
- `docs/G2_EXECUTION_REPORT.md` (new)
- `docs/DEMO_SCRIPT.md` (new)
- `docs/DEPLOYMENT.md` (new)

No frontend source, requirements, task board, central handoff, secrets, or protected files were modified. T-012 remains in its separate worktree. The primary worktree's known untracked `backend/.gitignore` and `docs/reviews/T-008-authentication-security-review.md` and untracked `diagnose_loopback.py` remain present and untouched.

## Verification

Commands were run from `backend/` unless stated otherwise. The integration test process requires local networking permission in this Windows environment; the restricted run stalled before output, while the same test command completed successfully with local networking enabled.

- `.\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests/integration/test_mcp_calendar_tools.py` — **4 passed**.
- `.\.venv\Scripts\python.exe -m pytest -q -rs` — **229 passed, 2 skipped**, 2 dependency deprecation warnings.
- `.\.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- `.\.venv\Scripts\python.exe -m pip check` — `No broken requirements found`.
- `git diff --check` — passed.
- From `frontend/`, `.\node_modules\.bin\vitest.cmd run` — **19 passed** (4 files); `npm run typecheck` — passed; `npm run build` — passed (54 modules).

Skipped tests:

- `tests/integration/test_locks_atlas.py` — `MONGODB_TEST_URI` is not configured.
- `tests/integration/test_mcp_mount_live.py` — `MCP_TEST_BASE_URL` and a locally issued `MCP_TEST_BEARER_TOKEN` are not configured.

No live Atlas, Google OAuth, Google Calendar, Claude connector, Vercel, smoke-test, or 20-round race execution was performed.

## Configuration and remaining limits

The integration worktree has no `backend/.env`; inspected live-test environment variable names were unset (`MONGODB_TEST_URI`, `MONGODB_URI`, `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`, `MCP_KEY_PEPPER`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `SHARED_CALENDAR_ID`, and T-010 Alice/Bob test settings). Values were not read or printed.

G2 remains blocked on an isolated Atlas test database, dedicated disposable shared test calendar with Alice/Bob test accounts, production environment configuration, deployment of the integrated branch, and live verification. The existing backend deployment was previously verified as stale and did not expose integrated event routes; this work does not alter or deploy it. Production publishing/configuration requires separate explicit confirmation and must not target personal calendar data.

## G2 execution update (2026-12-05)

- Verified actual local branch `integration/calendar-full-stack`, HEAD `3e3cb74b443a308af633a8ad152bb032e8323db6`; no merge, push, or deployment performed.
- Read-only Vercel checks: backend project exists, FastAPI preset, root `.`, Git not connected. `/health` on the project alias returned HTTP 200; `/openapi.json` exposed only `/health`. Production variable names listed were only `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`; values were not inspected.
- Created the authorized empty Vercel project `shared-calendar-frontend` and configured root `frontend`, Vite preset, install `npm ci`, build `npm run build`, output `dist`. It is not Git-connected and has not been deployed; it has no production URL yet. No environment variables were added.
- Environment variable presence checks showed the required local Atlas, OAuth, MCP live-test, and T-010 live-test names unset; no local `.env` files exist in this integration worktree.
- Read-only production GETs did not access event data: backend alias `/health` returned HTTP 200 and `/openapi.json` contained only `/health`.
- Full suite rerun: `229 passed, 2 skipped`. Atlas and live MCP tests remain skipped due to unset test variables. Frontend: 19 passed, typecheck and build passed. Smoke/race `--help` passed; both no-configuration runs exited `2` before contacting services.
- Added [`docs/G2_EXECUTION_REPORT.md`](../G2_EXECUTION_REPORT.md), [`docs/DEMO_SCRIPT.md`](../DEMO_SCRIPT.md), and [`docs/DEPLOYMENT.md`](../DEPLOYMENT.md); updated README and readiness report. G2 remains NOT READY / INCOMPLETE, with 0/14 criteria verified end-to-end live.

The concurrency verification is a deterministic fake-gateway/API test of the existing Mongo-style lock workflow; real Atlas atomic/index behavior and Google's provider-side completion semantics remain unverified. Google Calendar does not enforce the application's Mongo fencing token.

## Git and next action

- Working branch: `integration/calendar-full-stack`.
- Implementation commit: `10c5ae887023e63acd48f6b2468378b89920b8cc` (`feat(mcp): add authenticated calendar tools`).
- G2 documentation commit: `82c4172481cc25a7e3d5ee6efcdf4032c9511c0f` (`docs(g2): record live verification and blockers`).
- Push/merge/deploy: none.
- Exact next action: owner provisions a disposable shared calendar and dedicated Alice/Bob test accounts, an isolated Atlas test database, and the missing secure configuration. Then review the exact backend/frontend production deployment plan and explicitly authorize publication before live MCP, smoke, race, and G2 acceptance tests.
