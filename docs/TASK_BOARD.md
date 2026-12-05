# Task Board (`TASK_BOARD.md`)

> Edited by the integration owner (see `C-6`).
> Source: `ENGINEERING_SPEC_V3.md` Section 4 and Section 5.
> Status vocabulary for implemented artifacts follows Section 0 (`PLANNED`, `WRITTEN`, `IMPLEMENTED`, `LOCALLY TESTED`, `INTEGRATION TESTED`, `DEPLOYED`, `VERIFIED LIVE`). Task dispatch states below: `DONE`, `ASSIGNED`, `READY`, `PLANNED`.

## Task Backlog

> Current integration branch `integration/calendar-full-stack` contains T-001 through T-013 implementation history. T-001 through T-013 are implementation-complete; this does not mean G2 live acceptance is complete. T-014 security checks, T-015 live acceptance, T-016 final assessment report, and T-017 recording/submission remain pending. The Active Assignments section below is the original dispatch snapshot.

| ID | Owner | Goal | Needs | Gate | Branch | Status |
| --- | --- | --- | --- | --- | --- | --- |
| T-000 | Owner + Claude chat #1 (bootstrapped by Antigravity #1) | Repo bootstrap and docs skeleton | none | P0 | `main` | `DONE` |
| T-001 | Antigravity #1 | Local FastAPI + `/mcp` with `ping` | T-000 | G1a | `feat/backend-mcp-skeleton` | `DONE` |
| T-002 | Codex #1 | Pure engine: conflicts, slots, locks + unit tests | T-000 | G1 | `feat/engine-core` | `DONE` |
| T-003 | Owner | Cloud setup: Google, calendar, Atlas, Vercel, secrets | T-000 | G1a | N/A (cloud setup) | `DONE` |
| T-004 | Antigravity #1 | Deploy skeleton, run the mount suite on the deployed URL | T-001, T-003 | G1a | `feat/backend-mcp-skeleton` | `DONE` |
| T-005 | Antigravity #1 | `security/` (crypto, MCP keys, deps), `issue_mcp_key.py`, real `/mcp` auth, `whoami` | T-004 | G1 | `feat/backend-auth-mcp` | `DONE` |
| T-006 | Antigravity #1 | OAuth, sessions, `/me`, token refresh, `needs_reauth` (split in two tasks if usage is tight) | T-004 | G1 | `feat/backend-oauth` | `DONE` |
| T-007 | Antigravity #2 | Frontend skeleton: Vite, `vercel.json` rewrite, sign-in, show `/me` | T-004 | G1 | `feat/frontend-skeleton` | `DONE` |
| T-008 | ChatGPT | Independent review of auth, cookies, MCP keys | T-005, T-006 | G1 | N/A (review) | `DONE` |
| T-009 | Antigravity #1 | `events_service`, `calendar_gateway`, routers, lock wiring, all-day, metadata, `/slots/suggest` | G1, T-002 | G2 | `feat/calendar-slots-integration` | `DONE` |
| T-010 | Codex #1 | Integration tests with fake gateway, `smoke_test.py`, `race_test.py` | T-009 | G2 | `feat/engine-integration` | `DONE` |
| T-011 | ChatGPT | Independent review of locking and all-day logic | T-009 | G2 | `feat/t011-locking-all-day-remediation` | `DONE` |
| T-012 | Codex #1 | Calendar UI, modal, conflict banner, polling, reauth | G2 | G3 | `feat/t012-calendar-frontend` | `DONE` |
| T-013 | Codex #2 | MCP tools, instructions, `SKILL.md`, connector docs | G2 | G4 | `feat/mcp-tools-skill` | `DONE` |
| T-014 | Antigravity #3 | Security pass, `check_secrets.sh`, `check_no_chatbot.sh` | G3, G4 | G5 | `feat/security-checks` | `PLANNED` |
| T-015 | Owner | Run AT-01 to AT-13 including voice, record results | T-014 | G5 | N/A (live test) | `PLANNED` |
| T-016 | Claude chat #1 | `README`, `REPORT.md`, `ACCEPTANCE_TESTS.md` | G5 | G6 | `feat/docs-final` | `PLANNED` |
| T-017 | Owner | Dry run, recording, submission | G6 | Submit | N/A (submission) | `PLANNED` |

## Active Assignments

- **Antigravity #1 (`T-001`):** Branch `feat/backend-mcp-skeleton` (created from `main`). Wait for owner authorization before starting implementation. See `ENGINEERING_SPEC_V3.md` Section 12.
- **Codex #1 (`T-002`):** Branch `feat/engine-core` (created from `main`). Can run in parallel with `T-001` on `backend/app/services/{conflicts.py,slots.py,locks.py}` and `backend/tests/unit/**`.
- **Owner (`T-003`):** Cloud setup (Google Cloud, shared calendar, MongoDB Atlas M0, Vercel projects, secrets, `claude.ai` connector check). See `ENGINEERING_SPEC_V3.md` Section 11.
