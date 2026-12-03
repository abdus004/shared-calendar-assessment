# Project Status (`PROJECT_STATUS.md`)

> **Status vocabulary (exact words):** `PLANNED`, `WRITTEN`, `IMPLEMENTED`, `LOCALLY TESTED`, `INTEGRATION TESTED`, `DEPLOYED`, `VERIFIED LIVE`.
> Never claim a level that has not actually been run and verified.

| Area / Requirement | Status | Evidence / Notes |
| --- | --- | --- |
| T-000: Repository bootstrap and docs skeleton | IMPLEMENTED (pending final git push verification) | Local directory tree, docs, `.gitignore`, `AGENTS.md`, and handoff created per `ENGINEERING_SPEC_V3.md` Section 6 & 11. |
| T-001: Local FastAPI + `/mcp` with `ping` | PLANNED | Assigned to Antigravity Account 1 (`feat/backend-mcp-skeleton`). |
| T-002: Pure engine (conflicts, slots, locks + unit tests) | PLANNED | Assigned to Codex Account 1 (`feat/engine-core`). |
| T-003: Cloud setup (Google, calendar, Atlas, Vercel, secrets) | PLANNED | Owner task (runs in parallel after T-000). |
| Backend OAuth, sessions, `/me`, token refresh | WRITTEN | Spec in `docs/ARCHITECTURE.md` and `docs/AGENT_INSTRUCTIONS.md`; no code yet. |
| Backend events CRUD, gateway, lock wiring, `/slots/suggest` | WRITTEN | Spec in `docs/ARCHITECTURE.md` and `docs/AGENT_INSTRUCTIONS.md`; no code yet. |
| MCP server tools (`get_current_time`, `list_events`, `create_event`, `update_event`, `delete_event`, `suggest_slots`, `whoami`) | WRITTEN | Spec in `docs/ARCHITECTURE.md` and `docs/AGENT_INSTRUCTIONS.md`; no code yet. |
| `skill/shared-calendar/SKILL.md` | WRITTEN (placeholder) | Empty placeholder created in T-000; authored in T-013. |
| Frontend React SPA (calendar, modal, conflict banner, polling, reauth; NO chat UI) | WRITTEN | Spec in `docs/ARCHITECTURE.md` and `docs/AGENT_INSTRUCTIONS.md`; no code yet. |
| Security checks (`check_secrets.sh`, `check_no_chatbot.sh`) | PLANNED | Owned by Antigravity #3 (T-014). |
| Acceptance tests (`AT-01` to `AT-13`) | WRITTEN | Checklist in `docs/ACCEPTANCE_TESTS.md`; none executed yet. |
| AI Code Evaluation & Testing Report (`docs/REPORT.md`) | WRITTEN (skeleton) | Skeleton created in T-000; completed in T-016. |
