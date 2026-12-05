# G2 Live Acceptance Readiness Report

**Date:** 2026-12-05 (Asia/Kolkata)  
**Branch:** `integration/calendar-full-stack`  
**Base Verified Commit:** `9b587d96238173bf5f7b9662c8a286c6a8d557ba`  
**Overall G2 Readiness:** **NOT READY FOR LIVE EXECUTION (BLOCKED ON EXTERNAL PREREQUISITES & DEPLOYMENT)**

---

## 1. Local & Deployment-Readiness Verification Summary

### Verified Locally on `integration/calendar-full-stack`
- **Backend `pytest`:** `225 passed, 2 skipped` in `15.77s` (`tests/integration/test_locks_atlas.py` skipped — `MONGODB_TEST_URI` unset; `tests/integration/test_mcp_mount_live.py` skipped — `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` unset).
- **Frontend `vitest`:** `19 passed` (`4` test files).
- **Frontend `tsc --noEmit` & `vite build`:** passed (`54` modules, `dist/` built).
- **`compileall` & `pip check`:** passed (`No broken requirements found`).
- **Live scripts safety:** `scripts/smoke_test.py --help`, `scripts/race_test.py --help`, and missing-config exit codes (`2`) verified without mutating any calendar or database.
- **FastAPI OpenAPI routes verified locally:** `['/health', '/api/auth/google/login', '/api/auth/google/callback', '/api/auth/logout', '/api/me', '/api/slots/suggest', '/api/events', '/api/events/{event_id}']`.

### Deployment Readiness Inspection
- **Vercel CLI & Account:** `Vercel CLI 68.5.0` authenticated as `abdus004` (`salah-ent`).
- **Backend Vercel Project (`shared-calendar-backend`):**
  - Exists at `https://shared-calendar-backend-ten.vercel.app` (`Root Directory: .`, `Framework Preset: FastAPI`, `Git Repository: Not connected`).
  - **Stale deployment:** Live `GET /openapi.json` returned only `{"/health": ...}` — still running the `T-004` skeleton, NOT `integration/calendar-full-stack`.
  - **Env vars configured on Vercel Production (`vercel env ls`):** Only `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`. All MongoDB, Google OAuth, Fernet, MCP pepper, calendar ID, allow-list, session, and timing env vars are **missing**.
  - **Added locally in prep:** `backend/vercel.json` setting `functions["app/main.py"].maxDuration = 60` (covers 5s lock wait + 8s Google API request timeouts).
  - **Critical startup guard:** `backend/app/config.py` (`validate_mcp_host_config`) fails startup if `VERCEL_ENV=production` or `APP_ENV=production` and `MCP_ALLOWED_HOSTS` is missing, empty, or contains `*`.
- **Frontend Vercel Project:** No frontend Vercel project exists under `salah-ent`. `frontend/vercel.json` rewrites `/api/(.*)` -> `https://shared-calendar-backend-ten.vercel.app/api/$1`.
- **Live/Test Shell Env Vars:** `MONGODB_TEST_URI`, `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`, `T010_BASE_URL`, `T010_FRONTEND_ORIGIN`, `T010_ALICE_SESSION`, `T010_BOB_SESSION`, `T010_MONGODB_DB`, and `T010_SHARED_CALENDAR_ID` are all unset in the current environment; `backend/.env` does not exist in the integration worktree.

---

## 2. G2 Acceptance Criteria Status (14 Criteria)

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Live Alice and Bob authentication | **BLOCKED** | Only mocked OAuth tests exist (`test_auth_routes.py`, `test_oauth_google.py`); integrated backend is not deployed, frontend Vercel project does not exist, and Google/Mongo production env vars are missing on Vercel. |
| 2 | Live Google Calendar event listing and CRUD | **BLOCKED** | Fake-gateway tests pass (`225 passed`), but live `/openapi.json` on `shared-calendar-backend-ten.vercel.app` lacks `/api/events` and no Alice/Bob sessions or isolated calendar are configured. |
| 3 | Live conflict detection and alternative slots | **BLOCKED** | Covered locally with fake gateway (`test_calendar_workflow.py`, `test_slots.py`), not executed against Google Calendar or deployed API. |
| 4 | All-day event acceptance (`AT-06`) | **BLOCKED** | Covered by unit/fake-gateway tests (`test_conflicts.py`, `test_calendar_workflow.py`), not verified with live Google Calendar UI all-day events. |
| 5 | Live Atlas lock contention | **BLOCKED** | `tests/integration/test_locks_atlas.py` skipped (`MONGODB_TEST_URI` unset). |
| 6 | Expired lease recovery | **BLOCKED** | Covered locally with `mongomock` (`test_locks.py`), skipped on real Atlas (`MONGODB_TEST_URI` unset). |
| 7 | Lock renewal and owner-checked release | **BLOCKED** | Covered locally with mocked delays (`test_events_service.py`, `test_locks.py`), unverified against real Atlas. |
| 8 | Lost-lease write prevention | **BLOCKED** | Covered locally with mocked lease-loss tests (`test_events_service.py`, `test_calendar_workflow.py`), unverified against real Atlas. Note: Google Calendar does not enforce Mongo fencing tokens. |
| 9 | Required 20-round Alice/Bob concurrent booking race test (`AT-07`) | **BLOCKED** | `scripts/race_test.py` help/missing-config exit (`2`) verified, but live execution is blocked without `T010_*` and `MONGODB_TEST_URI`. |
| 10 | Exactly one successful booking and one event per round | **BLOCKED** | Assertions exist in `scripts/race_test.py`, zero live rounds executed. |
| 11 | No leftover locks | **BLOCKED** | Lock cleanup verification exists in `scripts/race_test.py`, zero live rounds executed. |
| 12 | Live deployed MCP authentication | **BLOCKED** | `tests/integration/test_mcp_mount_live.py` skipped (`MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` unset); deployed `shared-calendar-backend-ten.vercel.app` still serves pre-`T-005` format-only skeleton. |
| 13 | OpenAPI snapshot | **NOT RUN** | Verified `app.openapi()` generates 8 paths locally, but contract freeze snapshot cannot be finalized until live G2 acceptance passes. |
| 14 | Independent G2 review evidence | **BLOCKED** | No standalone G2 review artifact exists in `integration/calendar-full-stack`; `docs/TEST_REPORT.md` and `docs/PROJECT_STATUS.md` remain bootstrap-era stale. |

---

## 3. Missing Prerequisites & Required Owner Actions

1. **Disposable Shared Google Calendar + Alice & Bob Test Accounts:** Provision a dedicated disposable test calendar (never personal calendars), verify both Alice and Bob allow-listed Google accounts have `writer`/`owner` access in Google Calendar, and confirm Google Cloud OAuth Consent Screen + Web OAuth Client (`https://<frontend>.vercel.app/api/auth/google/callback` and `http://localhost:5173/api/auth/google/callback`).
2. **Dedicated MongoDB Atlas Test Database (`MONGODB_TEST_URI`):** Provide an isolated Atlas test database/cluster URI (and `MONGODB_DB`) with network access enabled for Vercel and local test execution.
3. **Vercel Projects & Production Env Vars:**
   - Create/link the `frontend` Vercel project (Root Directory `frontend`), note its `https://<frontend>.vercel.app` domain, and ensure `frontend/vercel.json` points to the backend URL.
   - Configure all missing Production env vars on `shared-calendar-backend`: `APP_ENV=production`, `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `ALLOWED_EMAILS`, `SESSION_TTL_HOURS=24`, `SESSION_COOKIE_NAME=__Host-session`, `MCP_ALLOWED_HOSTS=shared-calendar-backend-ten.vercel.app`, `MCP_MAX_REQUEST_BODY_BYTES=1048576`, `WORKDAY_START=09:00`, `WORKDAY_END=18:00`, `SLOT_GRID_MINUTES=30`, `LOCK_LEASE_SECONDS=15`, `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS=8`.
   - Deploy `integration/calendar-full-stack` (backend from `backend/`, frontend from `frontend/`) once authorized.
4. **Live Test Credentials (Local Env Only, Never Committed):**
   - Sign in as Alice and Bob through the deployed frontend to create verified `users` + `sessions` records.
   - Issue a test MCP key via `backend/scripts/issue_mcp_key.py` for `MCP_TEST_BEARER_TOKEN`.
   - Set `MONGODB_TEST_URI`, `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`, and `T010_*` locally to execute `test_locks_atlas.py`, `test_mcp_mount_live.py`, `smoke_test.py`, and `race_test.py`.
