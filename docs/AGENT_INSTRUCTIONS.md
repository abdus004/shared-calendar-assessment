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
