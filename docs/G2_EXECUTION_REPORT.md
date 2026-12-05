# G2 Execution Report

**Date:** 2026-12-05 (Asia/Kolkata)
**Branch:** `integration/calendar-full-stack`
**Code/test baseline:** `3e3cb74b443a308af633a8ad152bb032e8323db6`
**Verdict:** **INCOMPLETE — local implementation verified; live G2 acceptance blocked.**

This report records checks run during this execution. It does not claim a deployed integration, a live OAuth flow, live Google Calendar mutations, or Atlas verification.

## Verified locally

- Backend: `.venv\Scripts\python.exe -m pytest -q -rs` — **229 passed, 2 skipped**.
- Focused MCP: `.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests/integration/test_mcp_calendar_tools.py` — **4 passed**.
- Frontend: `node_modules\.bin\vitest.cmd run` — **19 passed, 4 files**.
- Frontend typecheck: `npm run typecheck` — passed.
- Frontend production build: `npm run build` — passed, 54 modules.
- Python compilation: `.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- Dependencies: `.venv\Scripts\python.exe -m pip check` — `No broken requirements found`.
- MCP schemas are discovered by `tools/list`; tests invoke all six calendar tools plus `ping` and `whoami` against the existing API and a fake calendar gateway.
- Smoke/race CLI help works. Running without live configuration exits `2` with an explicit unavailable-configuration message before contacting services.

Two pytest tests were skipped: `tests/integration/test_locks_atlas.py` because `MONGODB_TEST_URI` is unset; `tests/integration/test_mcp_mount_live.py` because `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` are unset. The full run emitted two dependency deprecation warnings (FastAPI telemetry and Starlette TestClient/httpx).

## Verified live deployment facts

Read-only Vercel CLI checks confirmed the `shared-calendar-backend` project exists in the accessible `salah-ent` scope, has FastAPI preset, root `.`, and no connected Git repository. The newest listed production deployment is Ready at `https://shared-calendar-backend-ctxd6whdb-salah-ent.vercel.app`, with the project alias `https://shared-calendar-backend-ten.vercel.app`.

Read-only HTTP checks against the alias returned:

- `GET /health`: HTTP 200, `{"status":"ok"}`.
- `GET /openapi.json`: HTTP 200, paths contain only `/health`.

The live application therefore is not the integrated backend build. No authenticated production API, MCP tool, session, or calendar operation was attempted. The newest deployment-specific `/openapi.json` did not expose a `paths` property in the response parsed during this run; the alias result above is the project-level result used for readiness assessment.

Vercel's non-JSON production environment listing showed only the names `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`. Their values were not inspected or recorded. The Vercel project list initially had no Shared Calendar frontend project. As an authorized non-deployment prerequisite, `shared-calendar-frontend` was created and configured with root `frontend`, Vite preset, `npm ci`, `npm run build`, and output `dist`. It has no Git repository, deployment, or production URL yet. No environment variables were added and no deployment was published.

## G2 acceptance evidence

None of the 14 live G2 acceptance criteria is fully verified live (0/14). Local fake-gateway coverage verifies many implementation behaviors, but live Alice/Bob login, Calendar API CRUD, cross-user synchronization, conflict booking, alternative selection, Atlas locking, 20 race rounds, live MCP, audit persistence, and the reviewer demo remain unverified.

| Area | Current result | Evidence / blocker |
| --- | --- | --- |
| Local app, auth, MCP tools, frontend | VERIFIED LOCALLY | Backend and frontend checks above; mocked providers only. |
| Production backend health | VERIFIED LIVE | Alias `/health` returns HTTP 200. |
| Production API/OpenAPI | BLOCKED | Live OpenAPI lists only `/health`; integrated routes are not deployed. |
| Atlas | BLOCKED | No `MONGODB_TEST_URI`; no Atlas test connection attempted. |
| Google OAuth / Google Calendar | BLOCKED | No local OAuth credentials or shared calendar ID; no Google API call attempted. |
| Alice/Bob sessions and MCP keys | BLOCKED | Dedicated user sessions and test MCP key are unavailable. |
| Frontend deployment | BLOCKED | Project created/configured, but no Git connection or deployment/domain is available. |
| Claude connector invocation | BLOCKED | No live integrated MCP URL or dedicated bearer credential. |
| Smoke and race tests | BLOCKED | Scripts exit `2` listing missing test target, sessions, database and target-confirmation flag. |

No personal calendar events were read or modified. No Atlas or Google Calendar calls were made.

## Configuration required

Production backend variables from `backend/.env.example` that must be reviewed and entered in Vercel's secure environment-variable UI are:

`APP_ENV`, `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `CALENDAR_TZ`, `ALLOWED_EMAILS`, `SESSION_TTL_HOURS`, `SESSION_COOKIE_NAME`, `MCP_ALLOWED_HOSTS`, `MCP_MAX_REQUEST_BODY_BYTES`, `WORKDAY_START`, `WORKDAY_END`, `SLOT_GRID_MINUTES`, `LOCK_LEASE_SECONDS`, and `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS`.

Only `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ` currently appear in the Vercel Production variable-name listing; do not assume their values are correct. `MCP_ALLOWED_HOSTS` must be the exact backend hostname. Do not send secret values through chat or Git.

Local live testing additionally requires a disposable Atlas test database and `MONGODB_TEST_URI`; dedicated `T010_BASE_URL`, `T010_FRONTEND_ORIGIN`, `T010_ALICE_SESSION`, `T010_BOB_SESSION`, `T010_MONGODB_DB`, `T010_SHARED_CALENDAR_ID`; and `MCP_TEST_BASE_URL` plus a locally issued `MCP_TEST_BEARER_TOKEN`. These names were unset in the current process. There is no local backend or frontend `.env` in this integration worktree.

## Required owner actions

1. Provision a dedicated disposable shared Google Calendar and dedicated Alice/Bob assessment accounts; verify both users' sharing roles. Do not use personal calendars for smoke/race mutations.
2. Provide a separate Atlas test database/user and configure the required Vercel Atlas network access. Keep the URI in secure local/cloud configuration.
3. Connect the prepared frontend project to the repository/branch only with a deployment plan that will not publish unexpectedly; after deployment is separately authorized, record its final domain and register its exact OAuth origin/callback in Google Cloud.
4. Review and securely configure all missing backend production variables; verify existing configured values in the Vercel UI without replacing them blindly.
5. After configuration is reviewed, authorize the exact backend and frontend production deployment actions. No deployment has been made under this work.
6. Sign in as both test users, issue a dedicated test MCP key, configure the Claude custom connector, and then run Atlas, live MCP, smoke, race, and acceptance workflows against only the disposable resources.

## Revalidation addendum (2026-12-05)

Revalidation was performed on `integration/calendar-full-stack` at
`400f4f006d35c1f1c0e07c1067e6dea69ec1dd5b`. No application files, `.env` files, or cloud settings
were changed.

- **Backend full suite (normal execution environment):**
  `.\.venv\Scripts\python.exe -m pytest -q -rs` from `backend/` — **229 passed, 2 skipped** in
  18.23s, exit 0. The skipped Atlas and live MCP modules report missing `MONGODB_TEST_URI` and
  missing `MCP_TEST_BASE_URL`/`MCP_TEST_BEARER_TOKEN`, respectively. Two dependency deprecation
  warnings were emitted.
- **Sandbox diagnosis:** the same backend command in the restricted Windows sandbox produced no
  output and was interrupted. A focused verbose run with `faulthandler_timeout=5` showed the test
  had not entered application coroutine code: Python 3.12 was blocked in
  `socket._fallback_socketpair` while constructing the asyncio loop's self-pipe. The supported
  Windows selector policy hit the same restricted loopback `accept` operation there. Running the
  complete suite in the authorized normal execution environment succeeded; no test or security
  assertion was changed.
- **Focused engine tests in the sandbox:** `test_conflicts.py` — 16 passed; `test_slots.py` — 9
  passed; `test_locks.py` — 5 passed. `test_events_service.py` was blocked before its first test
  coroutine by the same asyncio socket-pair restriction; it was included in the successful full
  normal-environment run.
- **Python checks:** `python -m compileall -q app tests` — exit 0;
  `python -m pip check` — `No broken requirements found`.
- **Frontend:** serial `vitest run` — 19 passed across 4 files; `npm run typecheck` — exit 0;
  `npm run build` — exit 0 (54 modules). One run concurrent with build/typecheck failed the
  1-second empty-state assertion; the isolated test and subsequent serial suite passed. The
  specific cause of that transient timeout was not established.
- **Diff hygiene:** `git diff --check` passed before this report update. Current changes are
  documentation-only; rerun it before committing.
- **Live resources:** the primary worktree contains an existing ignored `backend/.env`. Only
  variable-name presence was checked; values were not printed, copied, or modified. The integration
  checkout has no `.env`. `MONGODB_TEST_URI`, `T010_*` sessions/target variables, and live MCP test
  credentials are unavailable. Therefore no Atlas test, live MCP test, smoke test, race test,
  Google API mutation, or Alice/Bob live acceptance step was run. The application `.env` is not a
  substitute for dedicated test-only targets or sessions.
- **Deployment:** Vercel still exposes only health on the backend alias and the frontend project
  still has no deployed URL. No production environment values or deployments were changed.

Added `docs/FINAL_RUN_AND_RECORD_GUIDE.md` with safe local and live-test commands and expanded the
demo script with timed prompts and recording/cleanup rules. These are instructions, not live
acceptance evidence. G2 remains **INCOMPLETE / NOT READY**, with **0/14** criteria verified
end-to-end live.

## Next safe commands

After the required local/test resources are provisioned, set values locally through a secure shell or local ignored `.env` (never in chat), then run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs tests/integration/test_locks_atlas.py
.\.venv\Scripts\python.exe -m pytest -q -rs tests/integration/test_mcp_mount_live.py
.\.venv\Scripts\python.exe ..\scripts\smoke_test.py --confirm-live-test-target
.\.venv\Scripts\python.exe ..\scripts\race_test.py --confirm-live-test-target
```

Only run the last two commands after independently confirming the configured URL, calendar, users, and database are dedicated test resources. Review deployment changes and obtain the required explicit production authorization before publishing.

## Production OAuth and deployment update — 2026-12-05

The integration backend is now deployed to the existing production alias `https://shared-calendar-backend-ten.vercel.app`; frontend `https://shared-calendar-frontend-lovat.vercel.app` returns HTTP 200. OpenAPI exposes the integrated auth/event/slot routes. The production OAuth redirect and Google Cloud allowlist use the frontend callback. Browser login returned authenticated profile/calendar JSON with `owner` access; that identity is not confirmed as the dedicated Alice test user. No event mutation was performed. Unauthenticated MCP remains correctly rejected (401), but authenticated tool discovery/calls are unverified. The older readiness findings above predate this deployment and are superseded only for these verified route/config items; G2 remains blocked pending Alice/Bob identity mapping, disposable test calendar, Atlas test DB, valid MCP key, live CRUD/conflict/race evidence, and Claude connector verification. See `FINAL_COMPLETION_REPORT.md`.
