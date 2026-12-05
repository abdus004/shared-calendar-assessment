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

## Current integrated status — 2026-12-05

The implementation through T-013 is present on `integration/calendar-full-stack` at `f27a4ec2a34cb491649e4321e63fe146ee88616d`. Backend baseline: 229 passed, 2 skipped; frontend: 19 passed; typecheck/build, compileall, and pip check were previously successful. Integrated production deployments now exist at `https://shared-calendar-backend-ten.vercel.app` and `https://shared-calendar-frontend-lovat.vercel.app`. OAuth callback routing and an authenticated browser profile were verified, but the profile's owner role is not mapped to Alice. Live G2 acceptance remains incomplete: Bob identity, disposable calendar confirmation, safe CRUD/conflict/race, isolated Atlas, authenticated MCP tool calls, and Claude connector are not verified. T-014 security checks and full final submission are not complete. See `FINAL_COMPLETION_REPORT.md` for current evidence. The implementation table above is the original bootstrap snapshot; this current status supersedes its PLANNED/WRITTEN entries.
