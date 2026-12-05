# Antigravity 2 Handoff — Shared Calendar Assessment
Audit date: 2026-12-05 (Asia/Calcutta)

## Read before coding

Read this handoff, the official assessment specification, task board and relevant existing handoffs before changing any code. Verify the repository state yourself. Do not assume this report replaces direct inspection.

This is a repository audit, not a live-service audit. No code, secrets, calendar data, deployment settings, remote refs, or main history were changed or inspected.

## Objective and authorities

Build a shared Alice/Bob Google Calendar app with cross-user conflict detection and alternatives, React web UI, and Claude MCP voice/text event actions. Google Calendar is source of truth. Backend owns identity, validation, Google/Mongo operations, conflicts, slots and locks. Frontend has no chatbot or assistant UI.

ENGINEERING_SPEC_V3.md Section 0 says precedence is original assessment PDF, owner continuation brief, this spec, earlier chat. No PDF was found in repository recursive file search. The owner should locate/compare the PDF before claiming all assessment requirements met.

Read: ENGINEERING_SPEC_V3.md; docs/ACCEPTANCE_TESTS.md; docs/ARCHITECTURE.md; docs/DECISIONS.md; docs/TASK_BOARD.md; docs/handoffs/HANDOFF-codex-1.md; docs/handoffs/HANDOFF-codex-frontend.md. docs/PROJECT_STATUS.md and docs/TEST_REPORT.md remain bootstrap-era stale; docs/REPORT.md remains a T-016 skeleton. T-009–T-012 task-board rows are updated in integration branch, but earlier rows remain stale. docs/reviews/T-008-remediation.md is tracked. docs/reviews/T-008-authentication-security-review.md is protected, untracked in the primary worktree, and absent from the integration branch tree.

## Verified Git state

Three local worktrees were present:

- Primary: C:/Users/Dell/Documents/shared-calendar-assessment, branch feat/t011-locking-all-day-remediation, HEAD 5b6a342411afc66b9a1379b41f4e0a3cb77ac8f7. Existing state: modified docs/handoffs/HANDOFF-codex-1.md; untracked backend/.gitignore, diagnose_loopback.py, docs/reviews/T-008-authentication-security-review.md. Preserve these exactly.
- Integration: C:/Users/Dell/AppData/Local/Temp/shared-calendar-integration, branch integration/calendar-full-stack, HEAD f444faf22da42b0f03beacad6ceabe5d1c6bc932; clean after the integration commit.
- T-012: C:/Users/Dell/AppData/Local/Temp/shared-calendar-t012, branch feat/t012-calendar-frontend, HEAD 9105deed75fec71825aa5a8ae99a5bde390644bc; clean.
- Local main: 703be7a43c43bea27998f198cdd43a07f071857b. origin/main local tracking ref: 298148144c2fd01a12efa4117a85c22c43094ffc. main is 0 ahead and 16 behind integration; main is its ancestor.
- Integration merge parents: T-011 5b6a342411afc66b9a1379b41f4e0a3cb77ac8f7 and T-012 9105deed75fec71825aa5a8ae99a5bde390644bc.
- Integration is local-only; no remote integration ref was listed. No fetch was done, so origin refs are local tracking snapshots. No merge/push/deploy occurred.

Verified ancestor commits: T-009A b990fb584c45d2a626fa9fd3cc731d6f0e564b82; T-009B a5535f95bc66c4d0a4f6ca24cd78f8ede4ed03f8; T-009C 2d908ae96116edfea4a5a5f2858e4b83dcd4101f; T-009D f12f876b76561d8837527a87ac3fcb44b3ecc109; T-009E 23b649a391aa48ddf0bf86c819a1724e80eafe14; T-010 18eb24ff9ef6613813e5cf9bc8001603bc641ebf; T-011 0632c4244f82d3cd339861f3a3415bfcdc99d95f; T-012 3572c84ddd22cf32d611cffeaa8415a42587a28a and 9105deed75fec71825aa5a8ae99a5bde390644bc. Full integration merge commit is f444faf22da42b0f03beacad6ceabe5d1c6bc932.

## Completed tasks and evidence

These are implementation/local-test reports, not live acceptance.

- T-000 bootstrap: commit 298148144c2fd01a12efa4117a85c22c43094ffc. Repo/docs skeleton; no tests.
- T-001 backend/MCP skeleton: implementation 1eef2b630f3709db41f22903bb025f0d2b69930f; dependency follow-up 4813e29bd764ed2b717cc170d5f21bcb92113251. FastAPI, /health, mounted stateless MCP. Actual tools still only ping and whoami.
- T-002 pure interval, slot and lock engine: f61042ba0cedf87cec703eef13c9cb87aa1bcead; handoff follow-ups c1a0624a9b5b99a7a538c1d428d99d3f20b88400 and 3b4522a80e3f39bab336aa5797840c8e7cb60588. 27 passed, 1 Atlas skip; coverage: conflicts 91%, slots 88%, locks 85%, combined 89%.
- T-003 owner setup: no code commit. Task board still READY. Owner previously stated Google Cloud OAuth/Atlas configured; current account config was not inspected. Do not infer configuration from .env.example.
- T-004 backend deploy: commits 62984ef5ee15d6fa1f148403d243d43788fe4224, 6dfd114db0b80e35c00ed6a24d6b23c86c027799, 935e4a1985028b4a7a58b5a0b57777a28e782d66. Historical URL https://shared-calendar-backend-ten.vercel.app. Historical live test: 1 passed for health and MCP initialize/tools/list/ping plus missing/invalid bearer behavior. That deployed code had format-only bearer validation. It is not evidence for current T-005 auth or integrated T-009 backend. Vercel settings/current deployed SHA not inspected.
- T-005 DB MCP auth: 218fdc1df076292813cf841061709f7350cc429f. HMAC-SHA256 per-user keys, pepper, expiry/revocation/user binding, strict parsing/body limits, issuance/revocation scripts, fail-closed index and DB behavior. One historical remediation suite: 93 passed, 2 skipped. No live valid key or Atlas test.
- T-006 OAuth/sessions: 8e90e54d5d71970486dea024e2a372a25c603e01. PKCE/state, Google ID-token verification, allow-list, verified subject persistence, encrypted refresh token, hashed 24h sessions, secure cookie, Origin validation, /me/logout, refresh/invalid_grant. Negative mocked identity tests. Final focused auth tests 28 passed; full backend 125 passed, 2 skipped; compileall and pip check passed. No live Google/Atlas/prod test.
- T-007 frontend skeleton: c33820d3a6c480f0e8ae5be24fcc3f6aa10c5fd8; handoff follow-up ea64362c8c367962e544b5e6a66f77526e2f8fb0. 7 frontend tests; typecheck/build passed. No live deployment.
- T-008 auth review/remediation: ad47d2dda021dc5048bdfdcaf521c9c42c7c8dba and 1f994410cfc6aefb80ec49e0dc93233f88630847. Fixed normalized-email uniqueness/first-login race and strict explicit-null revoked_at handling. Historical consolidated baseline reported 137 passed, 2 skipped. Protected independent review report is untracked in primary worktree; do not stage/delete/modify.
- T-009A: b990fb584c45d2a626fa9fd3cc731d6f0e564b82 read-only paginated Google Calendar gateway; 18 mocked tests.
- T-009B: a5535f95bc66c4d0a4f6ca24cd78f8ede4ed03f8 session-protected event CRUD; focused 36 passed, auth regression 7.
- T-009C: 2d908ae96116edfea4a5a5f2858e4b83dcd4101f conflict/lock wiring; conflict/lock group 44 passed, gateway/auth/slot group 37.
- T-009D: f12f876b76561d8837527a87ac3fcb44b3ecc109 slot route/alternatives; focused 40 passed.
- T-009E: 23b649a391aa48ddf0bf86c819a1724e80eafe14 fake-provider workflow integration; 13 passed. T-009 full backend checkpoint: 203 passed, 2 skipped.
- T-010: 18eb24ff9ef6613813e5cf9bc8001603bc641ebf. Expanded AT-02..07b fake-gateway assertions; created scripts/smoke_test.py, race_test.py, _t010_support.py. Focused 35 passed/1 skipped; relevant group 104 passed/1 skipped; full backend 214 passed/2 skipped; script help/config validation passed. Live smoke and 20-round race NOT RUN.
- T-011: implementation 0632c4244f82d3cd339861f3a3415bfcdc99d95f; follow-ups ebac644e61578bcce618e4f083ef80bd3d0e83a2 and 5b6a342411afc66b9a1379b41f4e0a3cb77ac8f7. Configured lease/Google timeout, heartbeat, ownership checks and release failure handling; DST 23/25h tests. Focused 93 passed; full backend 225 passed/2 skipped; compileall/pip check passed. Critical residual: Google Calendar does not honor Mongo fencing. A timed-out/paused client can yield an uncertain remote mutation; post-write checks prevent false success but cannot roll back or prove provider outcome. Formal standalone T-011 report was not found in integration tree.
- T-012: implementation 3572c84ddd22cf32d611cffeaa8415a42587a28a; handoff/head 9105deed75fec71825aa5a8ae99a5bde390644bc. Calendar UI, event dialog, timezone, owner distinction, backend conflict alternatives, polling/refresh, 401 reauth, all-day read-only. 19 tests passed; typecheck/build passed.
- Full-stack merge: f444faf22da42b0f03beacad6ceabe5d1c6bc932. Normal no-ff merge, preserves backend and frontend histories. T-009–T-012 rows updated to DONE in task board; G2 remains unchecked.

## Actual architecture and interfaces

Frontend is Vite/React 18/TypeScript/Tailwind/Vitest with FullCalendar, Luxon, month/week/day views. CalendarWorkspace, EventDialog, useCalendarEvents, useSession, typed api.ts/types.ts. Same-origin requests with credentials. frontend/vercel.json rewrites /api/* to historical backend host; vite.config proxies to localhost:8000. Polling env name VITE_CALENDAR_POLL_INTERVAL_MS (documented 3–60s, default 5s). No production frontend was verified.

FastAPI lives in backend/app. Main/lifespan: app/main.py. Config/db: config.py/db.py. Routers: routers/auth.py, events.py, health.py. Services: services/calendar_gateway.py, events.py, conflicts.py, slots.py, locks.py. Routes:
- GET /health
- GET /api/auth/google/login, GET /api/auth/google/callback
- POST /api/auth/logout (204), GET /api/me
- GET /api/events?start=<aware ISO>&end=<aware ISO>
- GET /api/events/{event_id}
- POST /api/events (201); PATCH and DELETE /api/events/{event_id} (DELETE 204)
- GET /api/slots/suggest?date=YYYY-MM-DD&duration_minutes=N[&around=HH:MM]
- /mcp (Streamable HTTP).
Event projection: id,title,description,start,end,time_zone,all_day,status,created_by,updated_by,is_mine. Create/update request models live in services/events.py; inspect exact constraints directly. Conflict 409 includes conflict owner/range, alternatives, insufficient_slots, optional next-day alternatives, working hours. Alternatives must remain backend-generated.

Mongo collections include users, sessions, oauth_states, mcp_credentials, mcp_audit, event_meta, conflict_logs and locks. MCP keys use unique non-partial key_id; canonicalized user email uniqueness is checked at startup. Session IDs are opaque and Mongo stores SHA-256 hashes. OAuth state is one-use. Calendar events are not copied into Mongo as source of truth.

Auth: OAuth code+PKCE, server-held 10-min state, official Google ID-token validation, verified email allow-list, google_sub from verified identity only, Fernet encrypted refresh tokens, 24h absolute hashed sessions, secure __Host-session in production, exact Origin for non-GET. MCP bearer key and browser session are separate auth domains; DB errors fail closed.

Calendar: shared SHARED_CALENDAR_ID; acting user's Google token; timed instants aware; Asia/Kolkata calendar zone; strict half-open overlap a.start < b.end && b.start < a.end; back-to-back allowed; cancelled and transparent events do not block; all-day blocks [local midnight(start date), local midnight(exclusive end date)); app creates timed events, PATCH all-day gives 422, DELETE allowed. Slots use 09:00–18:00, 30-minute grid, same duration, no past slots, closeness then earlier tie, up to 3, next-day search.

Locking: Mongo lock key calendar:<calendar>; unique owner/fencing UUID; lease defaults 15 seconds; heartbeat and conditional extension/release; Google request timeout defaults 8 seconds (< lease); no TTL assumption. Google does not enforce our fencing token; remote outcome after client timeout remains uncertain.

Current MCP tools in backend/app/mcp_server/tools.py are only ping and whoami. Calendar list/create/update/delete/suggest tools, Claude connector instructions, and complete skill are T-013. No caller-supplied user/email argument may select identity.

Deployment: spec calls for separate Vercel backend and frontend projects. Historical backend URL is in frontend/vercel.json; current Vercel settings, integrated deployment and deployed commit were not inspected. Environment names in backend/.env.example: APP_ENV, MONGODB_URI, MONGODB_DB, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, OAUTH_REDIRECT_URI, FRONTEND_ORIGIN, FERNET_KEY, MCP_KEY_PEPPER, SHARED_CALENDAR_ID, CALENDAR_TZ, ALLOWED_EMAILS, SESSION_TTL_HOURS, SESSION_COOKIE_NAME, MCP_ALLOWED_HOSTS, MCP_MAX_REQUEST_BODY_BYTES, WORKDAY_START, WORKDAY_END, SLOT_GRID_MINUTES, LOCK_LEASE_SECONDS, GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS. Frontend example has VITE_CALENDAR_POLL_INTERVAL_MS. Never copy any value into docs/chat.

## G2 acceptance status

G2 requires AT-02 through AT-07b on production, frozen contract, saved OpenAPI snapshot and independent ChatGPT review. No live evidence below is PASS. Local fake tests are explicitly not production proof.

- Live backend smoke: BLOCKED — no integrated deployment/current target plus test sessions verified. Historical T-004 test predates DB auth/calendar implementation.
- Alice/Bob live sign-in and writer roles: BLOCKED — OAuth mocks only; no current production sessions/roles verified.
- AT-02 live owner/time 409, alternatives, no write and conflict log: BLOCKED — fake workflow coverage only.
- AT-03 live cross-user edit, immutable creator, conflict rollback/self-exclusion: BLOCKED — fake tests only.
- AT-04 live delete/metadata/repeated 404: BLOCKED — fake tests only.
- AT-05 live strict boundaries and UTC/IST equivalence: BLOCKED — local tests cover it, live criteria not run.
- AT-06 live single/multiday all-day, midnight, cancelled cases: BLOCKED — mocked/DST tests only; no real Calendar run.
- AT-07 live 20-round Alice/Bob race: BLOCKED — script exists, never run; no per-round results.
- Exactly one success/event and no residual lock per round: BLOCKED — assertions implemented in script, no live execution evidence.
- AT-07b Atlas contention/expiry/owner-release/lost-lease: BLOCKED — opt-in test exists; suite skipped it without MONGODB_TEST_URI.
- Live MCP database-backed authentication: BLOCKED — historical T-004 ping test used format-only authentication, not current T-005 credentials.
- Contract freeze/OpenAPI snapshot: NOT RUN — no OpenAPI snapshot found in tree.
- Independent G2 review artifact: BLOCKED — T-011 remediation/handoff exists but no standalone independent report found in integration tree. T-008 auth review is different scope and its report is protected/untracked in primary.
- AT-11/G3 cross-surface live sync: NOT RUN — frontend tests are local only.

## Owner prerequisites and remaining tasks

Before any destructive live script:
1. Provision a disposable dedicated Google Calendar and distinct allow-listed Alice/Bob test users; verify both writer/owner access. A dedicated test calendar was not verified. Never use personal/production calendar.
2. Check Google Cloud OAuth client, API enablement, scopes, callback URI, origins, allow-list, consent/testing-mode refresh expiry. Do not share credentials.
3. Create isolated Atlas test DB/network/user and use MONGODB_TEST_URI. Atlas behavior is not verified.
4. Verify backend/frontend Vercel projects, roots, branch/commit, protection, exact MCP_ALLOWED_HOSTS, FRONTEND_ORIGIN, OAUTH_REDIRECT_URI and frontend rewrite. No current Vercel setting was inspected.
5. Set test-only environment locally by variable name, create Alice/Bob sessions, issue test MCP keys as appropriate; never paste keys/cookies/values into chat.
6. Confirm deployment points to integration commit before running live checks.

Critical path:
1. Safe isolated live setup and integrated deployment.
2. Run live smoke and Atlas locks; record AT-02..07b including all 20 rounds and cleanup.
3. Save frozen OpenAPI snapshot and independent G2 review; satisfy G2.
4. T-013 (official next task, assigned to Codex #2): real MCP time/list/create/update/delete/suggest/whoami tools; complete skill/shared-calendar/SKILL.md, connector docs, prompts and AT-09/AT-10. Depends on G2 and requires live Claude test accounts/connector.
5. T-014 (Antigravity #3): security review and scripts/check_secrets.sh/check_no_chatbot.sh. Depends G3/G4.
6. T-015 owner runs AT-01–AT-13, records exact commit/date/environment/results in docs/TEST_REPORT.md. Depends T-014 and live services.
7. T-016: update README, REPORT.md and acceptance docs based on evidence. Current REPORT.md/TEST_REPORT.md need work.
8. T-017 owner dry-run, 3–5 minute demo recording, final submission. Depends G6. No G2 completion is implied by local tests.

## Commands and prior integration verification

First locate worktrees: git status --short --branch; git branch -avv; git worktree list --porcelain; git log --oneline --graph --decorate --all -25. Confirm integration HEAD and ancestors before work; no fetch was done for this audit.

Previously run on integration worktree (local only):
- Frontend npm ci --no-audit --no-fund: exit 0, 264 packages.
- npm test -- --reporter=dot: 19 passed.
- npm run typecheck: passed.
- npm run build: passed.
- From backend: python -m pytest -q -rs --tb=short: 225 passed, 2 skipped in 22.06s (Atlas requires MONGODB_TEST_URI; live MCP requires MCP_TEST_BASE_URL and MCP_TEST_BEARER_TOKEN).
- Focused backend workflow/routes: python -m pytest -q -rs --tb=short tests/integration/test_calendar_workflow.py tests/integration/test_events_routes.py: 24 passed.
- python -m compileall -q app tests ..\scripts; python -m pip check; git diff --cached --check; git diff --check: passed.
No live Google, Atlas, deployed MCP, smoke, race, or calendar test was run. No test command was executed during this audit; these are actual results from the integration verification immediately preceding it.

From integration worktree:
- Backend: cd backend; .\.venv\Scripts\python.exe -m pytest -q -rs; .\.venv\Scripts\python.exe -m compileall -q app tests ..\scripts; .\.venv\Scripts\python.exe -m pip check.
- Frontend: cd frontend; npm ci --no-audit --no-fund; npm test -- --reporter=dot; npm run typecheck; npm run build.
- Live smoke, from root only after isolated setup: backend\.venv\Scripts\python.exe scripts\smoke_test.py --confirm-live-test-target.
- 20-round race, same strict prerequisite: backend\.venv\Scripts\python.exe scripts\race_test.py --confirm-live-test-target.
- Atlas only on dedicated database: from backend, .\.venv\Scripts\python.exe -m pytest -q -rs tests\integration\test_locks_atlas.py.
- Live MCP requires locally set MCP_TEST_BASE_URL and MCP_TEST_BEARER_TOKEN: from backend, .\.venv\Scripts\python.exe -m pytest -q -rs tests\integration\test_mcp_mount_live.py.

## Preservation and immediate next action

Preserve all branches/worktrees and the primary worktree modifications/untracked files above. Do not reset, clean, delete, stage, or overwrite protected user files. Do not expose secrets, tokens, cookies, passwords or connection strings. Do not run race/smoke against personal calendar. Do not modify main, merge, push, deploy, or start T-014+ without scope/approval.

Immediate next action: verify this handoff's branch/commit, protect the primary worktree, then coordinate with owner for an isolated Alice/Bob Calendar + Atlas environment and a verified integrated preview deployment. Run live G2 tests only after those prerequisites are established; record exact evidence. Then hand off the gated T-013 task according to ownership.

## Audit uncertainty

- No official assessment PDF found in repository.
- No fetch/live GitHub query performed; remote refs are snapshots.
- No Vercel/Google/Atlas/Claude account settings inspected; current deployment and configuration unknown.
- No .env values were read. Dedicated calendar and test sessions are unverified.
- The T-008 auth review document remains only in primary worktree as protected untracked work.
