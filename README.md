# Shared Calendar + Conflict Detection + Claude MCP

Take-home assessment repository for a multi-user shared Google Calendar system with cross-user conflict detection, alternative slot suggestion, a custom React frontend on Vercel, and a remote Streamable HTTP MCP server (`FastMCP`) + `SKILL.md` for Claude (`claude.ai`).

> **Current verified status (2026-12-05):** The integrated application is deployed at [the frontend](https://shared-calendar-frontend-lovat.vercel.app) and [the backend](https://shared-calendar-backend-ten.vercel.app). Live health/OpenAPI, frontend proxy routing, Google authorization redirect parameters, the Google Cloud callback allowlist, and an authenticated browser profile response were verified. The authenticated profile reports calendar role `owner`; it has not been confirmed as the dedicated Alice test identity. No live event CRUD, Bob session, authenticated MCP tool call, Atlas test-database run, or Claude connector call has been verified. G2 and final submission readiness remain **BLOCKED**. See [`docs/FINAL_COMPLETION_REPORT.md`](docs/FINAL_COMPLETION_REPORT.md) for evidence and the remaining owner actions.

## Authority & Specification

1. Assessment PDF (highest authority)
2. Owner's continuation brief
3. [`ENGINEERING_SPEC_V3.md`](ENGINEERING_SPEC_V3.md)
4. Earlier planning notes

All AI agents and contributors must read [`AGENTS.md`](AGENTS.md) and [`docs/AGENT_INSTRUCTIONS.md`](docs/AGENT_INSTRUCTIONS.md) before making changes.

## Frozen Technology Stack

- **Backend & MCP:** Python 3.12, FastAPI, Pydantic v2 + `pydantic-settings`, `pymongo` (sync), `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `cryptography` (Fernet), `httpx`, `tzdata`, official Python `mcp` SDK (`FastMCP` with `stateless_http=True`, `json_response=True`, `streamable_http_path="/"` mounted at `/mcp`). No PyJWT.
- **Database:** MongoDB Atlas M0
- **Calendar:** Google Calendar API v3 (`calendar.events`, `calendar.readonly`, `openid`, `email`, `profile`)
- **Frontend:** Vite + React 18 + TypeScript, Tailwind CSS, FullCalendar (`@fullcalendar/react`, `timegrid`, `interaction`), SWR, Luxon, Vitest. **No AI chat UI in the frontend.**
- **Hosting:** Two Vercel projects from this monorepo (`frontend/` and `backend/`).
- **Testing:** `pytest`, `pytest-cov`, `mongomock`, Atlas integration tests for locks, `vitest`.

## Repository Structure

```text
shared-calendar-assessment/
  README.md
  AGENTS.md
  .gitignore
  ENGINEERING_SPEC_V3.md
  docs/
    AGENT_INSTRUCTIONS.md
    PROJECT_MASTER_PLAN.md
    PROJECT_STATUS.md
    ARCHITECTURE.md
    TASK_BOARD.md
    DECISIONS.md
    ERROR_LOG.md
    HANDOFF.md
    TEST_REPORT.md
    TEMPLATES.md
    ACCEPTANCE_TESTS.md
    REPORT.md
    handoffs/
  backend/
    requirements.txt
    .env.example
    app/
      security/
      routers/
      services/
      mcp_server/
    scripts/
    tests/
      unit/
      integration/
  frontend/
    .env.example
    src/
      components/
      hooks/
      lib/
  skill/
    shared-calendar/
      SKILL.md
  scripts/
```

## Documentation Index

- [`docs/AGENT_INSTRUCTIONS.md`](docs/AGENT_INSTRUCTIONS.md) — Master instructions for all AI sessions
- [`docs/PROJECT_MASTER_PLAN.md`](docs/PROJECT_MASTER_PLAN.md) — Requirements, roadmap, gates, deliverables
- [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) — Current implementation and verification status
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Architecture, data flows, API contract, file ownership
- [`docs/TASK_BOARD.md`](docs/TASK_BOARD.md) — Task backlog, owners, dependencies, branches
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — Frozen decisions (`D-01`–`D-11`) and v3 consolidation items (`C-1`–`C-8`)
- [`docs/ACCEPTANCE_TESTS.md`](docs/ACCEPTANCE_TESTS.md) — Acceptance tests (`AT-01`–`AT-13`) and gate checklists
- [`docs/TEMPLATES.md`](docs/TEMPLATES.md) — Standard templates (`T1`–`T6`)
- [`docs/HANDOFF.md`](docs/HANDOFF.md) — Handoff index (`docs/handoffs/` holds per-agent files)
- [`docs/ERROR_LOG.md`](docs/ERROR_LOG.md) — Append-only error and root-cause log
- [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) — Test execution log
- [`docs/REPORT.md`](docs/REPORT.md) — AI Code Evaluation & Testing Report (draft skeleton)
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Safe two-project Vercel deployment preparation
- [`docs/G2_EXECUTION_REPORT.md`](docs/G2_EXECUTION_REPORT.md) — Current local/live G2 evidence and blockers
- [`docs/FINAL_RUN_AND_RECORD_GUIDE.md`](docs/FINAL_RUN_AND_RECORD_GUIDE.md) — Local commands, safe live-test gates, and recording checklist

## Known Limits (Per Specification)

- Edits made directly in Google Calendar's UI bypass the application lock and display `updated_by: unknown`.
- Free/Busy transparency is ignored in v1; the app creates timed events only (PATCH on all-day events returns `422`, DELETE is allowed).
- Google OAuth in Testing mode limits sign-in to allow-listed test users, and refresh tokens expire after ~7 days.

## Setup

Use the names and safe local defaults in [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example). Create local `.env` files from those templates and populate credentials only in your local environment or the appropriate secure cloud dashboard. Never commit `.env` files or print their values.

### Local checks

From `backend/`, install [`requirements.txt`](backend/requirements.txt) in a Python 3.12 virtual environment, then run:

```powershell
python -m pytest -q -rs
python -m compileall -q app tests
python -m pip check
```

From `frontend/`, run `npm ci`, `npm test`, `npm run typecheck`, and `npm run build`.

Live Atlas tests require a dedicated test database configured through `MONGODB_TEST_URI`. Live MCP, smoke, and race checks require their documented dedicated deployment/test-account variables. Do not run mutating scripts against personal calendars. The current G2 status and exact blockers are recorded in [`docs/G2_EXECUTION_REPORT.md`](docs/G2_EXECUTION_REPORT.md).
