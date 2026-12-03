# Shared Calendar + Conflict Detection + Claude MCP

Take-home assessment repository for a multi-user shared Google Calendar system with cross-user conflict detection, alternative slot suggestion, a custom React frontend on Vercel, and a remote Streamable HTTP MCP server (`FastMCP`) + `SKILL.md` for Claude (`claude.ai`).

> **Current Status:** `T-000` (Repository Bootstrap). Application code is **not yet implemented** (`WRITTEN` specification only). See [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) and [`docs/TASK_BOARD.md`](docs/TASK_BOARD.md).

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

## Known Limits (Per Specification)

- Edits made directly in Google Calendar's UI bypass the application lock and display `updated_by: unknown`.
- Free/Busy transparency is ignored in v1; the app creates timed events only (PATCH on all-day events returns `422`, DELETE is allowed).
- Google OAuth in Testing mode limits sign-in to allow-listed test users, and refresh tokens expire after ~7 days.

## Setup

Environment variable templates will be populated in `backend/.env.example` and `frontend/.env.example` during `T-001` and `T-007`. Never commit `.env` files or secrets.
