# Test Report (`TEST_REPORT.md`)

> Record every test run and acceptance check (`AT-01` to `AT-13`) with date, commit hash, environment URL/target, exact command, and exact status word (`PLANNED`, `WRITTEN`, `IMPLEMENTED`, `LOCALLY TESTED`, `INTEGRATION TESTED`, `DEPLOYED`, `VERIFIED LIVE`).

## Summary

- Integrated backend baseline: **229 passed, 2 skipped** (dedicated Atlas and live MCP configuration absent); earlier frontend baseline: **19 passed**, with typecheck and production build successful. These are prior local runs, not rerun after the current documentation update.
- The focused callback regression attempt on 2026-12-05 stalled without output and was interrupted (exit 1); it is not counted as a pass. Current live endpoint evidence and limitations are listed below.

## Test Execution Log

| Date | Commit | Environment | Scope / AT ID | Command | Result | Status |
| --- | --- | --- | --- | --- | --- | --- |
| See the integrated verification update below | | | | | | |

## Integrated verification update — 2026-12-05

| Date | Commit/source | Environment | Scope | Command | Result | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-05 | integration source corresponding to `f27a4ec2a34cb491649e4321e63fe146ee88616d` | local Windows venv | Backend full suite | `python -m pytest -q -rs` | 229 passed, 2 skipped (Atlas and deployed MCP configuration absent) | LOCALLY TESTED |
| 2026-12-05 | integrated frontend baseline | local | Frontend unit tests | `npm test -- --reporter=dot` | 19 passed | LOCALLY TESTED |
| 2026-12-05 | integrated frontend baseline | local | Typecheck/build | `npm run typecheck`; `npm run build` | both passed | LOCALLY TESTED |
| 2026-12-05 | `f27a4ec2a34cb491649e4321e63fe146ee88616d` | production | OAuth/route smoke | health, OpenAPI, login redirect, proxy callback, anonymous `/api/me`, unauthenticated MCP | health/OpenAPI/frontend 200; login 302 with exact callback, state and S256; callback without state 400; anonymous `/api/me` 401; MCP initialize 401 | INTEGRATION TESTED |
| 2026-12-05 | `f27a4ec2a34cb491649e4321e63fe146ee88616d` | local Windows venv | Focused callback regression | `python -m pytest tests/integration/test_auth_routes.py::test_callback_persists_only_verified_google_subject_and_sets_secure_cookie -q` | stalled without output and interrupted, exit 1; not counted as passed | BLOCKED |

The authenticated browser profile returned user/calendar JSON, but its role was `owner`; it was not identified as dedicated Alice. The browser session cookie was accepted by the frontend-origin API, but its production Set-Cookie attributes were not directly captured. The frontend auto-loaded its calendar view; no event was changed. Bob, logout, live event CRUD/conflicts/race, dedicated Atlas, authenticated MCP tools, and Claude remain unverified. This addendum supersedes earlier deployment status in this guide.
