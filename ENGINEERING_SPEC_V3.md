Shared Calendar + Conflict Detection + Claude MCP: Engineering Specification v3.0
Consolidated from the PDF assessment, the owner's continuation brief, and two earlier planning rounds. This is the single document to hand to every AI tool.
0. Status, precedence and clocks
Status of everything in this document: WRITTEN (planning text only). Nothing is Implemented, Tested or Verified. Items marked [verify] depend on platform behaviour that nobody has checked yet and become explicit gate checks.
Vocabulary for work status (exact words): PLANNED, WRITTEN, IMPLEMENTED, LOCALLY TESTED, INTEGRATION TESTED, DEPLOYED, VERIFIED LIVE. Never claim a level you did not run.
Precedence when sources disagree: (1) the assessment PDF, (2) the owner's continuation brief, (3) this document, (4) earlier chat outputs.
Clock rule. Hours (H0, H7, ...) are elapsed wall-clock hours since T0, the moment the 48-hour assessment clock started. T0 = ________ (owner fills in). Deadline = T0 + 48 h = ________. The 32-hour development target ends at H32 (code freeze). Open risk: the plan has 48 elapsed hours of work and no sleep. See section 14, risk R-01.
1. Frozen technology stack
The stack is frozen. Changing it needs a strong technical reason and a written owner approval in DECISIONS.md.
Concern
Decision
Backend
Python 3.12, FastAPI, pydantic v2 + pydantic-settings, pymongo (sync), google-api-python-client, google-auth, google-auth-oauthlib, cryptography (Fernet), httpx, tzdata. No PyJWT (opaque server-side sessions).
Database
MongoDB Atlas M0 (PDF requires Firestore or Atlas)
Calendar
Google Calendar API v3, scopes calendar.events, calendar.readonly (from the PDF) plus openid email profile for identity
MCP
Official Python mcp SDK, FastMCP, stateless_http=True, json_response=True, streamable_http_path="/", mounted at /mcp inside the backend app
Frontend
Vite + React 18 + TypeScript, Tailwind, FullCalendar (@fullcalendar/react, timegrid, interaction), SWR, luxon, vitest
Hosting
Two Vercel projects from one monorepo: frontend (static + /api/* rewrite to backend) and backend (FastAPI + MCP). A separate MCP deployment exists only as a fallback (section 14).
AI host
claude.ai custom connector (remote Streamable HTTP) with a fixed request-header bearer key per user. Claude Desktop with local stdio is the backup.
Tests
pytest, pytest-cov, mongomock (plus real-Atlas integration tests for locks), vitest
Backend env var names (values never in Git): MONGODB_URI, MONGODB_DB, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, OAUTH_REDIRECT_URI, FRONTEND_ORIGIN, FERNET_KEY, MCP_KEY_PEPPER, SHARED_CALENDAR_ID, CALENDAR_TZ (default Asia/Kolkata), ALLOWED_EMAILS, SESSION_TTL_HOURS (24), SESSION_COOKIE_NAME, MCP_ALLOWED_HOSTS, WORKDAY_START (09:00), WORKDAY_END (18:00), SLOT_GRID_MINUTES (30), LOCK_LEASE_SECONDS (15), optional BACKEND_BASE_URL.
Frontend: no secrets. The backend URL is a public value hardcoded in frontend/vercel.json (Vercel rewrites do not read env vars).
2. Final architecture
 Alice's browser                              Bob's claude.ai account
      |  same-origin /api/*                          |  voice / text
      v                                              v
+-------------------------+                  +--------------------+
| frontend.vercel.app     |                  | Claude + SKILL.md  |
| static React + rewrite  |                  +---------+----------+
| /api/* -> backend       |       Streamable HTTP      | Authorization: Bearer mcp_<key_id>_<secret>
+-----------+-------------+                            v
            | proxied                    +--------------------------------------+
            v                            | backend.vercel.app                   |
+--------------------------------------+ |  /mcp (FastMCP, stateless)           |
| FastAPI backend (one Vercel app)     |<+   tools call /events routes in-      |
| auth deps -> events_service ->       | |   process via httpx ASGITransport    |
| conflicts / slots / locks -> gateway | |   with the same Authorization header |
| /auth /events /slots /users /me      | +--------------------------------------+
| /health /mcp                         |
+------+---------------------+---------+
       v                     v
+-------------+   +---------------------------+
| MongoDB     |   | Google OAuth + Calendar   |
| Atlas M0    |   | API (the shared calendar) |
+-------------+   +---------------------------+
Component
Owns
React SPA
Rendering, forms, conflict banner, polling. Never calls Google or Mongo. No AI or chat UI of any kind.
FastAPI backend
OAuth, sessions, MCP-key auth, validation, conflict engine, slot engine, locking, Google calls, Mongo writes. All business logic.
MCP server
Thin tool wrappers that call the backend's own routes. No logic, no secrets of its own.
Claude + SKILL.md
Turning speech into structured tool calls, presenting conflicts and alternatives, confirming before touching someone else's event.
Google Calendar
Source of truth for events.
MongoDB
users, sessions, oauth_states, mcp_credentials, mcp_audit, event_meta, conflict_logs, locks.
Web sign-in. GET /api/auth/google/login redirects to Google with PKCE, a server-stored single-use state (10 min), access_type=offline, prompt=consent. Google redirects to https://<frontend>.vercel.app/api/auth/google/callback, which the frontend proxies to the backend. The backend verifies state and PKCE, exchanges the code, enforces the email allow-list, reads calendarList accessRole (writes refused for reader and freeBusyReader), upserts the user with a Fernet-encrypted refresh token, creates a session row, and replies Set-Cookie: __Host-session plus a 302 to /. The cookie is HttpOnly; Secure; SameSite=Lax; Path=/ with no Domain. Its value is an opaque random id, and only its SHA-256 is stored in Mongo (24 h absolute expiry, revoked on logout). No token ever appears in a URL.
CSRF and CORS. Non-GET requests require Origin == FRONTEND_ORIGIN. Production browser traffic is same-origin through the proxy, so no CORS middleware is installed. Locally the Vite dev proxy forwards /api to localhost:8000.
MCP request. Claude calls /mcp with the bearer key. Middleware resolves the key to exactly one user. The tool calls the real /events route in-process with the same header. The route re-validates the key and uses that user's Google token.
Create or edit (any allow-listed writer, any event). Authenticate, validate, normalize to timezone-aware instants, acquire the calendar lock, fetch the window (paginated, singleEvents=true), drop cancelled events, build busy intervals, strict overlap check (PATCH excludes the event's own id), fencing check, then either 409 (conflict log, alternatives) or Google write with sendUpdates=none and extendedProperties.private plus event_meta, and release the lock in finally. Delete: authenticate, Google delete with the user's token, record deleted_by and deleted_at.
Token handling. Access token (about 1 h): use the cached one if more than 60 s remain, otherwise refresh. Refresh token: in Testing mode it expires after about 7 days. On invalid_grant set needs_reauth, clear tokens, return 401 reauth_required. Store refresh_issued_at and refresh_expires_at. Every login issues a fresh refresh token.
API contract (freezes at G2).
Route
Notes
GET /events?start&end
Paginated Google fetch. Each event: id, title, description, start, end (ISO with offset), time_zone, all_day, status, created_by, updated_by, is_mine.
POST /events, PATCH /events/{id}, DELETE /events/{id}
Flow above. PATCH on an all-day event: 422 all_day_not_editable. DELETE allowed.
GET /slots/suggest?date&duration_minutes[&around]
New in v3. Backs the suggest_slots tool. Returns alternatives, insufficient_slots, next_day_alternatives?, working_hours.
GET /me, GET /users
/me includes access_role and refresh-token hours remaining.
GET /health, /auth/google/login, /auth/google/callback, POST /auth/logout

/mcp
MCP keys only. Session cookies are rejected here, and MCP keys are rejected on /auth/*.
409 body: {error:"conflict", message, conflicts:[{event_id,title,owner_name,owner_email,start,end,all_day,date_range?}], alternatives:[{start,end}], insufficient_slots, next_day_alternatives?, working_hours:{start,end,time_zone}}.
Other codes: 401 (reauth_required when refresh fails), 403 forbidden (Google 403 mapped through), 404, 422 (validation, all_day_not_editable), 502 Google failure, 503 calendar_busy with Retry-After.
MCP tools: get_current_time, list_events, create_event, update_event, delete_event, suggest_slots, whoami. None takes a user or email parameter.
3. Decision register
ID
Decision
Status
D-01
Stack as in section 1
Approved (owner brief)
D-02
Two Vercel deployments; MCP mounted in backend; split only if the mount suite fails after two time-boxed attempts (max 90 min)
Approved
D-03
Opaque HttpOnly cookie sessions through a same-origin proxy; cross-site cookie mode only as a fallback with owner approval
Approved, subject to the deployment test
D-04
Permissions mirror the shared calendar: any allow-listed writer may edit or delete any event; created_by immutable; updated_by, deleted_by recorded; edits made in Google's UI show updated_by: unknown
Approved
D-05
Conflict rule a.start < b.end and b.start < a.end on aware instants; back-to-back is allowed
Approved
D-06
All-day events block as [00:00 start.date, 00:00 end.date) in CALENDAR_TZ; cancelled events never block
Approved
D-07
Free/Busy transparency ignored in v1; app creates timed events only; PATCH on all-day returns 422; DELETE allowed
Assumed approved. Owner to confirm (it was the open item in the last round)
D-08
Working hours 09:00-18:00 CALENDAR_TZ, 30-minute grid, same duration, ranked by closeness, minimum 2, up to 3
Approved
D-09
Lock: atomic upsert acquire, 15 s lease, unique owner, fencing check before the write, owner-checked release, no reliance on TTL
Approved
D-10
MCP keys: mcp_<key_id>_<secret>, HMAC-SHA256 with pepper, one row to one user, google_sub match, no user parameter on tools, issued by script, 30-day expiry, instant revocation
Approved
D-11
AI safety rule (confirm before editing or deleting an event that is not the caller's) lives in SKILL.md and tool descriptions, not in the backend
Approved
New items found while consolidating (v3). Each needs the owner's yes or no.
ID
Finding
Resolution proposed
Why it is needed
C-1
The old master prompt used 80% checkpoint and 90% stop. The owner's brief says 60/70/75/80.
Use the owner's thresholds (section 8, rule 9).
Owner instruction overrides.
C-2
The old P0 checklist registered redirect URIs on localhost:8000 and the backend domain. The approved cookie design uses the frontend origin.
Register http://localhost:5173/api/auth/google/callback and https://<frontend>.vercel.app/api/auth/google/callback.
Wrong URIs give redirect_uri_mismatch at the first login test.
C-3
The old secrets step generated a JWT secret and hand-made MCP keys. Both are gone.
Secrets are FERNET_KEY and MCP_KEY_PEPPER. Keys come only from issue_mcp_key.py.
Stale instructions would create unused secrets.
C-4
suggest_slots was a tool, but no API route backed it.
Add GET /slots/suggest before the G2 freeze.
A thin MCP layer cannot hold logic.
C-5
is_mine was used in the AI rules but missing from the event JSON.
Add is_mine computed per caller.
"My architecture review" cannot be resolved without it.
C-6
Every agent was told to update one HANDOFF.md and TASK_BOARD.md. Parallel tools would collide on those files.
One handoff file per tool in docs/handoffs/. docs/HANDOFF.md and TASK_BOARD.md are edited by the integration owner (or ChatGPT on the owner's behalf) only.
One owner per file.
C-7
mcp_server/ was owned by Codex #2 from G2, but T-001 and the P1 whoami need it earlier.
Antigravity #1 owns mcp_server/ until G2, then it is reassigned to Codex #2 on the task board.
Removes an ownership gap.
C-8
Weekend handling and past slots were unspecified.
WORKDAYS default is all seven days. next_day_alternatives = the next day within 7 days that has at least 2 free slots. Alternatives may not start before "now". The engine takes an injected now so tests are deterministic.
Needed for deterministic tests and no empty weekend results.
4. Execution roadmap (32-hour development target)
Gates are pass or fail. A missed gate triggers the fallback in section 14, not more effort.
Phase
Hours
Content
Gate (deadline)
P0
H0-3:30
Human track: T-000 repo (25 min), then cloud setup (section 11). Agent track from H0:25: Antigravity #1 builds T-001, Codex #1 builds T-002.
none
P1
H3:30-7
Deploy skeleton, MCP ping from claude.ai, DB-backed MCP credentials and whoami, OAuth with cookie session through the /api proxy, /me, token refresh.
G1a (H4:30): deployed /mcp with ping, connected from claude.ai. G1 (H7): both accounts sign in on prod, whoami correct per key, cookie flags verified, MCP mount suite passes.
P2
H7-13
Real CRUD, gateway, locking with fencing, all-day and cancelled handling, any-user edit and delete, 409 contract, /slots/suggest, redeploy.
G2 (H13): smoke and race scripts pass on prod (AT-02 to AT-07). Contract freezes.
P3
H13-21
Frontend: calendar, badges, modal, conflict banner, polling, all-day row, next_day_alternatives, reauth redirect and expiry warning.
G3 (H21): AT-11 web parts
P4
H13-23
MCP tools, SKILL.md, server instructions, connector docs.
G4 (H23): AT-09, AT-10 by typed prompts
P5
H23-29
Full AT run, voice runs, security pass, cold-start timing.
G5 (H29): AT-01 to AT-13 recorded
P6
H29-32
README, report draft, code freeze.
G6 (H32): tag v1.0-freeze
Tail
H32-48
H32-38 dry runs (fix blockers only). H38-42 final report. H42-46 record the video (warm all services, both users re-sign-in the day before). H46-48 submit and buffer.
Submission
Task backlog.
ID
Owner
Goal
Needs
Gate
T-000
Owner + Claude chat #1
Repo bootstrap and docs skeleton
none
P0
T-001
Antigravity #1
Local FastAPI + /mcp with ping
T-000
G1a
T-002
Codex #1
Pure engine: conflicts, slots, locks + unit tests
T-000
G1
T-003
Owner
Cloud setup: Google, calendar, Atlas, Vercel, secrets
T-000
G1a
T-004
Antigravity #1
Deploy skeleton, run the mount suite on the deployed URL
T-001, T-003
G1a
T-005
Antigravity #1
security/ (crypto, MCP keys, deps), issue_mcp_key.py, real /mcp auth, whoami
T-004
G1
T-006
Antigravity #1
OAuth, sessions, /me, token refresh, needs_reauth (split in two tasks if usage is tight)
T-004
G1
T-007
Antigravity #2
Frontend skeleton: Vite, vercel.json rewrite, sign-in, show /me
T-004
G1
T-008
ChatGPT
Independent review of auth, cookies, MCP keys
T-005, T-006
G1
T-009
Antigravity #1
events_service, calendar_gateway, routers, lock wiring, all-day, metadata, /slots/suggest
G1, T-002
G2
T-010
Codex #1
Integration tests with fake gateway, smoke_test.py, race_test.py
T-009
G2
T-011
ChatGPT
Independent review of locking and all-day logic
T-009
G2
T-012
Antigravity #2
Calendar UI, modal, conflict banner, polling, reauth
G2
G3
T-013
Codex #2
MCP tools, instructions, SKILL.md, connector docs
G2
G4
T-014
Antigravity #3
Security pass, check_secrets.sh, check_no_chatbot.sh
G3, G4
G5
T-015
Owner
Run AT-01 to AT-13 including voice, record results
T-014
G5
T-016
Claude chat #1
README, REPORT.md, ACCEPTANCE_TESTS.md
G5
G6
T-017
Owner
Dry run, recording, submission
G6
Submit
5. AI tool allocation and file ownership
Quotas of every tool are unknown, so no tool is assumed unlimited. Each task must fit in one sitting.
Tool
Role
Only this tool edits
Antigravity #1
Backend main
backend/app/** except the engine files, backend/scripts/, backend/requirements.txt. Owns main.py (lifespan and the /mcp mount) and mcp_server/ until G2.
Codex #1
Engine, tests
services/conflicts.py, services/slots.py, services/locks.py, backend/tests/**, scripts/smoke_test.py, scripts/race_test.py
Codex #2
MCP and skill (from G2)
backend/app/mcp_server/, skill/
Antigravity #2
Frontend (from H3:30)
frontend/**
Antigravity #3
Reserve, security review
scripts/check_*.sh, otherwise nothing until reassigned
ChatGPT
Independent reviewer at G1 and G2, second opinion after two failed fixes
no code by default
Claude chat #1
Drafting
README.md, docs/REPORT.md, docs/ACCEPTANCE_TESTS.md, docs/TEMPLATES.md
Claude chats #2 and #3
Reserved as the Alice and Bob claude.ai accounts. Do not spend them on development.
nothing
Owner (integration owner)
Merges to main, docs/HANDOFF.md, docs/TASK_BOARD.md

Shared files (DECISIONS.md, ERROR_LOG.md) are append-only with unique entry ids. main.py is the only code seam, and only Antigravity #1 edits it. Each tool works on its own branch feat/<area>-<name>.
6. Repository structure
shared-calendar-assessment/
  README.md
  AGENTS.md                      # pointer to docs/AGENT_INSTRUCTIONS.md (Codex reads AGENTS.md)
  .gitignore
  docs/
    AGENT_INSTRUCTIONS.md        # the master prompt (section 7)
    PROJECT_MASTER_PLAN.md  PROJECT_STATUS.md  ARCHITECTURE.md  TASK_BOARD.md
    DECISIONS.md  ERROR_LOG.md  HANDOFF.md  TEST_REPORT.md  TEMPLATES.md
    ACCEPTANCE_TESTS.md  REPORT.md
    handoffs/                    # one file per tool, e.g. HANDOFF-antigravity-1.md
  backend/                       # Vercel project 1 (Root Directory = backend)
    requirements.txt  .env.example
    app/
      main.py                    # FastAPI app, lifespan -> mcp.session_manager.run(), mounts /mcp
      config.py  db.py  schemas.py
      security/                  # sessions.py oauth_google.py mcp_keys.py crypto.py deps.py
      routers/                   # auth.py events.py slots.py users.py health.py
      services/                  # conflicts.py slots.py locks.py events_service.py calendar_gateway.py tokens.py
      mcp_server/                # server.py tools.py asgi.py client.py
    scripts/                     # issue_mcp_key.py check_tokens.py
    tests/                       # unit/ integration/
  frontend/                      # Vercel project 2 (Root Directory = frontend)
    vercel.json                  # rewrites /api/(.*) -> backend
    vite.config.ts               # dev proxy /api -> localhost:8000
    src/                         # components/ hooks/ lib/   (no chat UI anywhere)
  skill/shared-calendar/SKILL.md
  scripts/                       # smoke_test.py race_test.py check_no_chatbot.sh check_secrets.sh
7. Master instruction prompt (save as docs/AGENT_INSTRUCTIONS.md; paste at the start of every session)
# PROJECT MASTER INSTRUCTIONS v3: Shared Calendar + Conflict Detection + Claude MCP

START PROTOCOL: read this fully. Read your own file docs/handoffs/HANDOFF-<your-tool>.md, then
docs/HANDOFF.md, docs/PROJECT_STATUS.md, docs/TASK_BOARD.md. Then INSPECT the repo (git status,
git log -10, the files you will touch). Never trust a handoff without checking the real code.
Only then start the task assigned to you in TASK_BOARD.md. If you have no assigned task, ask.

## 1. Objective
Take-home assessment (48 h limit, 32 h development target): a multi-user shared Google Calendar
system with cross-user conflict detection, alternative slots, a custom React frontend on Vercel,
and an MCP server + SKILL.md used from claude.ai (voice or text) for Add/Edit/Remove.
The assessment PDF is authoritative. Do not omit, change or invent mandatory requirements.
Test users: Alice (User A, calendar owner) and Bob (User B).

## 2. Mandatory requirements (from the PDF)
Backend: FastAPI; MongoDB Atlas; Google Calendar API; GET /events, POST /events,
PATCH /events/{id}, DELETE /events/{id}; Google OAuth 2.0 (scopes calendar.events,
calendar.readonly, plus openid email profile for identity); creator identity, timestamps and
conflict logs in the DB; timezone-aware conflict detection across ALL users; exact back-to-back
boundaries (14:00-15:00 vs 15:00-16:00) are NOT conflicts; name the user holding the conflict;
at least 2 alternative slots on the same day within documented working hours; HTTPS deployment
with no cold-start pain.
Frontend: React on Vercel; Google Sign-In; shared Day/Week view; per-user colors or badges;
manual create/edit/delete (title, start, end, time zone, description); visual conflict warning
showing who holds the slot, the time range and one-click alternatives; polling every 3-5 s
plus a manual Refresh button. ABSOLUTELY NO AI chatbot, chat box, assistant sidebar or
natural-language input in the frontend.
AI/MCP: remote HTTPS Streamable HTTP MCP at /mcp, connected to claude.ai as a custom
connector; SKILL.md; MCP-to-backend auth by environment-configured, user-scoped bearer keys
(never hardcoded); voice or text Add, Edit, Remove; conversational conflicts: name the holder
and range, present the API's alternatives, book the user's choice on the NEXT turn.
Deliverables: public GitHub repo with README, live Vercel and backend/MCP URLs, reviewer
access instructions, AI Code Evaluation & Testing Report, unit and integration tests for
conflict and slot logic, 3-5 minute split-screen narrated demo.

## 3. FROZEN stack (change only with written owner approval in DECISIONS.md)
Python 3.12, FastAPI, pydantic v2, pymongo (sync), google-api-python-client,
google-auth(-oauthlib), cryptography (Fernet), httpx, tzdata. NO PyJWT. Tests: pytest, mongomock.
Atlas M0. Frontend: Vite + React 18 + TypeScript + Tailwind + FullCalendar + SWR + luxon + vitest.
MCP: official mcp SDK, FastMCP(stateless_http=True, json_response=True, streamable_http_path="/"),
mounted at /mcp INSIDE the backend app. Hosting: TWO Vercel projects, frontend/ and backend/.
A separate MCP deployment exists only as a documented fallback.

## 4. Architecture and business rules
- All business logic lives in the backend. MCP tools are thin: they call the backend's own
  routes in-process via httpx ASGITransport (or HTTPS when BACKEND_BASE_URL is set), forwarding
  the caller's Authorization header. The backend re-validates it on every call.
- FastAPI lifespan must enter mcp.session_manager.run(). The Mongo client is created lazily at
  module level and never depends on lifespan. An ASGI normalizer maps /mcp to /mcp/ without a
  redirect (redirects can drop the Authorization header). Host-header protection must allow
  the backend domain (MCP_ALLOWED_HOSTS).
- Google Calendar is the source of truth for events. Mongo holds users, sessions, oauth_states,
  mcp_credentials, mcp_audit, event_meta, conflict_logs, locks.
- Each request uses the ACTING user's own Google token. Never expose one user's credentials
  to another.
- Permissions mirror the shared calendar: any allow-listed user with writer/owner access may edit
  or delete ANY event. Authorization is delegated to Google (Google 403 becomes our 403).
  created_by is immutable; write updated_by, updated_at, deleted_by, deleted_at. Edits made
  directly in Google's UI show updated_by "unknown". Events born in Google take created_by from
  Google's creator.email; unknown emails show as "external".
- Overlap rule: a.start < b.end and b.start < a.end on timezone-AWARE instants. Naive datetimes
  are forbidden internally; reject naive input unless a time_zone is supplied. Never call
  datetime.now() or utcnow() without a timezone.
- Cancelled events (status == "cancelled") never block. All-day events DO block, as
  [00:00 start.date, 00:00 end.date) in CALENDAR_TZ (end.date is exclusive). Free/Busy
  transparency is ignored in v1. The app creates timed events only. PATCH on an all-day event
  returns 422 all_day_not_editable; DELETE is allowed.
- CALENDAR_TZ (default Asia/Kolkata) governs working hours (09:00-18:00), "same day" and
  all-day boundaries. At startup compare it with the calendar's real timeZone and warn on mismatch.
- Slots: 30-minute grid inside working hours, same duration as requested, no strict overlap with
  any busy interval (the requester's own events count as busy), not starting before now,
  rank by closeness to the requested start (earlier wins ties), exclude the requested slot,
  return up to 3. If fewer than 2: return them with insufficient_slots=true plus
  next_day_alternatives (the next day within 7 days with at least 2 free slots). Days of the week
  are not restricted unless WORKDAYS is set. The engine takes an injected now.
- Create/patch flow: auth -> validate -> acquire lock -> fetch window (paginated,
  singleEvents=true) -> drop cancelled -> build busy intervals -> strict overlap (PATCH excludes
  own id) -> fencing check -> 409 (+conflict_log) or Google write (sendUpdates=none,
  extendedProperties.private) + event_meta -> release lock in finally.
- Locking: collection locks, _id="calendar:<id>", fields owner (uuid4 per attempt), acquired_at,
  expires_at. Acquire = update_one({_id, expires_at<=now}, {$set owner/acquired_at/expires_at},
  upsert=True); DuplicateKeyError means held. Lease 15 s; retry every 100-250 ms (jitter) for up
  to 5 s, then 503 calendar_busy with Retry-After. Before the Google write extend the lease with
  a filter on {_id, owner, expires_at>now}; no match means abort WITHOUT writing. Release =
  delete_one({_id, owner}). Never rely on TTL for expiry. Total request time must stay under
  the Vercel function limit [verify and set maxDuration].
- API: GET /events, POST /events, PATCH/DELETE /events/{id}, GET /slots/suggest, GET /me,
  GET /users, GET /health, /auth/google/login|callback, POST /auth/logout, /mcp. Event JSON:
  id, title, description, start, end (ISO with offset), time_zone, all_day, status, created_by,
  updated_by, is_mine.
- 409 body: {error:"conflict", message, conflicts:[{event_id,title,owner_name,owner_email,start,
  end,all_day,date_range?}], alternatives:[{start,end}], insufficient_slots,
  next_day_alternatives?, working_hours:{start,end,time_zone}}.
- Other codes: 401 (reauth_required when refresh fails), 403 forbidden, 404, 422, 502, 503.

## 5. Authentication
Web: backend-driven OAuth code flow with PKCE and single-use server-stored state (10 min).
access_type=offline and prompt=consent on every login. Enforce the ALLOWED_EMAILS list; read
calendarList accessRole and deny writes for read-only roles. Session = opaque random id; cookie
SESSION_COOKIE_NAME (prod: __Host-session; HttpOnly; Secure; SameSite=Lax; Path=/; no Domain);
sha256 stored in Mongo sessions, 24 h absolute expiry, revoked on logout. The frontend proxies
/api/* to the backend (vercel.json rewrite; Vite proxy locally), so the browser is same-origin:
NO CORS middleware. Non-GET requests require Origin == FRONTEND_ORIGIN. OAUTH_REDIRECT_URI
comes from config, never from the request Host. Registered redirect URIs:
http://localhost:5173/api/auth/google/callback and
https://<frontend>.vercel.app/api/auth/google/callback. Fallback (owner approval only):
cross-site cookie mode, SameSite=None, CORS for the exact frontend origin.
Google tokens: refresh token Fernet-encrypted; cached access token + expiry; refresh when under
60 s remain. On invalid_grant set needs_reauth, clear tokens, return 401 reauth_required. Store
refresh_issued_at and refresh_expires_at (Testing mode: about 7 days; use
refresh_token_expires_in if present).
MCP: collection mcp_credentials: key_id (unique), HMAC-SHA256(key, MCP_KEY_PEPPER), user_id,
user_email, google_sub, created_at, expires_at (default 30 days), revoked_at, last_used_at.
Key format mcp_<key_id>_<secret> with a 32-random-byte secret, shown once at issuance. Issuance
only via scripts/issue_mcp_key.py, which refuses unless the user already signed in via Google.
Resolution: lookup by key_id, hmac.compare_digest, not revoked or expired, user allow-listed and
enabled, users[user_id].google_sub == credential.google_sub. Identity comes ONLY from this row.
Tools have no user or email parameter; unknown request fields are rejected; client identity
headers are ignored. MCP keys work only on /events*, /slots/*, /users, /me; session cookies do
not work on /mcp. Revocation applies on the next request (no cache). Audit to mcp_audit
(key_id, user, tool, time). Never log the Authorization header or any secret.

## 6. Repository, ownership, conventions
Structure is in docs/ARCHITECTURE.md. Edit ONLY files assigned to you in TASK_BOARD.md. If you
need a change elsewhere, write the request in your own handoff file; do not edit the file.
DECISIONS.md and ERROR_LOG.md are append-only with unique ids. Type hints everywhere; small
pure functions for conflicts, slots and locks; ISO-8601 with offset on the wire; no dead code;
no new dependency without a DECISIONS.md entry; commits like "feat(conflicts): ...".

## 7. Security
No secrets in Git, logs, screenshots or docs; env vars only; commit only .env.example. Encrypt
tokens at rest. Validate all input. Never ask for or store Gmail passwords. If a secret is
committed: stop and report; it must be rotated, deleting is not enough.

## 8. Testing
Follow docs/ACCEPTANCE_TESTS.md (AT-01 to AT-13). Unit tests must cover: boundaries,
partial/contained/identical overlap, IST vs UTC for the same instant, a DST zone, PATCH excluding
own id, all-day single/multi-day/midnight boundary/UTC-vs-IST day, cancelled ignored,
alternatives inside working hours and never overlapping, fewer than 2 slots, end<=start, naive
input rejected, lock acquire/expire/reclaim/non-owner release. Integration tests use a fake
gateway (test-only) and, for locks, a real Atlas test database. Live smoke and race scripts run
against the deployed API. Status words (exact): PLANNED / WRITTEN / IMPLEMENTED / LOCALLY
TESTED / INTEGRATION TESTED / DEPLOYED / VERIFIED LIVE. Never claim a higher level than you
ran. No mocks, hardcoded availability or fake sync in place of a mandatory feature. Temporary
scaffolding (the G1a ping tool, the format-only auth middleware) must be logged in DECISIONS.md
and removed or replaced at its gate.

## 9. Usage and context rule (highest priority, non-negotiable)
Never fabricate usage percentages. If your platform shows a usage or context meter, follow this
schedule. If it does not, treat context warnings, truncated output, slowdown or forgetting
earlier instructions as the 75% signal.
- 60%: estimate whether the current task can be finished; say so in your handoff file.
- 70%: write a progress checkpoint to your handoff file and commit.
- 75%: accept no new tasks; prepare the handoff.
- 80%: STOP implementation. Write the complete handoff, commit, push, tell the owner.
Priority order: preserve existing work; save progress; write the handoff; finish documentation;
only then optional work. Never skip a handoff to finish one more item. Update your handoff file
at every task boundary regardless of usage. A handoff contains: overall status; tasks done;
files created or modified; decisions; architecture notes; working features with status words;
incomplete features; bugs; fixes tried; fixes verified; tests run and results; branch and latest
commit; EXACT next action; commands to continue; env var NAMES (never values).

## 10. Error procedure
Capture the full error -> root cause (config / dependency / implementation / API integration /
environment) -> smallest fix -> implement -> rerun the relevant test -> confirm -> log in
docs/ERROR_LOG.md. No random fix loops. After TWO failed attempts at the same issue, STOP and
request independent review with the error log attached.

## 11. Git workflow
Only the integration owner merges to main. Branches feat/<area>-<name>. Commit small and often.
Before starting: git pull and check the branch. Before stopping: commit, push, record branch and
commit hash in your handoff file. Tag milestones (v0.1-skeleton, v0.2-backend, v1.0-freeze).

## 12. Task allocation and definition of done
Work only on the task in TASK_BOARD.md. Do not parallelize dependent work. No refactors outside
your task. Never rewrite working code without a verified reason in DECISIONS.md. Done = code on
its branch, its tests written and passing, status stated with the exact words, docs updated,
your handoff current, no secrets, no unrelated changes.

## 13. NEVER change without owner approval
The stack; the database; the two-deployment layout; the API contract and 409 shape; the overlap
and boundary rule; the all-day and cancelled rules; the permission model; the lock design; the
auth model (cookie sessions, MCP key model); file ownership; the no-chatbot-in-frontend rule;
scope (adding or dropping any mandatory requirement).
8. Templates (save as docs/TEMPLATES.md)
## T1. TASK ASSIGNMENT
ID: T-___   Tool: ___   Branch: feat/___   Gate: ___
Goal (one sentence):
Files you may edit:
Files you must NOT edit:
Read first:
Acceptance criteria (testable):
Tests to run:
Depends on: T-___
Budget guard: at 70% write a checkpoint; at 80% stop and hand off, even if unfinished.

## T2. TASK COMPLETION REPORT
ID: T-___   Tool: ___   Branch / commit: ___
Status (IMPLEMENTED / LOCALLY TESTED / INTEGRATION TESTED / DEPLOYED / VERIFIED LIVE): ___
Files created:                 Files modified:
Tests run (command -> result):
Decisions made (ids):
Known gaps:
Next action:

## T3. ERROR REPORT
Date / tool: ___   Task: T-___   ERROR_LOG id: E-___
Exact command or action:
Full error output (no secrets):
Category: config | dependency | implementation | API integration | environment
Root cause (evidence, not a guess):
Attempt 1: change -> result
Attempt 2: change -> result      (STOP here; request independent review if still failing)
Final fix / verification command / result:

## T4. USAGE CHECKPOINT
Tool / account: ___   Meter reading (percent) or observed signal: ___   (never invent a number)
Threshold reached: 60 (evaluate) | 70 (checkpoint) | 75 (no new tasks) | 80 (full handoff)
Current task: T-___   Remaining effort estimate: ___   Can finish safely? yes / no
Checkpoint written to: docs/handoffs/HANDOFF-<tool>.md   Commit: ___

## T5. AGENT HANDOFF
Overall status:                     Branch + latest commit:
Tasks completed:                    Files created / modified:
Decisions (ids):                    Architecture notes:
Working features (with status word):
Incomplete features:
Bugs / errors, fixes attempted, fixes verified:
Tests run and results:
Env var names / dependencies needed (names only):
Unresolved questions:
Risks / known limits:
EXACT NEXT ACTION (one sentence):
Commands to continue:
First step for the next tool: read this, inspect the repo, verify every claim.

## T6. GATE VERIFICATION
Gate: G___   Date / commit: ___   Environment URLs: ___
Checks (pass / fail + evidence link):
 [ ] Alice can sign in      [ ] Bob can sign in
 [ ] An action on surface X shows on surface Y within 10 s
 [ ] Cross-user conflict detected, holder named, at least 2 alternatives
 [ ] Back-to-back accepted
Failures -> ERROR_LOG ids:
Gate result: PASS / FAIL
State files. PROJECT_MASTER_PLAN.md: requirements checklist mapped to PDF sections, roadmap, gates (rarely changes). PROJECT_STATUS.md: one row per requirement with a status word and an evidence link. ARCHITECTURE.md: architecture as built, including the contract. TASK_BOARD.md: tasks, owner, files, dependencies, status, branch (owner edits). DECISIONS.md: dated decisions, dependency additions, scaffolding log. ERROR_LOG.md: every error with root cause and verified fix. HANDOFF.md: owner's index of current handoffs. docs/handoffs/HANDOFF-<tool>.md: each tool's own handoff, overwritten each time (history lives in Git). TEST_REPORT.md: dated results with commit and environment. These feed the final report.
9. Acceptance testing checklist
Alice = User A and calendar owner. Bob = User B. Record every result in TEST_REPORT.md with date, commit and environment.
ID
Test
Pass when
[ ] AT-01
Alice and Bob sign in on prod. A third non-allow-listed account tries.
/me shows each correct email, name and a distinct color. Third account rejected. Both have writer or owner role.
[ ] AT-02
Alice holds 14:30-15:30 IST. Bob creates 14:00-15:00.
409 names Alice and the range. At least 2 alternatives, all inside 09:00-18:00 IST, same duration, none overlapping. No event created. A conflict_logs row exists.
[ ] AT-03
Alice PATCHes Bob's event. Then edits one into a conflict. Then moves one into its own old slot.
200, created_by still Bob, updated_by Alice, Google reflects it. Edit into conflict gives 409 and the event is unchanged. Self-overlap edit gives 200.
[ ] AT-04
Alice deletes Bob's event, then deletes it again.
Gone from Google and the site within one poll. deleted_by and deleted_at set. Second delete gives 404.
[ ] AT-05
Existing 14:00-15:00 IST. Create 15:00-16:00 and 13:00-14:00. Repeat with UTC input (08:30Z = 14:00 IST). Try 14:59.
Both adjacent bookings give 201 in either order and either timezone. 14:59 gives 409.
[ ] AT-06
All-day event made in Google's UI. Timed attempt that day. Repeat for a multi-day event, a timed event ending exactly at midnight, a 23:00Z event on the previous UTC day, and a cancelled event.
409 with all_day: true, holder named, empty same-day alternatives, insufficient_slots, at least 2 next_day_alternatives. Multi-day blocks only covered days. Midnight-boundary event accepted. 23:00Z event conflicts (04:30 IST). Cancelled never blocks.
[ ] AT-07
race_test.py fires Alice's and Bob's POSTs for one slot simultaneously, 20 rounds.
Each round: exactly one 201 and one 409 (or a 503 that resolves to 409 on retry). Exactly one Google event per round. No lock left behind.
[ ] AT-07b
Lock mechanics: unit tests on mongomock, integration on real Atlas.
Live lock blocks. Expired lock is reclaimable immediately. Non-owner release is a no-op. Lost lease aborts the write. No TTL dependence.
[ ] AT-08
Set Bob's cached access-token expiry to the past, then call GET /events via web and via list_events.
Both succeed. New expiry stored. token_refreshed log line.
[ ] AT-08b
Revoke the app in Bob's Google account, use the site and a tool, then re-login.
401 reauth_required. UI redirects to sign-in. Tool says Bob must sign in again. Works after re-login. Remaining-days display is accurate.
[ ] AT-09
whoami with each key. Create with Alice's key while passing Bob's email as an extra field. Revoked key. Rotated-out key. /auth/* with a key. /mcp with a session cookie.
Each key returns only its own user. Extra field rejected or ignored, event is Alice's. Revoked and rotated keys give 401 at once. Cross-principal calls give 401 or 403. mcp_audit holds key_id and no secrets.
[ ] AT-10
Per user, voice (note whether OS dictation or Claude voice): "Schedule a 1-hour design sync tomorrow at 3 PM IST", "Move my architecture review to 4:30 PM today", "Cancel the design sync tomorrow at 3 PM". Then a forced conflict.
Each operation succeeds 3 runs in a row per user. Conflict: Claude names the holder and range in IST, lists the API's alternatives verbatim, stops, and books the chosen one next turn at the exact slot. Ambiguous matches trigger a question. A match only on someone else's event triggers a confirmation.
[ ] AT-11
Create, edit and delete in Google's UI, via Claude, and via the site. Press Refresh. Leave the tab idle, then refocus.
Each change shows on the other surfaces within 10 s. Refresh is immediate. Polling survives idle and focus. No chatbot UI (check_no_chatbot.sh plus visual check).
[ ] AT-12
Inspect cookie flags. Cross-origin POST. Unauthenticated direct backend call. Secret scan.
HttpOnly; Secure; SameSite=Lax. Cross-origin POST rejected by the Origin check. Direct calls give 401. No secrets in repo or history (check_secrets.sh).
[ ] AT-13
After 10+ minutes idle, time the first /events and the first MCP call.
Timings recorded. Warm-up routine documented.
Gate checklists.
[ ] G1a (H4:30): deployed POST /mcp without a slash returns 200 with no redirect; initialize, tools/list, tools/call ping work; missing or invalid key gives 401; no Host-header 421; unauthenticated curl to the production URL is not a Vercel login page (Deployment Protection off) [verify]; claude.ai connects for both accounts; note whether Skill upload is available on both plans [verify].
[ ] G1 (H7): mount suite also passes after an idle cold start; /health works; both accounts sign in on prod; Set-Cookie and the 302 survive the /api rewrite [verify]; cookie flags correct; whoami correct per key; tool can read the Authorization header in stateless mode [verify]; ChatGPT review done.
[ ] G2 (H13): AT-02 to AT-07b pass on prod; contract frozen; OpenAPI snapshot saved; ChatGPT review done.
[ ] G3 (H21): web parts of AT-11 and AT-12; proxy latency measured; no chat UI.
[ ] G4 (H23): AT-09 and AT-10 pass with typed prompts for both users.
[ ] G5 (H29): AT-01 to AT-13 recorded in TEST_REPORT.md.
[ ] G6 (H32): README works from a clean clone; secret scan clean over full history; tag v1.0-freeze.
10. Mandatory assessment deliverables (PDF section 5)
[ ] 1. GitHub repo (public): frontend, backend including MCP, SKILL.md, comprehensive README.md with setup, .env.example files, no secrets.
[ ] 2. Live URLs: Vercel frontend URL, backend/MCP HTTPS URL (/mcp), instructions for adding the custom connector and Skill in claude.ai.
[ ] 3. Reviewer demo access: how to inspect the live frontend. Reviewers who are not test users cannot sign in, so the video is the proof for both accounts. Never send passwords. Document the Testing-mode 7-day token limit.
[ ] 4. AI Code Evaluation & Testing Report (Markdown or PDF): (a) which AI assistants were used and how they were prompted; (b) edge cases and bugs from AI-generated code and the fixes (timezones, token refresh, race conditions); (c) unit and integration test results for conflict detection and slot suggestion. Source material: ERROR_LOG.md, TEST_REPORT.md, the exact voice prompts used.
[ ] 5. Split-screen video, 3 to 5 minutes, narrated: Claude on the left, Google Calendar top-right, Vercel frontend bottom-right (no AI chat in that window). Must show: both accounts adding, editing and removing; at least one cross-user conflict resolved through an AI-suggested alternative; Calendar and website both updating accurately; manual conflict detection in the website.
11. T-000 and cloud setup, exact instructions
None of this has been run. It is WRITTEN only.
T-000: repository bootstrap (about 25 minutes, owner with Claude chat #1)
1.  Confirm tools: python --version (3.12), node -v (20 or newer), git --version.
2.  Create the empty public GitHub repo shared-calendar-assessment (no README, no license template, so the first push is clean).
3.  Create the tree:
mkdir shared-calendar-assessment && cd shared-calendar-assessment
git init -b main
mkdir -p docs/handoffs backend/app/security backend/app/routers backend/app/services backend/app/mcp_server backend/scripts backend/tests/unit backend/tests/integration frontend/src/components frontend/src/hooks frontend/src/lib skill/shared-calendar scripts
touch backend/requirements.txt backend/.env.example frontend/.env.example skill/shared-calendar/SKILL.md
for f in PROJECT_MASTER_PLAN PROJECT_STATUS ARCHITECTURE TASK_BOARD DECISIONS ERROR_LOG HANDOFF TEST_REPORT TEMPLATES ACCEPTANCE_TESTS REPORT; do echo "# $f" > docs/$f.md; done
4.  .gitignore must contain at least: .env, .env.* with an exception !.env.example, .vercel/, .venv/, venv/, __pycache__/, .pytest_cache/, node_modules/, dist/, .mypy_cache/, *.pem.
5.  Save section 7's code block as docs/AGENT_INSTRUCTIONS.md. Save section 8's code block as docs/TEMPLATES.md. Save section 9's table as docs/ACCEPTANCE_TESTS.md. Put section 3's decision register in docs/DECISIONS.md and the section 4 backlog in docs/TASK_BOARD.md (mark T-000 done, T-001 and T-002 assigned).
6.  Create AGENTS.md with three lines: "Read docs/AGENT_INSTRUCTIONS.md in full before doing anything. Then read your handoff file in docs/handoffs/. Work only on the task assigned in docs/TASK_BOARD.md."
7.  git add -A && git commit -m "chore: bootstrap repo and project docs", add the remote, git push -u origin main. Then create branches feat/backend-mcp-skeleton and feat/engine-core from main.
8.  Done when: git ls-files shows the docs and tree, git log shows one commit, no .env file is tracked.
T-003: cloud setup (owner, H0:25 to H3:30, runs while the agents work)
1.  Accounts. Vercel (Hobby), MongoDB Atlas (free), and both Google accounts can sign in to Google Cloud Console. Decide which is Alice.
2.  Fix the Vercel project names now (create the two projects and note the exact <frontend>.vercel.app and <backend>.vercel.app domains). The redirect URI and vercel.json need them. Root Directory: frontend and backend.
3.  GCP project. Create it, enable the Google Calendar API. No billing account needed.
4.  OAuth consent screen: External, publishing status Testing. Scopes: calendar.events, calendar.readonly, openid, email, profile. Add both emails as Test Users.
5.  OAuth client: type Web application. Authorized redirect URIs exactly: http://localhost:5173/api/auth/google/callback and https://<frontend>.vercel.app/api/auth/google/callback. Do not add preview URLs. (This replaces the earlier localhost:8000 and backend-domain URIs, see C-2.)
6.  Shared calendar. Alice creates it and shares it with Bob using Make changes to events. Bob accepts, confirms it appears in his own calendar list, and creates then deletes a test event on it. Copy the Calendar ID (Settings, Integrate calendar). Read the calendar's time zone and set CALENDAR_TZ to match.
7.  Atlas M0. Create a DB user with a strong password, allow 0.0.0.0/0 for the assessment, copy the connection string.
8.  Secrets (generate locally, never paste into any chat): python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" for FERNET_KEY, and python -c "import secrets; print(secrets.token_urlsafe(32))" for MCP_KEY_PEPPER. Keep them in a password manager. Enter all backend env vars in the Vercel dashboard (production). Keep a local backend/.env that is git-ignored.
9.  claude.ai check. On both Claude accounts open Settings, Connectors and confirm "Add custom connector" exists. Note whether voice mode lists connectors and whether Skill upload is offered. Record the answers in DECISIONS.md.
10.  Done when: both users can edit the shared calendar in calendar.google.com, the OAuth client and test users exist, Atlas connects from your machine, both Vercel projects exist, and all env var names from section 1 have values stored.
12. First task cards
T-001: Antigravity #1, branch feat/backend-mcp-skeleton
Starts as soon as T-000 is pushed. No cloud account is needed.
Goal: A local FastAPI app that serves /health and a stateless Streamable HTTP MCP endpoint at
/mcp with one tool, ping, proving the mount pattern. No Google, no Mongo yet.

Files you may edit or create: backend/requirements.txt, backend/.env.example,
  backend/app/main.py, backend/app/config.py, backend/app/mcp_server/{server.py,tools.py,asgi.py},
  backend/tests/integration/test_mcp_mount.py
Files you must NOT edit: everything else.
Read first: docs/AGENT_INSTRUCTIONS.md (sections 3, 4, 8).

Do:
1. FastAPI app with GET /health returning {"status":"ok"}.
2. FastMCP(stateless_http=True, json_response=True, streamable_http_path="/"); the FastAPI
   lifespan enters mcp.session_manager.run(); mount at /mcp.
3. ASGI path normalizer so POST /mcp (no trailing slash) is handled without a redirect.
4. TEMPORARY auth middleware on /mcp: require "Authorization: Bearer mcp_..." (format check
   only), else 401. Log it in DECISIONS.md as temporary; it is replaced at G1.
5. Tool ping() returns "pong". Make allowed hosts configurable via MCP_ALLOWED_HOSTS (default
   permissive locally) so it also works behind the production domain.
6. Pin exact dependency versions. Python 3.12. Confirm the entrypoint file name against
   Vercel's current FastAPI docs.

Acceptance (run and show results):
- uvicorn app.main:app runs locally.
- pytest using httpx ASGITransport: initialize -> tools/list (shows ping) -> tools/call ping
  gives "pong"; POST /mcp without a slash returns 200 with no redirect; missing or invalid
  Authorization returns 401; /health returns 200.
- Repeat the same checks with curl against the local server.
Report with the status words (expect LOCALLY TESTED). Do not claim DEPLOYED.
Update docs/handoffs/HANDOFF-antigravity-1.md when done. Follow section 9 of the master prompt.
T-002: Codex #1, branch feat/engine-core
Runs in parallel with T-001 on its own files.
Goal: Pure, dependency-light engine modules with unit tests: conflict detection, alternative
slots, calendar lock. No FastAPI, no Google client, no real network.

Files you may edit or create: backend/app/services/{conflicts.py,slots.py,locks.py},
  backend/tests/unit/**
Files you must NOT edit: everything else.
Read first: docs/AGENT_INSTRUCTIONS.md (sections 4, 8).

conflicts.py: Interval(start, end) of AWARE datetimes (raise on naive or end<=start);
  overlaps(a, b) = a.start < b.end and b.start < a.end; busy_from_events(events, calendar_tz)
  that drops status=="cancelled", converts timed events to aware instants, and converts all-day
  events to [00:00 start.date, 00:00 end.date) in calendar_tz; find_conflicts(candidate,
  busy, exclude_event_id=None) returning the conflicting events.
slots.py: suggest(candidate, busy, calendar_tz, now, work_start, work_end, grid_minutes=30,
  max_results=3) per the master prompt (same duration, same day, on grid, inside working hours,
  not before now, ranked by closeness then earlier, excludes the requested slot);
  insufficient_slots flag; next_day_alternatives search over the next 7 days.
locks.py: acquire(coll, key, lease_s, now_fn), extend(coll, key, owner, lease_s, now_fn),
  release(coll, key, owner) exactly as specified in section 4 of the master prompt. now_fn is
  injected. The collection is passed in (no global client).

Tests: the full list in master prompt section 8. Lock logic on mongomock; mark an additional
  test module backend/tests/integration/test_locks_atlas.py that runs only when
  MONGODB_TEST_URI is set (real Atlas test database).
Acceptance: pytest -q passes; report coverage for the three modules; list any mongomock
  behaviour you could not trust. Status words as in the master prompt.
13. Handoff note for the next AI (copy-paste block)
You are continuing the "Shared Calendar + Conflict Detection + Claude MCP" assessment project.
You are NOT starting a new project. Authority: the assessment PDF, then the owner's brief, then
the Engineering Specification v3.0 (a Claude Doc; export it as Markdown). Read the full spec,
especially sections 0, 3, 4 and 7. Then read section 14 (risks) and section 15 (open questions).
State of work: planning only. Nothing is implemented, tested or deployed. The spec is WRITTEN.
Nothing is committed to a repo yet; T-000 (repo bootstrap) is the first action.
Do not change the frozen stack. Do not begin application code until T-000 is done and the owner
assigns you a task card. Follow the usage rule: 60/70/75/80 percent, never invent a percentage.
If you cannot read the spec, ask the owner to paste it. Do not reconstruct it from memory.
14. Risks and fallbacks
ID
Risk
Fallback that still meets the PDF
R-01
Schedule: 48 elapsed hours with no sleep is not realistic. If the clock is already running, roughly 7 hours of sleep leaves about 41 hours, so the tail (testing, report, video) shrinks from 16 hours to about 9.
Record T0 now. Put the sleep block after G4. Cut P5 and P6 first (security pass depth, extra tests), never the AT-02 to AT-07 set, the three voice operations, or any mandatory deliverable. Keep a 2-hour submission buffer.
R-02
MCP mount fails on Vercel (lifespan, host header, redirect, header access)
Two time-boxed fix attempts, 90 minutes maximum, then deploy mcp_server/ as a separate project (or a container on Railway or Cloud Run) with BACKEND_BASE_URL pointing at the API. The backend and contract do not change.
R-03
Vercel rewrite drops Set-Cookie or the 302
Cross-site cookie mode (SameSite=None; Secure, CORS for the exact frontend origin), owner approval required. Record the demo in a browser that accepts third-party cookies (not Safari).
R-04
Vercel Deployment Protection returns a login page to claude.ai
Turn protection off for the production domain, verify with unauthenticated curl at G1a.
R-05
Request time exceeds the Vercel function limit (lock wait up to 5 s plus a 15 s lease)
Set maxDuration in the backend project config [verify the Hobby limit]. Reduce the retry window if needed.
R-06
claude.ai connector or Skill upload unavailable on an account
Claude Desktop with a local stdio MCP server in claude_desktop_config.json. The SKILL.md workflow is also embedded in the MCP server instructions, so behaviour does not depend on Skill upload.
R-07
Voice mode does not expose connectors
OS dictation (macOS Dictation or Windows Voice Typing) into the chat box. The PDF allows it.
R-08
Refresh tokens expire after about 7 days in Testing mode
Both users sign in again the day before recording. Run check_tokens.py before dry run and recording. Stay in Testing mode.
R-09
Cold start visible in the demo
External free pinger on /health every 5 minutes, plus a manual warm-up before recording.
R-10
Bob's calendar list lacks the shared calendar, so calendarList.get fails
Bob accepts the share (T-003 step 6). If it persists, insert the calendar into his list through the API at first login.
R-11
__Host-session cookie behaves differently on http://localhost (Safari rejects Secure cookies there)
Use SESSION_COOKIE_NAME=session in local .env only [verify]. Develop in Chrome.
R-12
AI-generated code has timezone or boundary bugs
The unit test list in master prompt section 8, plus the AT-05 and AT-06 cases. Ban datetime.now() without a timezone.
R-13
A tool gets stuck in a loop
Two-attempt rule, then the Error Report goes to ChatGPT or Antigravity #3.
R-14
Claude chat usage runs low on the Alice or Bob accounts
They are reserved from the start. If low, use Claude Desktop with the other key.
R-15
Behind at a gate
Cut in this order: extra alternatives beyond 2, user-color polish, Day view polish (keep Week), suggest_slots as a separate tool. Never cut: conflict detection, the 409 contract, all three voice operations, two-user verification, any mandatory deliverable.
Known limits to state in the README: edits made directly in Google's UI bypass the lock and show updated_by: unknown. Free/Busy transparency is ignored. The app creates timed events only. Reviewers who are not test users cannot sign in. Refresh tokens last about 7 days in Testing mode.
15. Open questions for the owner
1.  T0 and deadline. Has the 48-hour clock started? What is the timestamp? (Needed for section 0 and R-01.)
2.  D-07. Confirm: transparency ignored, all-day events not editable by the app, delete allowed.
3.  C-1 to C-8. Confirm each, or reject any.
4.  Tool quotas. What are the real limits of Antigravity, Codex and ChatGPT? The allocation assumes small tasks and no tool being unlimited.
5.  Vercel project names. Which two names? They go into the redirect URI and vercel.json.
6.  Who is Alice and who is Bob (which Gmail account owns the calendar)?
7.  Git host and visibility. Public GitHub is assumed from the PDF.
Not verified by anyone yet: the exact Vercel Python entrypoint and function limits; whether Set-Cookie passes the Vercel rewrite; whether FastMCP tools can read the incoming Authorization header in stateless mode; whether claude.ai voice mode lists custom connectors; whether Skill upload exists on your Claude plans; the exact current Testing-mode token lifetime.