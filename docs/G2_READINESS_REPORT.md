# G2 Live Acceptance Readiness Report

**Date:** 2026-12-05 (Asia/Kolkata)  
**Branch:** `integration/calendar-full-stack`  
**Code/Test Baseline Commit:** `3e3cb74b443a308af633a8ad152bb032e8323db6`
**Overall G2 Readiness:** **NOT READY FOR LIVE EXECUTION (BLOCKED ON EXTERNAL PREREQUISITES & DEPLOYMENT)**

---

## 1. Local & Deployment-Readiness Verification Summary

### Verified Locally on `integration/calendar-full-stack`
- **Backend `pytest`:** `229 passed, 2 skipped` on current HEAD (`tests/integration/test_locks_atlas.py` skipped — `MONGODB_TEST_URI` unset; `tests/integration/test_mcp_mount_live.py` skipped — `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` unset). Focused MCP fake-gateway suite: `4 passed`.
- **Frontend `vitest`:** `19 passed` (`4` test files).
- **Frontend `tsc --noEmit` & `vite build`:** passed (`54` modules, `dist/` built).
- **`compileall` & `pip check`:** passed (`No broken requirements found`).
- **Live scripts safety:** `scripts/smoke_test.py --help`, `scripts/race_test.py --help`, and missing-config exit codes (`2`) verified without mutating any calendar or database.
- **FastAPI OpenAPI routes verified locally:** `['/health', '/api/auth/google/login', '/api/auth/google/callback', '/api/auth/logout', '/api/me', '/api/slots/suggest', '/api/events', '/api/events/{event_id}']`.

### Deployment Readiness Inspection
- **Vercel CLI & Account:** Read-only check on 2026-12-05: CLI 68.5.0 authenticated as `abdus004` (`salah-ent`).
- **Backend Vercel Project (`shared-calendar-backend`):**
  - Read-only project inspection reports the URL `https://shared-calendar-backend-ten.vercel.app`, root `.`, FastAPI preset, and Git Repository `Not connected`.
  - Latest listed production deployment is Ready at `https://shared-calendar-backend-ctxd6whdb-salah-ent.vercel.app`; project alias `https://shared-calendar-backend-ten.vercel.app` also responds.
  - Live GET to the project alias returned `/health` HTTP 200 with `{"status":"ok"}`. Live GET `/openapi.json` returned only the `/health` path. The deployed application therefore does not expose the integrated auth/events API and is not the current branch build.
  - Production environment variable **names** returned by Vercel CLI: only `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`. Required MongoDB, Google OAuth, Fernet, MCP pepper, calendar ID, allow-list, session, and timing variables are missing. No values were read or copied into this report.
  - **Added locally in prep:** `backend/vercel.json` setting `functions["app/main.py"].maxDuration = 60` (covers 5s lock wait + 8s Google API request timeouts).
  - **Critical startup guard:** `backend/app/config.py` (`validate_mcp_host_config`) fails startup if `VERCEL_ENV=production` or `APP_ENV=production` and `MCP_ALLOWED_HOSTS` is missing, empty, or contains `*`.
- **Frontend Vercel Project:** Created as `shared-calendar-frontend` on 2026-12-05, root `frontend`, Vite preset, `npm ci`, `npm run build`, output `dist`. It has no Git repository, deployment, or production URL yet. `frontend/vercel.json` rewrites `/api/(.*)` to the backend project alias above.
- **Live/Test Shell Env Vars:** `MONGODB_TEST_URI`, `MONGODB_URI`, `MONGODB_DB`, `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`, all `T010_*` live-test names, Google OAuth names, `FERNET_KEY`, `MCP_KEY_PEPPER`, and `SHARED_CALENDAR_ID` are unset in this environment; no `backend/.env` or `frontend/.env` exists in this worktree. Values were not read.

---

## 2. G2 Acceptance Criteria Status (14 Criteria)

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Live Alice and Bob authentication | **BLOCKED** | Mocked OAuth tests pass; integrated backend and frontend are not deployed, and Google/Mongo production environment variables are missing. |
| 2 | Live Google Calendar event listing and CRUD | **BLOCKED** | Backend suite passes locally (`229 passed, 2 skipped`), but live `/openapi.json` on `shared-calendar-backend-ten.vercel.app` contains only `/health`; no Alice/Bob sessions or isolated calendar are configured. |
| 3 | Live conflict detection and alternative slots | **BLOCKED** | Covered locally with fake gateway (`test_calendar_workflow.py`, `test_slots.py`), not executed against Google Calendar or deployed API. |
| 4 | All-day event acceptance (`AT-06`) | **BLOCKED** | Covered by unit/fake-gateway tests (`test_conflicts.py`, `test_calendar_workflow.py`), not verified with live Google Calendar UI all-day events. |
| 5 | Live Atlas lock contention | **BLOCKED** | `tests/integration/test_locks_atlas.py` skipped (`MONGODB_TEST_URI` unset). |
| 6 | Expired lease recovery | **BLOCKED** | Covered locally with `mongomock` (`test_locks.py`), skipped on real Atlas (`MONGODB_TEST_URI` unset). |
| 7 | Lock renewal and owner-checked release | **BLOCKED** | Covered locally with mocked delays (`test_events_service.py`, `test_locks.py`), unverified against real Atlas. |
| 8 | Lost-lease write prevention | **BLOCKED** | Covered locally with mocked lease-loss tests (`test_events_service.py`, `test_calendar_workflow.py`), unverified against real Atlas. Note: Google Calendar does not enforce Mongo fencing tokens. |
| 9 | Required 20-round Alice/Bob concurrent booking race test (`AT-07`) | **BLOCKED** | `scripts/race_test.py` help/missing-config exit (`2`) verified, but live execution is blocked without `T010_*` and `MONGODB_TEST_URI`. |
| 10 | Exactly one successful booking and one event per round | **BLOCKED** | Assertions exist in `scripts/race_test.py`, zero live rounds executed. |
| 11 | No leftover locks | **BLOCKED** | Lock cleanup verification exists in `scripts/race_test.py`, zero live rounds executed. |
| 12 | Live deployed MCP authentication | **BLOCKED** | `tests/integration/test_mcp_mount_live.py` skipped (`MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` unset); live OpenAPI exposes only `/health`, and no valid dedicated test bearer credential is configured. |
| 13 | OpenAPI snapshot | **NOT RUN** | Verified `app.openapi()` generates 8 paths locally, but contract freeze snapshot cannot be finalized until live G2 acceptance passes. |
| 14 | Independent G2 review evidence | **BLOCKED** | No standalone G2 review artifact exists in `integration/calendar-full-stack`; `docs/TEST_REPORT.md` and `docs/PROJECT_STATUS.md` remain bootstrap-era stale. |

---

## 3. Missing Prerequisites & Required Owner Actions

1. **Disposable Shared Google Calendar + Alice & Bob Test Accounts:** Provision a dedicated disposable test calendar (never personal calendars), verify both Alice and Bob allow-listed Google accounts have `writer`/`owner` access in Google Calendar, and confirm Google Cloud OAuth Consent Screen + Web OAuth Client (`https://<frontend>.vercel.app/api/auth/google/callback` and `http://localhost:5173/api/auth/google/callback`).
2. **Dedicated MongoDB Atlas Test Database (`MONGODB_TEST_URI`):** Provide an isolated Atlas test database/cluster URI (and `MONGODB_DB`) with network access enabled for Vercel and local test execution.
3. **Vercel Production Env Vars & Deployment:**
   - `shared-calendar-frontend` has been created with root `frontend/` and Vite build settings, but is not connected to Git or deployed. After a production deployment is separately authorized, record its assigned domain and ensure `frontend/vercel.json` points to the backend URL.
   - Configure all missing Production env vars on `shared-calendar-backend`: `APP_ENV=production`, `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `ALLOWED_EMAILS`, `SESSION_TTL_HOURS=24`, `SESSION_COOKIE_NAME=__Host-session`, `MCP_ALLOWED_HOSTS=shared-calendar-backend-ten.vercel.app`, `MCP_MAX_REQUEST_BODY_BYTES=1048576`, `WORKDAY_START=09:00`, `WORKDAY_END=18:00`, `SLOT_GRID_MINUTES=30`, `LOCK_LEASE_SECONDS=15`, `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS=8`.
   - Deploy `integration/calendar-full-stack` (backend from `backend/`, frontend from `frontend/`) once authorized.
4. **Live Test Credentials (Local Env Only, Never Committed):**
   - Sign in as Alice and Bob through the deployed frontend to create verified `users` + `sessions` records.
   - Issue a test MCP key via `backend/scripts/issue_mcp_key.py` for `MCP_TEST_BEARER_TOKEN`.
   - Set `MONGODB_TEST_URI`, `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`, and `T010_*` locally to execute `test_locks_atlas.py`, `test_mcp_mount_live.py`, `smoke_test.py`, and `race_test.py`.

## Revalidation note (2026-12-05)

Current branch/HEAD: `integration/calendar-full-stack` / `400f4f006d35c1f1c0e07c1067e6dea69ec1dd5b`.
The backend suite was rerun in the authorized normal execution environment and completed with
**229 passed, 2 skipped** (18.23s, exit 0). The skips remain the opt-in Atlas and live MCP tests
because test-only configuration is unavailable. `compileall` and `pip check` passed. Frontend
Vitest passed **19/19** when run serially; typecheck and production build passed. No live Atlas,
OAuth, Google Calendar mutation, Alice/Bob smoke or race verification occurred.

The primary worktree does contain an existing `backend/.env`; only presence of variable names was
checked and no values were displayed, copied, or modified. It lacks `APP_ENV`,
`MCP_MAX_REQUEST_BODY_BYTES`, and `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS` entries (the app may
have development defaults), and is not present in this integration checkout. The test-specific
`MONGODB_TEST_URI`, Alice/Bob session/target variables, and live MCP test credentials are
unavailable. Vercel's production environment inspection showed only the names `MCP_ALLOWED_HOSTS`
and `CALENDAR_TZ`; values were not inspected. Backend OpenAPI still exposes only `/health`; frontend
has no deployment URL. The readiness verdict therefore remains **NOT READY**.

In the restricted sandbox, Python 3.12 pytest blocked before test coroutine entry while creating
the asyncio loopback self-pipe in `socket._fallback_socketpair`; the selector-loop attempt hit the
same restricted loopback accept. This is an execution-environment limitation, not evidence of a
test failure. The full suite passed outside that restriction. See
[`G2_EXECUTION_REPORT.md`](G2_EXECUTION_REPORT.md) and
[`FINAL_RUN_AND_RECORD_GUIDE.md`](FINAL_RUN_AND_RECORD_GUIDE.md) for exact commands and safe next
steps.
