# Agent Handoff — Antigravity Account 1 (`HANDOFF-antigravity-1.md`)

> Templates `T2` and `T5` from [`docs/TEMPLATES.md`](../TEMPLATES.md).

## T2. TASK COMPLETION REPORT (`T-001`)

- **ID:** `T-001` | **Tool:** Antigravity Account 1 | **Branch:** `feat/backend-mcp-skeleton`
- **Status:** `LOCALLY TESTED` (NOT `DEPLOYED`; do not claim `DEPLOYED` until `T-004`)
- **Files created:**
  - `backend/app/config.py`
  - `backend/app/main.py`
  - `backend/app/mcp_server/asgi.py`
  - `backend/app/mcp_server/server.py`
  - `backend/app/mcp_server/tools.py`
  - `backend/tests/integration/test_mcp_mount.py`
- **Files modified:**
  - `backend/requirements.txt`
  - `backend/.env.example`
  - `docs/DECISIONS.md` (`S-01`, `D-12`)
  - `docs/handoffs/HANDOFF-antigravity-1.md`
- **Tests run (command -> result):**
  - `Set-Location backend; .\.venv\Scripts\python.exe -m pytest -v tests/integration/test_mcp_mount.py` -> `4 passed, 0 failed, 0 skipped` in `0.99s` (with `httpx.ASGITransport`: `test_health_endpoint`, `test_mcp_requires_temp_bearer_format`, `test_mcp_initialize_list_and_ping_without_redirect`, `test_mcp_allowed_hosts_configuration`).
  - `uvicorn app.main:app --host 127.0.0.1 --port 8000` + `curl.exe` -> `GET /health` `200` (`{"status":"ok"}`); `POST /mcp` (no trailing slash, missing/invalid auth) `401`; `POST /mcp` (`initialize`, `tools/list`, `tools/call ping`) `200` with `REDIRECTS:0`, `ping` listed, and `"pong"` returned.
- **Decisions made (ids):** `S-01` (temporary format-only `/mcp` bearer auth middleware), `D-12` (`mcp==1.30.0` pin to retain `FastMCP`).
- **Known gaps:** Temporary `/mcp` auth is format-only (`Bearer mcp_<non-empty>`), no MongoDB or Google Calendar integration yet, not yet deployed to Vercel (`T-004` / `G1a`).
- **Next action:** Wait for owner authorization and `T-003` cloud setup completion, then proceed to `T-004` (deploy skeleton to Vercel and run the mount suite against the deployed URL).

## T5. AGENT HANDOFF

- **Overall status:** `T-000` (`DONE`) and `T-001` (`LOCALLY TESTED`) completed on branch `feat/backend-mcp-skeleton`. No Google or MongoDB code implemented yet.
- **Branch + latest commit:** `feat/backend-mcp-skeleton` (see `git log -1` after `T-001` commit/push).
- **Tasks completed:**
  - `T-000`: Repository bootstrap and docs skeleton (`main`, `2981481`).
  - `T-001`: Local FastAPI app serving `GET /health` and stateless Streamable HTTP `/mcp` with `ping` tool, ASGI `/mcp` -> `/mcp/` path normalizer (no redirect), temporary bearer format middleware (`S-01`), configurable `MCP_ALLOWED_HOSTS` transport security, pinned dependencies in `backend/requirements.txt`, and `pytest` + `uvicorn`/`curl` verification.
- **Files created / modified:**
  - `backend/requirements.txt`: Pinned exact cross-platform versions (`fastapi==0.165.0`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `mcp==1.30.0`, `httpx==0.29.0`, `pytest==9.2.0`).
  - `backend/.env.example`: Documented Section 1 env var names and local non-secret defaults (`CALENDAR_TZ=Asia/Kolkata`, `MCP_ALLOWED_HOSTS=*`, etc.).
  - `backend/app/config.py`: `Settings` (`pydantic-settings`) parsing `MCP_ALLOWED_HOSTS` (default `*` -> permissive locally; comma-separated hosts -> DNS-rebinding allow-list).
  - `backend/app/mcp_server/tools.py`: Registers `ping() -> str` returning `"pong"`.
  - `backend/app/mcp_server/server.py`: Configures `FastMCP(name="shared-calendar", stateless_http=True, json_response=True, streamable_http_path="/", transport_security=...)`.
  - `backend/app/mcp_server/asgi.py`: `McpPathNormalizerMiddleware` (rewrites `/mcp` -> `/mcp/` without redirect) and `TempMcpBearerAuthMiddleware` (temporary format-only check `Bearer mcp_<non-empty>`, returning `401` otherwise).
  - `backend/app/main.py`: `create_app()` and module-level `app = FastAPI(...)` entering `mcp_server.session_manager.run()` in `lifespan`, exposing `GET /health`, and mounting `mcp.streamable_http_app()` at `/mcp`. Confirmed against Vercel's FastAPI docs that `app/main.py` exporting `app` alongside `backend/requirements.txt` is a supported zero-config Vercel FastAPI entrypoint.
  - `backend/tests/integration/test_mcp_mount.py`: 4 integration tests using `httpx.ASGITransport`.
  - `docs/DECISIONS.md`: Appended `S-01` and `D-12`.
- **Decisions (ids):** `D-01`–`D-11`, `C-1`–`C-8` (from spec), `S-01`, `D-12`.
- **Architecture notes:**
  - `mcp>=2.0` (`2.3.0`) removed `mcp.server.fastmcp.FastMCP` in favor of `MCPServer`; pinned `mcp==1.30.0` (`<2`) so `FastMCP(stateless_http=True, json_response=True, streamable_http_path="/")` and `mcp.session_manager.run()` match `ENGINEERING_SPEC_V3.md`.
  - `StreamableHTTPSessionManager.run()` can only be entered once per `FastMCP` instance (`_has_started` guard); tests requiring separate lifespans instantiate fresh apps via `create_app(Settings(...))`.
  - Middleware order in `main.py` (`add_middleware` is LIFO): `McpPathNormalizerMiddleware` runs outermost before `TempMcpBearerAuthMiddleware`.
- **Working features (with status word):**
  - `GET /health` (`LOCALLY TESTED`)
  - Stateless Streamable HTTP `/mcp` mount with `ping` tool, zero-redirect `/mcp` normalizer, configurable `MCP_ALLOWED_HOSTS` (`421` enforcement when restricted), and temporary `401` bearer format check (`LOCALLY TESTED`)
- **Incomplete features / Remaining limitations:**
  - `TempMcpBearerAuthMiddleware` (`S-01`) only checks `"Bearer mcp_<non-empty>"` format — must be replaced at `G1` (`T-005`) with MongoDB HMAC-SHA256 `mcp_credentials` verification and `mcp_audit` logging.
  - Local `MCP_ALLOWED_HOSTS` defaults to `*` (`enable_dns_rebinding_protection=False`); production Vercel deployment (`T-004`) must set `MCP_ALLOWED_HOSTS` to the backend domain.
  - Not deployed yet (`T-004` depends on `T-003` cloud setup). No Google OAuth, Calendar API, or MongoDB integration yet (`T-005`, `T-006`, `T-009`).
  - Windows environment note: Python `asyncio.run()` (`ProactorEventLoop._make_self_pipe` -> `_fallback_socketpair`) hangs inside the Windows standard sandbox because loopback `127.0.0.1` socket `connect`/`accept` is blocked; `pytest` and `uvicorn` must run outside the sandbox on Windows.
- **Bugs / errors, fixes attempted, fixes verified:**
  - Investigated initial `pytest` hang in `test_health_endpoint` via `faulthandler.dump_traceback_later(5)`; isolated to Windows sandbox blocking `ProactorEventLoop` self-pipe `accept()`, plus fixed `test_mcp_mount.py` to use `create_app(Settings())` per test so `StreamableHTTPSessionManager.run()` is not entered twice on the same singleton.
- **Tests run and results:**
  - `Set-Location backend; .\.venv\Scripts\python.exe -m pytest -v tests/integration/test_mcp_mount.py` -> `4 passed, 0 failed, 0 skipped` (`0.99s`).
  - Local `uvicorn app.main:app` + `curl.exe` -> all 6 HTTP checks (`GET /health` 200, missing auth 401, invalid auth 401, `initialize` 200, `tools/list` 200, `tools/call ping` 200 `"pong"`) passed with `REDIRECTS:0`.
- **Env var names / dependencies needed (names only):**
  - Currently active in `T-001`: `MCP_ALLOWED_HOSTS`, `CALENDAR_TZ`.
  - Needed in later tasks (`T-003`+): `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `ALLOWED_EMAILS`, `SESSION_TTL_HOURS`, `SESSION_COOKIE_NAME`, `WORKDAY_START`, `WORKDAY_END`, `SLOT_GRID_MINUTES`, `LOCK_LEASE_SECONDS`, optional `BACKEND_BASE_URL`.
- **Unresolved questions:**
  - Same Section 15 items (`T0`, `D-07`, `C-1`–`C-8`, Vercel project names, Alice/Bob accounts, real tool quotas).
- **Risks / known limits:**
  - Usage meter is not directly exposed in this session; no usage percentage is fabricated.
- **EXACT NEXT ACTION (one sentence):** Wait for owner authorization and `T-003` cloud setup (Vercel backend project + `MCP_ALLOWED_HOSTS`), then execute `T-004` on `feat/backend-mcp-skeleton` to deploy the skeleton and verify `/health` and `/mcp` on the live Vercel URL.
- **Commands to continue:**
  ```bash
  git checkout feat/backend-mcp-skeleton
  git pull origin feat/backend-mcp-skeleton
  cd backend && .\.venv\Scripts\python.exe -m pytest -v tests/integration/test_mcp_mount.py
  ```
- **First step for the next tool:** Read `docs/AGENT_INSTRUCTIONS.md`, `docs/handoffs/HANDOFF-antigravity-1.md`, `docs/TASK_BOARD.md`, and inspect `git status` and `git log -10` before editing any file.
