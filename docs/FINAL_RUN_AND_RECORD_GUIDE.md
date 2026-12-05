# Final Run and Recording Guide

**Status on 2026-12-05: local implementation is available; live G2 execution is blocked.**
The integrated branch is `integration/calendar-full-stack` at `400f4f006d35c1f1c0e07c1067e6dea69ec1dd5b`.
The backend project alias responds to `/health`, but its deployed OpenAPI currently exposes only
`/health`. The frontend Vercel project has no deployment or production URL. Do not record the
current deployment as the completed application.

## Safety gate

Before any live test that creates or deletes events, verify that the configured backend, Google
Calendar, Alice/Bob accounts, and Atlas database are dedicated assessment test resources. The
smoke and race scripts require an explicit `--confirm-live-test-target` flag and delete only
uniquely marked events created by their own run. Do not point them at personal calendars or a
production database. The race script requires `MONGODB_TEST_URI`; it will not fall back to
`MONGODB_URI` for lock verification.

Current missing test-only configuration: `MONGODB_TEST_URI`, `T010_BASE_URL`,
`T010_FRONTEND_ORIGIN`, `T010_ALICE_SESSION`, `T010_BOB_SESSION`, and `T010_MONGODB_DB` or
`MONGODB_DB`, plus `T010_SHARED_CALENDAR_ID` or `SHARED_CALENDAR_ID`. Live MCP verification also
requires `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN`. The existing primary-worktree backend
`.env` was not changed; its values are not reproduced here. It is not present in this integration
checkout. Test sessions and test-only variables were unavailable in the current execution.

## Local application

Use Python 3.12 and Node.js/npm. From the repository root in PowerShell:

```powershell
Set-Location .\backend
if (-not (Test-Path .\.venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
if (-not (Test-Path .\.env)) { Copy-Item .\.env.example .\.env }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Edit only the local ignored `backend/.env` with values from the appropriate secure source. Never
copy it into Git, paste values into chat, or overwrite an existing `.env`. At minimum, local app
configuration needs the MongoDB URI/database, Google OAuth client and callback settings, frontend
origin, Fernet key, MCP pepper, shared calendar ID, calendar timezone, email allow-list, and explicit
local MCP allowed hosts. See `backend/.env.example` for the complete variable-name list.

In one PowerShell window, start the backend:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second window, start the frontend:

```powershell
Set-Location .\frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. The Vite development proxy forwards `/api` to
`http://localhost:8000`. Use the Google sign-in button and confirm the configured OAuth callback
matches the local setup before attempting sign-in. Health is `http://127.0.0.1:8000/health`;
OpenAPI is `http://127.0.0.1:8000/openapi.json`.

## Local automated checks

Run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pip check
```

Run from `frontend/`:

```powershell
npm test
npm run typecheck
npm run build
```

On the current Windows sandbox, backend pytest can block before a test coroutine starts while
Python 3.12 constructs its asyncio loopback socket pair. The verified complete backend result was
obtained in the authorized normal execution environment: **229 passed, 2 skipped**. The skips are
the opt-in Atlas and live MCP modules because their test-only configuration is absent. Current
frontend verification: **19 passed**; typecheck and production build passed.

## Live checks after test resources are configured

Set the following names only in a private process environment or local secret manager; do not put
session values in command history or logs:

- Atlas lock check: `MONGODB_TEST_URI`.
- Alice/Bob live flow: `T010_BASE_URL`, `T010_FRONTEND_ORIGIN`, `T010_ALICE_SESSION`,
  `T010_BOB_SESSION`, `T010_MONGODB_DB` (or `MONGODB_DB`), and `T010_SHARED_CALENDAR_ID` (or
  `SHARED_CALENDAR_ID`). `T010_SESSION_COOKIE_NAME`, `T010_CALENDAR_TZ`, and
  `T010_TIMEOUT_SECONDS` are optional overrides.
- Live MCP: `MCP_TEST_BASE_URL`, `MCP_TEST_BEARER_TOKEN`.

Only after confirming an isolated test database and disposable test calendar, run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs tests\integration\test_locks_atlas.py
.\.venv\Scripts\python.exe -m pytest -q -rs tests\integration\test_mcp_mount_live.py
.\.venv\Scripts\python.exe ..\scripts\smoke_test.py --help
.\.venv\Scripts\python.exe ..\scripts\race_test.py --help
.\.venv\Scripts\python.exe ..\scripts\smoke_test.py --confirm-live-test-target
.\.venv\Scripts\python.exe ..\scripts\race_test.py --confirm-live-test-target
```

The smoke script exercises health, both user sessions, shared event visibility, a uniquely marked
create/read/delete cycle, and cleanup verification. The race script runs 20 simultaneous Alice/Bob
booking rounds, checks the conflict response and event count, and verifies the Mongo lock row is
gone after each round. Do not run either mutating command until the test-target identity has been
confirmed independently.

## Claude and production status

The current backend Vercel alias is `https://shared-calendar-backend-ten.vercel.app`. Its health
endpoint returned HTTP 200 during the recorded read-only check; its OpenAPI exposed only `/health`,
so it is not the integrated deployment. Do not use it for MCP acceptance. The frontend project
`shared-calendar-frontend` is configured for root `frontend`, but is not Git-connected or deployed
and has no production URL. Current Vercel production variable-name inspection showed only
`MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`; values were not inspected. Do not deploy until all required
variables are reviewed and configured in Vercel's secure settings and the exact deployment plan is
approved.

For the eventual live demo, use the Claude connector configured for the integrated `/mcp` endpoint,
with separate user credentials for Alice and Bob. Never show bearer keys, cookies, OAuth values,
or environment panels in the recording. The exact connector URL and frontend production URL remain
unavailable until the integrated services are safely deployed and verified.

## Recording checklist

Use two browser windows (frontend and Google Calendar) plus Claude. Arrange them so identity,
event title/time, conflict result, selected alternative, and synchronized event are visible without
showing secrets. Use a screen recorder already approved for the machine (Windows Game Bar is an
option if enabled). Narrate that the calendar timezone is Asia/Kolkata. Use a unique demo prefix and
record only IDs created during that run. After each create, verify the same event in the backend,
Google Calendar, and frontend. Demonstrate a rejected overlap and book only an alternative returned
by the backend. Delete only the events created by the demo and verify cleanup. If any live
precondition fails, stop before mutating the calendar and record the blocker instead of simulating
success.

## Evidence log template

For each live run, record date/time and timezone, branch/commit deployed, backend/frontend URLs,
non-secret Alice/Bob labels, test database/calendar labels, exact commands and exit codes, MCP tool
names, event IDs created by the run, conflict/alternative outcome, synchronization observations,
audit-record verification, cleanup result, and screenshots/log paths after checking for secrets.
Mark each acceptance criterion `PASS`, `FAIL`, `SKIPPED`, or `NOT RUN` with a direct evidence link.
