# Architecture (`ARCHITECTURE.md`)

> **Status:** `WRITTEN` (from `ENGINEERING_SPEC_V3.md` Sections 1, 2, 5, and 6). Nothing in the application layer is implemented yet.

## 1. Frozen Technology Stack

| Concern | Decision |
| --- | --- |
| Backend | Python 3.12, FastAPI, `pydantic` v2 + `pydantic-settings`, `pymongo` (sync), `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `cryptography` (Fernet), `httpx`, `tzdata`. No PyJWT (opaque server-side sessions). |
| Database | MongoDB Atlas M0 (PDF requires Firestore or Atlas) |
| Calendar | Google Calendar API v3, scopes `calendar.events`, `calendar.readonly` (from the PDF) plus `openid`, `email`, `profile` for identity |
| MCP | Official Python `mcp` SDK, `FastMCP`, `stateless_http=True`, `json_response=True`, `streamable_http_path="/"`, mounted at `/mcp` inside the backend app |
| Frontend | Vite + React 18 + TypeScript, Tailwind, FullCalendar (`@fullcalendar/react`, `timegrid`, `interaction`), SWR, `luxon`, `vitest` |
| Hosting | Two Vercel projects from one monorepo: `frontend` (static + `/api/*` rewrite to backend) and `backend` (FastAPI + MCP). A separate MCP deployment exists only as a fallback (section 14). |
| AI host | `claude.ai` custom connector (remote Streamable HTTP) with a fixed request-header bearer key per user. Claude Desktop with local stdio is the backup. |
| Tests | `pytest`, `pytest-cov`, `mongomock` (plus real-Atlas integration tests for locks), `vitest` |

### Environment Variables

- **Backend env var names (values never in Git):** `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `CALENDAR_TZ` (default `Asia/Kolkata`), `ALLOWED_EMAILS`, `SESSION_TTL_HOURS` (`24`), `SESSION_COOKIE_NAME`, `MCP_ALLOWED_HOSTS`, `WORKDAY_START` (`09:00`), `WORKDAY_END` (`18:00`), `SLOT_GRID_MINUTES` (`30`), `LOCK_LEASE_SECONDS` (`15`), optional `BACKEND_BASE_URL`.
- **Frontend:** no secrets. The backend URL is a public value hardcoded in `frontend/vercel.json` (Vercel rewrites do not read env vars).

## 2. Final Architecture

```text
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
```

### Component Ownership

| Component | Owns |
| --- | --- |
| React SPA | Rendering, forms, conflict banner, polling. Never calls Google or Mongo. No AI or chat UI of any kind. |
| FastAPI backend | OAuth, sessions, MCP-key auth, validation, conflict engine, slot engine, locking, Google calls, Mongo writes. All business logic. |
| MCP server | Thin tool wrappers that call the backend's own routes. No logic, no secrets of its own. |
| Claude + `SKILL.md` | Turning speech into structured tool calls, presenting conflicts and alternatives, confirming before touching someone else's event. |
| Google Calendar | Source of truth for events. |
| MongoDB | `users`, `sessions`, `oauth_states`, `mcp_credentials`, `mcp_audit`, `event_meta`, `conflict_logs`, `locks`. |

### Core Flows

- **Web sign-in:** `GET /api/auth/google/login` redirects to Google with PKCE, a server-stored single-use state (10 min), `access_type=offline`, `prompt=consent`. Google redirects to `https://<frontend>.vercel.app/api/auth/google/callback`, which the frontend proxies to the backend. The backend verifies state and PKCE, exchanges the code, enforces the email allow-list, reads `calendarList` `accessRole` (writes refused for `reader` and `freeBusyReader`), upserts the user with a Fernet-encrypted refresh token, creates a session row, and replies `Set-Cookie: __Host-session` plus a 302 to `/`. The cookie is `HttpOnly; Secure; SameSite=Lax; Path=/` with no `Domain`. Its value is an opaque random id, and only its SHA-256 is stored in Mongo (24 h absolute expiry, revoked on logout). No token ever appears in a URL.
- **CSRF and CORS:** Non-GET requests require `Origin == FRONTEND_ORIGIN`. Production browser traffic is same-origin through the proxy, so no CORS middleware is installed. Locally the Vite dev proxy forwards `/api` to `localhost:8000`.
- **MCP request:** Claude calls `/mcp` with the bearer key. Middleware resolves the key to exactly one user. The tool calls the real `/events` route in-process with the same header. The route re-validates the key and uses that user's Google token.
- **Create or edit (any allow-listed writer, any event):** Authenticate, validate, normalize to timezone-aware instants, acquire the calendar lock, fetch the window (paginated, `singleEvents=true`), drop cancelled events, build busy intervals, strict overlap check (`PATCH` excludes the event's own id), fencing check, then either 409 (conflict log, alternatives) or Google write with `sendUpdates=none` and `extendedProperties.private` plus `event_meta`, and release the lock in `finally`. Delete: authenticate, Google delete with the user's token, record `deleted_by` and `deleted_at`.
- **Token handling:** Access token (about 1 h): use the cached one if more than 60 s remain, otherwise refresh. Refresh token: in Testing mode it expires after about 7 days. On `invalid_grant` set `needs_reauth`, clear tokens, return `401 reauth_required`. Store `refresh_issued_at` and `refresh_expires_at`. Every login issues a fresh refresh token.

## 3. API Contract (Freezes at G2)

| Route | Notes |
| --- | --- |
| `GET /events?start&end` | Paginated Google fetch. Each event: `id`, `title`, `description`, `start`, `end` (ISO with offset), `time_zone`, `all_day`, `status`, `created_by`, `updated_by`, `is_mine`. |
| `POST /events`, `PATCH /events/{id}`, `DELETE /events/{id}` | Flow above. `PATCH` on an all-day event: `422 all_day_not_editable`. `DELETE` allowed. |
| `GET /slots/suggest?date&duration_minutes[&around]` | New in v3. Backs the `suggest_slots` tool. Returns `alternatives`, `insufficient_slots`, `next_day_alternatives?`, `working_hours`. |
| `GET /me`, `GET /users` | `/me` includes `access_role` and refresh-token hours remaining. |
| `GET /health`, `/auth/google/login`, `/auth/google/callback`, `POST /auth/logout` | Health & auth routes. |
| `/mcp` | MCP keys only. Session cookies are rejected here, and MCP keys are rejected on `/auth/*`. |

- **409 body:** `{error:"conflict", message, conflicts:[{event_id,title,owner_name,owner_email,start,end,all_day,date_range?}], alternatives:[{start,end}], insufficient_slots, next_day_alternatives?, working_hours:{start,end,time_zone}}`.
- **Other codes:** `401` (`reauth_required` when refresh fails), `403 forbidden` (Google 403 mapped through), `404`, `422` (validation, `all_day_not_editable`), `502` Google failure, `503 calendar_busy` with `Retry-After`.
- **MCP tools:** `get_current_time`, `list_events`, `create_event`, `update_event`, `delete_event`, `suggest_slots`, `whoami`. None takes a `user` or `email` parameter.

## 4. AI Tool Allocation and File Ownership

| Tool | Role | Only this tool edits |
| --- | --- | --- |
| Antigravity #1 | Backend main | `backend/app/**` except the engine files, `backend/scripts/`, `backend/requirements.txt`. Owns `main.py` (lifespan and the `/mcp` mount) and `mcp_server/` until G2. |
| Codex #1 | Engine, tests | `services/conflicts.py`, `services/slots.py`, `services/locks.py`, `backend/tests/**`, `scripts/smoke_test.py`, `scripts/race_test.py` |
| Codex #2 | MCP and skill (from G2) | `backend/app/mcp_server/`, `skill/` |
| Antigravity #2 | Frontend (from H3:30) | `frontend/**` |
| Antigravity #3 | Reserve, security review | `scripts/check_*.sh`, otherwise nothing until reassigned |
| ChatGPT | Independent reviewer at G1 and G2, second opinion after two failed fixes | no code by default |
| Claude chat #1 | Drafting | `README.md`, `docs/REPORT.md`, `docs/ACCEPTANCE_TESTS.md`, `docs/TEMPLATES.md` |
| Claude chats #2 and #3 | Reserved as the Alice and Bob `claude.ai` accounts. Do not spend them on development. | nothing |
| Owner (integration owner) | Merges to `main`, `docs/HANDOFF.md`, `docs/TASK_BOARD.md` | `docs/HANDOFF.md`, `docs/TASK_BOARD.md` |

Shared files (`DECISIONS.md`, `ERROR_LOG.md`) are append-only with unique entry ids. `main.py` is the only code seam, and only Antigravity #1 edits it. Each tool works on its own branch `feat/<area>-<name>`.

## 5. Repository Structure (Section 6)

```text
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
```
