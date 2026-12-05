# T-005 Database-backed MCP Authentication — 2026-12-03

## Overall status

`IMPLEMENTED` and `LOCALLY TESTED` on `feat/mcp-db-auth`. No commit, push, deployment, or live verification was made, per owner instruction. Current HEAD remains `935e4a1985028b4a7a58b5a0b57777a28e782d66`.

## Completed

- Replaced the `/mcp` format-only bearer middleware with per-request key lookup, HMAC-SHA256 verification using `MCP_KEY_PEPPER`, expiry/revocation checks, and user/allow-list/disabled/Google-subject binding checks.
- Added lazy, timezone-aware MongoDB access. No connection occurs at import; missing `MONGODB_URI`, `MONGODB_DB`, or pepper fails closed (503 for MCP auth when configuration/database is unavailable).
- Added 32-byte CSPRNG key issuance in the approved `mcp_<key_id>_<secret>` format, unique key IDs, 30-day expiry, one-time CLI plaintext output, and a revocation CLI. Mongo stores only the HMAC digest.
- Added request-scoped identity, `whoami`, audit records containing key ID/user/tool/time (not credentials or MCP payloads), and tests for bearer/session separation and identity spoofing.
- Added `S-02` in `docs/DECISIONS.md`; `MCP_KEY_PEPPER`, `MONGODB_URI`, and `MONGODB_DB` were already listed in `backend/.env.example`, so it was not changed.

## Files created or modified

- Modified: `backend/app/config.py`, `backend/app/main.py`, `backend/app/mcp_server/asgi.py`, `backend/app/mcp_server/tools.py`, `backend/tests/integration/test_mcp_mount.py`, `backend/tests/integration/test_mcp_mount_live.py`, `docs/DECISIONS.md`, this handoff.
- Created: `backend/app/db.py`, `backend/app/security/__init__.py`, `backend/app/security/crypto.py`, `backend/app/security/mcp_keys.py`, `backend/scripts/issue_mcp_key.py`, `backend/scripts/revoke_mcp_key.py`, `backend/tests/unit/test_mcp_keys.py`.
- `backend/.gitignore` was pre-existing untracked and was not opened for editing, staged, or modified.
- No actual secret values were printed, copied into the repository, or included in this handoff. The actual `backend/.env` file was not edited.

## Tests

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Final command: `.\.venv\Scripts\python.exe -m pytest -q -rs`. Result: **50 passed, 2 skipped**. Skips are the real-Atlas lock test (requires `MONGODB_TEST_URI`) and deployed MCP live test (requires locally supplied `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN`). All ordinary database tests use mongomock. Atlas was not contacted. The focused auth/mount command previously passed: `22 passed` before the final audit-label test was added.

`git diff --check` passed. A sandboxed ASGI test attempt stalled creating Windows asyncio's local socket pair; rerunning the focused integration suite with local execution permission passed. The full suite was run with that permission and passed.

## Authentication flow and limits

- Only `Authorization: Bearer mcp_<16-lowercase-hex-id>_<43-url-safe-chars>` reaches Mongo lookup. The complete token is HMACed with the server pepper and compared with `hmac.compare_digest`; unknown IDs use a dummy hash comparison.
- Authentication rechecks expiry, revocation, current user record, allow-list, disabled flag, current email binding, and `google_sub` for each request; `last_used_at` is updated conditionally. There is no identity cache. Identity is passed from that credential into request-scoped state and used by `whoami`; client identity headers/parameters are ignored.
- Credential fields follow D-10. Issuance finds exactly one case-insensitive `users.email` record and requires nonempty `google_sub`, not-disabled state, and an allow-listed email. This repository has no user model or Google OAuth/session routes yet. T-006 must create users only after Google verification and retain the fields `_id`, `email`, `google_sub`, and optional `disabled` used here.
- Browser cookies alone fail `/mcp` with 401. The MCP middleware matches only `/mcp` and descendants. There are currently no `/auth/*` routes, so browser-route bearer rejection could only be scope-tested (auth-like paths bypass MCP middleware); T-006 must keep browser routes session-only.
- No Atlas integration or live MCP test was run. The deployed Vercel backend still uses its previously deployed code until a reviewed deployment; this branch is not deployed.

## Issuance and revocation

From `backend/`, after T-006 has created an allow-listed Google-authenticated user and server environment variables are configured:

```powershell
python scripts/issue_mcp_key.py alice@example.com --label claude-alice
python scripts/revoke_mcp_key.py <key_id>
```

The issue command prints the complete key once. Store it securely at the terminal; the repository and audit store never persist it. Revocation sets `revoked_at` and is checked on each following request.

## Branch and next action

- Branch: `feat/mcp-db-auth`; HEAD `935e4a1985028b4a7a58b5a0b57777a28e782d66`, same as its current local base before these uncommitted edits.
- No commit/push was performed because review is required first. No Vercel configuration or deployment was changed.
- Worktree includes only the listed T-005 edits plus the pre-existing untracked `backend/.gitignore`.
- Exact next action: review this diff and the user-schema assumptions; then decide whether to approve a commit. Do not start T-006 or deploy from this branch.

---

# T-004 Live MCP Verification Addendum — 2026-12-03

This addendum supersedes the earlier T-004 deployment status below where it says no Vercel project, deployment, or live URL test was available.

## Current verification

- Live backend URL: `https://shared-calendar-backend-ten.vercel.app`.
- Current deployment: `dpl_8fUHs3vMmYFB1aJArFefo2tshAp5`, production alias `shared-calendar-backend-ten.vercel.app`; read-only Vercel metadata identifies `feat/backend-deploy` at `6dfd114db0b80e35c00ed6a24d6b23c86c027799`. Inspection reports the FastAPI framework, a Python 3.12 lambda output, and the `ten.vercel.app` alias on this deployment.
- Ran the repository's existing live test from `backend/` with `MCP_TEST_BASE_URL` scoped to the pytest process only:

  ```powershell
  $env:MCP_TEST_BASE_URL = 'https://shared-calendar-backend-ten.vercel.app'
  try { .\.venv\Scripts\python.exe -m pytest -q tests\integration\test_mcp_mount_live.py }
  finally { Remove-Item Env:\MCP_TEST_BASE_URL -ErrorAction SilentlyContinue }
  ```

- Result after confirming the current deployment: **1 passed** (2.78s). This verified live `/health`, missing and invalid bearer responses (401), MCP `initialize`, `tools/list` including `ping`, and `tools/call` for `ping` returning `pong`. The test disables redirects; its successful MCP requests show that this hostname did not trigger a Vercel protection redirect and passed the server's host validation.
- The test bearer literal `mcp_test_key_12345` is a public dummy-format string already present in repository tests. The deployed middleware only validates the `Bearer mcp_<non-empty, whitespace-free suffix>` format. It does **not** compare the token against a configured secret or user credential. Thus the test did not create/use a real credential, but this middleware is not production authentication: anyone can submit any string matching that format. Do not represent G1a format checking as secure authentication. Real key validation remains outside this verification and must be handled by its assigned task; do not start T-005/T-006 here.
- No application code, Vercel settings, deployment, central `docs/HANDOFF.md`, or task board was changed. The pre-existing untracked `backend/.gitignore` was preserved.

## Next handoff action

Carry this live verification result into the final T-004 report. Do not claim production bearer authentication is complete. Do not merge branches or begin T-005/T-006.

---

# T-004 Takeover Handoff — 2026-12-03

## Overall status

`LOCALLY TESTED` for the backend suite. T-004 is partially complete; it is not `DEPLOYED` or `INTEGRATION TESTED` because T-003 Vercel setup is not done. The owner confirmed T-003 is incomplete. No deployment or live URL test is claimed.

## Completed

- Confirmed remote `feat/backend-mcp-skeleton` at `4813e29bd764ed2b717cc170d5f21bcb92113251`.
- Confirmed remote `feat/backend-deploy` was absent. An existing local branch was already at the exact latest skeleton commit; published it to `origin/feat/backend-deploy` without overwriting existing remote work.
- Rechecked current remote and local `feat/backend-deploy`: both are at `62984ef5ee15d6fa1f148403d243d43788fe4224`; the worktree is clean.
- Read the engineering instructions, spec, assessment acceptance checklist, task board, project status, decisions, architecture and existing handoffs.
- Verified `backend/app/main.py` exports `app`, with `backend/requirements.txt` at the root of the intended Vercel project root. Current [Vercel FastAPI guidance](https://vercel.com/kb/guide/ship-a-fastapi-app-on-vercel) recognizes `app/main.py`; no `vercel.json` or entrypoint change is needed.
- Ran the full local backend suite: 31 passed, 2 skipped (Atlas lock test and the opt-in live mount test).
- Added an opt-in live deployment test for `/health`, `/mcp` auth, no redirect, `tools/list`, and `ping`.
- Verified `backend/.env` is ignored and untracked. Production host protection is not yet safe to deploy: the local `MCP_ALLOWED_HOSTS` setting remains `*`.

## Partial and uncompleted

- T-003 is `READY`, not complete. The machine has no Vercel CLI auth file, no backend `.vercel` project link, and no Vercel CLI. The configured `FRONTEND_ORIGIN` is not a Vercel production origin. No backend project domain is available.
- The user confirmed that Vercel project setup is not complete. No Vercel account/project screen was accessed.
- Vercel's import default showing `main` is consistent with its documented default Production Branch selection; it does not show that `feat/backend-deploy` is missing. Other branches can be targeted as a branch deployment ([Git deployment docs](https://vercel.com/docs/git)). A safe next route is to create/link the project without deploying, configure it, then deploy from the verified local feature branch via CLI.
- Local `.env` keys for the eventual backend configuration are present except optional `BACKEND_BASE_URL`; values were not read into output or copied. The current skeleton consumes `CALENDAR_TZ` and `MCP_ALLOWED_HOSTS`; the MongoDB, OAuth, session, and slot values are for later code paths and are not currently read by this skeleton. `FRONTEND_ORIGIN` is not a production Vercel origin yet and must be updated after the frontend domain exists.
- GitHub has no deployment status for the skeleton commit.
- No Vercel deployment, production environment setup, disabled-protection check, cold-start check, or Claude connector test was possible.
- The live test skipped because `MCP_TEST_BASE_URL` is unset. Atlas, Google, or OAuth setup was not attempted; these belong to T-003/T-005/T-006 or later tasks.
- Do not implement T-005 or T-006 while continuing T-004.

## Files created or modified for T-004

- Created `backend/tests/integration/test_mcp_mount_live.py`.
- Updated this handoff with the T-004 checkpoint; the earlier T-002 handoff remains below.
- No T-001 application files or env values were modified.

## Tests and security checks

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: **31 passed, 2 skipped**. One skipped test requires `MONGODB_TEST_URI`; the live mount test requires `MCP_TEST_BASE_URL` set to the deployed backend HTTPS origin. Coverage is not applicable to this deployment-only check.

Security preflight: `backend/.env` is git-ignored and untracked; production must replace wildcard `MCP_ALLOWED_HOSTS` with the deployed backend domain before deploy. The temporary `/mcp` middleware is intentionally format-only scaffolding (`S-01`) for G1a and must not be mistaken for real key authentication; real key auth is T-005.

## Branch and commits

- Branch: `feat/backend-deploy`
- Starting/latest skeleton commit: `4813e29bd764ed2b717cc170d5f21bcb92113251`
- Remote branch created and pushed: `origin/feat/backend-deploy`, based on that exact commit.
- T-004 live-test checkpoint commit: `b33c9ed` (`test(deploy): add live MCP mount verification`).
- Latest verified branch commit before this handoff update: `62984ef5ee15d6fa1f148403d243d43788fe4224`.
- Push status: the T-004 checkpoint and this handoff update are on `origin/feat/backend-deploy`; the task report records the final HEAD.
- Do not merge this branch.

## Exact next steps

1. User installs/authenticates Vercel CLI (`npm install -g vercel`, `vercel login`) and creates project `shared-calendar-backend` without deploying (`vercel project create shared-calendar-backend`).
2. In Project Settings → Build and Deployment, set Root Directory to `backend`; find the assigned `.vercel.app` hostname in Settings → Domains. Vercel defaults Production Branch to `main` on Git projects; that is why `main` appears in the import flow, and it does not mean the feature branch is missing.
3. From `backend/`, link the project with `vercel link --project shared-calendar-backend`. Add `MCP_ALLOWED_HOSTS` as the exact assigned backend hostname (never `*`) and copy `CALENDAR_TZ` from local `.env` in the Vercel Production environment. Do not paste secrets in chat. Remaining local `.env` variables are not read by this T-001 skeleton; `FRONTEND_ORIGIN` and `OAUTH_REDIRECT_URI` must use the future frontend domain when later auth code is implemented.
4. Before deployment, recheck `git branch --show-current` and `git rev-parse HEAD`; deploy only from `feat/backend-deploy` after project root, domain, environment and deployment-protection settings are confirmed. Vercel's first deployment may be production, so do not run `vercel`/`vercel deploy` before these checks.
5. Set `MCP_TEST_BASE_URL=https://<backend-domain>` locally, run the command above, and record the live URL, deployed SHA, and full G1a results. Stop before T-005/T-006.

Usage meter: unavailable; no usage percentage is estimated.

# Agent Handoff — Codex Account 1

## Overall status

`LOCALLY TESTED` for T-002's engine unit tests. The real Atlas lock integration test is written but skipped because `MONGODB_TEST_URI` is unset. The full backend suite was attempted after installing the parallel T-001 dependencies, but it did not complete: the T-001 MCP mount integration suite stalled without producing a test result and was interrupted. No Atlas test or full-suite pass is claimed.

## Branch and commits

- Branch: `feat/engine-core`
- Starting commit: `298148144c2fd01a12efa4117a85c22c43094ffc`
- Implementation commit: `f61042b` (`feat(engine): add conflict slots and calendar locks`).
- Push: implementation and handoff commits are pushed to `origin/feat/engine-core`. The final task report gives the latest branch HEAD.

## Tasks completed

- Implemented aware half-open intervals, strict overlap, Google Calendar timed and all-day conversion, cancelled-event filtering, and conflict exclusion for edited events.
- Implemented same-day alternative suggestions and next-day search, preserving elapsed duration and using calendar-local work hours, grid alignment, injected `now`, free-slot checks, ranking, a three-slot maximum, and `insufficient_slots`.
- Implemented Mongo-compatible atomic lease acquisition, active owner-checked extension, and owner-checked release with UUID fencing owners.
- Added unit coverage for interval validation, UTC/IST and DST behavior, event conversion and boundaries, slot constraints and ranking, and lock lifecycle/fencing.
- Added an optional real Atlas test gated by `MONGODB_TEST_URI`.

## Files created or modified by this task

- `backend/app/services/conflicts.py`
- `backend/app/services/slots.py`
- `backend/app/services/locks.py`
- `backend/tests/unit/test_conflicts.py`
- `backend/tests/unit/test_slots.py`
- `backend/tests/unit/test_locks.py`
- `backend/tests/integration/test_locks_atlas.py`
- `docs/handoffs/HANDOFF-codex-1.md`

Other T-001 files appeared in the shared working tree during this task. They were not edited or staged by Codex Account 1.

## Tests and coverage

From `backend/`:

```powershell
python -m pytest -q tests/unit tests/integration/test_locks_atlas.py --cov=app.services.conflicts --cov=app.services.slots --cov=app.services.locks --cov-report=term-missing
```

Result: **27 passed, 1 skipped**. The skipped test is the Atlas test because `MONGODB_TEST_URI` is not configured.

Coverage: `conflicts.py` 91%, `slots.py` 88%, `locks.py` 85% (89% combined for these three modules).

`python -m compileall -q app/services tests/unit tests/integration/test_locks_atlas.py` and `git diff --check` completed successfully.

The broader `python -m pytest -q --cov=app.services.conflicts --cov=app.services.slots --cov=app.services.locks --cov-report=term-missing` attempt collected the suite after backend requirements were installed, but the unrelated T-001 MCP mount tests did not finish or emit a result. It was stopped; no full-suite pass is claimed.

## Mongomock and Atlas notes

- `mongomock.MongoClient()` defaults to naive datetime reads. Unit lock tests use `MongoClient(tz_aware=True)` so test reads match the engine's aware UTC contract.
- The Atlas test still needs to verify the unique-key upsert collision when a lease is active, reclaim exactly at expiry, BSON datetime comparison, and owner-fenced extension/release on a real database.
- The Atlas test uses a uniquely named collection in the `shared_calendar_lock_tests` database and drops it in `finally`.

## Dependencies and environment

T-002 uses the existing frozen stack. Test environment variables: `MONGODB_TEST_URI` (optional; required only for Atlas integration testing). No secrets or connection values are stored here.

## Known limits and unresolved items

- Atlas integration remains unverified.
- The whole backend pytest suite remains unverified due to the concurrent T-001 integration test stall.
- `acquire` returns the generated owner UUID on success and `None` when another unexpired lease holds the key. `extend` and `release` return booleans for matched/removed ownership.

## Exact next steps

1. Verify this worktree contains only the T-002 paths staged for this task; do not include T-001 changes.
2. Preserve the unrelated T-001 changes visible in the shared worktree.
3. Once an Atlas test URI is available, run `python -m pytest -q tests/integration/test_locks_atlas.py` from `backend/`.
4. Hand T-002's module interfaces to T-009 for backend wiring. Do not start T-004 or another task.

Usage meter: unavailable in this session; no percentage is estimated.

## T-005 Security Remediation — 2026-12-03

### Status

`IMPLEMENTED` and `LOCALLY TESTED` on `feat/mcp-db-auth`. Remediation remains uncommitted, unpushed, and undeployed per owner instruction. HEAD is `935e4a1985028b4a7a58b5a0b57777a28e782d66`.

### Review findings addressed

- Added `MCP_MAX_REQUEST_BODY_BYTES` (default 1 MiB) and a bounded ASGI body reader. It counts actual streamed bytes before extending its buffer, rejects over-limit bodies with 413, rejects malformed/duplicate/inconsistent Content-Length and Content-Length plus Transfer-Encoding, and caps zero-byte chunk count. Missing Content-Length is measured from the stream; misleading short lengths cannot bypass the cap.
- Added strict user schema checks: `disabled` must be a real boolean and exactly `False`; email and `google_sub` must be nonempty, trimmed strings for both key issuance and authentication.
- Google provenance is explicitly **pending T-006**. T-005 checks stored field shape and credential/current-user equality only. T-006 must populate `users.google_sub` solely after successful Google identity-token verification. No Google verification was invented here.
- Added credential-index initialization to application startup before MCP is served. It detects duplicate IDs, creates or verifies a unique `key_id` index (including the existing default index name), and fails startup closed on index errors. Issuance and revocation also verify the index. Revocation checks the exact match count before updating.
- Production host configuration now fails if `APP_ENV=production` or Vercel `VERCEL_ENV=production` and `MCP_ALLOWED_HOSTS` is missing, empty, comma-only, or wildcard. Local development defaults to localhost/testserver; `backend/.env.example` documents the local setting and 1 MiB cap. Production Vercel values were not inspected or verified.
- Duplicate Authorization headers are rejected with 400 before authentication. Missing Authorization remains 401.
- Kept the conditional `last_used_at` update on every authenticated request; Mongo write errors fail authentication closed. Tests cover a simulated write error and revocation winning before the conditional update.

### Files changed for remediation

- `backend/app/config.py`
- `backend/app/main.py`
- `backend/app/mcp_server/asgi.py`
- `backend/app/mcp_server/server.py`
- `backend/app/security/mcp_keys.py`
- `backend/.env.example`
- `backend/tests/unit/test_mcp_asgi_limits.py` (new)
- `backend/tests/unit/test_mcp_keys.py`
- `docs/DECISIONS.md` (append-only S-03)
- `docs/handoffs/HANDOFF-codex-1.md` (this checkpoint)

The pre-existing untracked `backend/.gitignore` was not modified. Central `docs/HANDOFF.md` and `docs/TASK_BOARD.md` were not modified. No secret or environment value was read into this report.

### Verification

From `backend/`, `.\.venv\Scripts\python.exe -m pytest -q -rs` returned **93 passed, 2 skipped**. Skips: `tests/integration/test_locks_atlas.py` because `MONGODB_TEST_URI` is not configured; `tests/integration/test_mcp_mount_live.py` because `MCP_TEST_BASE_URL` and a locally issued `MCP_TEST_BEARER_TOKEN` are not configured. All tests in this run were local; Mongo-backed unit tests use mongomock. Atlas and deployed MCP were not tested.

`.\.venv\Scripts\python.exe -m compileall -q app tests` passed. Repository `git diff --check` passed; Git emitted only existing line-ending conversion warnings.

### Remaining limitations and next action

1. T-006 must implement and test Google identity-token verification and guarantee only verified subjects are stored in `users.google_sub` before key issuance is eligible for production use.
2. Configure `APP_ENV=production` (or rely on Vercel's `VERCEL_ENV=production`) and the exact backend hostname in `MCP_ALLOWED_HOSTS`; production settings have not been inspected.
3. Run real Atlas coverage for unique-index startup/failure, concurrent credential update/revocation, and BSON datetime behavior when `MONGODB_TEST_URI` is available.
4. Owner reviews this uncommitted diff. Do not commit, push, merge, deploy, or start T-006 until directed.

## T-006 Startup Checkpoint — 2026-12-03

### Status

`PLANNED` only. No T-006 application code or tests have been changed. Implementation stopped at the repository's usage safeguard checkpoint after context/output truncation; no usage percentage is available, so none is estimated.

### Startup findings

- Repository and branch match the assignment: `shared-calendar-assessment`, `feat/google-oauth`.
- HEAD at checkpoint: `218fdc1df076292813cf841061709f7350cc429f` (`feat(auth): add database-backed MCP authentication`).
- The only initial worktree item was the pre-existing untracked `backend/.gitignore`; it was not modified.
- Startup instructions, assigned handoff, project status, decisions, task board, architecture, and T-005 implementation were inspected. The referenced `docs/ENGINEERING_SPEC_V3.md` path does not exist; relevant OAuth requirements were found in `docs/ARCHITECTURE.md` and `docs/AGENT_INSTRUCTIONS.md`.
- Existing T-005 code explicitly leaves Google subject provenance to T-006 and validates `google_sub` field shape/equality. Preserve those checks and establish the invariant by storing/updating it only from a successfully verified Google ID token.
- Current configuration does not yet expose OAuth settings as typed backend config. `.env.example` contains placeholders. The installed backend environment did not contain the `google` package, and `requirements.txt` did not list Google's verifier library; check approved dependency requirements before adding `google-auth`.
- No `.env` values were read or printed. No tests were run for T-006.

### Exact next steps

1. Resume T-006 only after the usage/context checkpoint permits implementation.
2. Recheck branch/status and inspect current code before editing; preserve untracked `backend/.gitignore`.
3. Add the approved Google verification dependency/configuration and implement OAuth state + PKCE, callback verification, allow-list enforcement, calendar role check, encrypted token persistence/refresh, opaque hashed sessions, and required routes without changing T-005 boundaries.
4. Add mocked tests for the assigned OAuth/session/refresh/CSRF cases; run backend suite, compileall, and diff checks as practical. Do not claim Google live or Atlas verification without actually running those integrations.
5. Update this handoff with exact changed files, test results, unresolved configuration, and Git state. Do not edit central `docs/HANDOFF.md` or `docs/TASK_BOARD.md`; do not commit, push, or deploy.

## T-006 Resume Checkpoint — 2026-12-03

### Status

`PLANNED`; implementation has not started. During the required resume inspection, combined documentation output was truncated by the tool. Per `docs/AGENT_INSTRUCTIONS.md` usage/context rule, this is the stop signal when no usage meter is available. I cannot see or estimate a usage percentage. No application code or tests were edited in this resume attempt.

### Verified state at stop

- Repository: `shared-calendar-assessment`.
- Branch: `feat/google-oauth`.
- HEAD: `218fdc1df076292813cf841061709f7350cc429f`.
- Worktree: modified `docs/handoffs/HANDOFF-codex-1.md` (checkpoint notes from prior stop); pre-existing untracked `backend/.gitignore`. Neither was reset or overwritten. No T-006 source/test additions were present in the inspected backend file list.
- The existing T-005 code remains in the HEAD commit. No tests were run during this resume attempt.

### Exact next action

Resume only when the usage/context safeguard permits. First finish reading the required documents in bounded outputs (especially `docs/AGENT_INSTRUCTIONS.md`, `docs/ARCHITECTURE.md`, and the T-006 task allocation/ownership in `docs/TASK_BOARD.md`), then inspect T-005/config and implement the assigned T-006 files without changing `backend/.gitignore` or central handoff/task board. Preserve the verified-subject invariant and run focused plus full backend tests. No commit, push, or deployment was performed.

## T-006 Implementation Safeguard Handoff — 2026-12-03

### Status

`WRITTEN`, not yet locally tested. Implementation stopped when pytest diagnostic output was truncated. Under `docs/AGENT_INSTRUCTIONS.md`, truncation is the 75% usage/context signal when no usage meter is available. Meter unavailable; percentage not estimated. No commit, push, or deployment occurred.

### Work written

- Modified `backend/app/config.py`, `backend/app/main.py`, and `backend/requirements.txt` (added approved `google-auth` dependency).
- Created `backend/app/security/oauth_google.py` (state + PKCE, official verifier, verified-identity proof wrapper, allow-list and subject binding, Fernet storage, calendar role, access-token refresh/invalid_grant); `backend/app/security/sessions.py` (opaque hashed 24-hour sessions); `backend/app/security/browser_origin.py`; `backend/app/routers/__init__.py`; `backend/app/routers/auth.py` (login/callback/logout/me).
- Created `backend/tests/unit/test_oauth_google.py` and `backend/tests/integration/test_auth_routes.py`.
- `google_sub` writes are only in `persist_verified_user`, which requires the proof-wrapped identity returned after the official Google verifier succeeds. This has not yet been fully runtime-tested.

### Test progress

- Initial focused collection found and fixed an incorrect `create_session` import.
- Focused command `.\\.venv\\Scripts\\python.exe -m pytest -q tests\\unit\\test_oauth_google.py tests\\integration\\test_auth_routes.py` emitted ten dots then hung. A targeted faulthandler run located the stall in Python 3.12 Windows Proactor `_fallback_socketpair` (`socket.py:accept`) while `asyncio.run` started in `test_oauth_google.py:259`; interrupted. No focused pass is claimed.
- `.\.venv\Scripts\python.exe -m compileall -q app tests` passed on the current implementation tree.
- `git diff --check` passed (Git printed only LF-to-CRLF conversion warnings).
- `google-auth` was absent from the venv at initial inspection and has not been installed. Its verifier is stubbed by unit tests so far. No live Google request or external Atlas/database connection was made; tests use mongomock/mocks.

### Exact next steps

1. Resume after the usage/context safeguard permits. Inspect current diffs and preserve all work.
2. Install backend requirements in the existing venv, without reading or printing `.env`.
3. Resolve the Windows-only asyncio test harness stall with a test-only adjustment; preserve authentication semantics.
4. Run focused OAuth/session/route tests, fix concrete failures, then run the complete backend suite; record actual results.
5. Re-run compileall and `git diff --check`, and verify existing MCP/health/T-005 tests.
6. Confirm all production config values remain owner-supplied: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `SHARED_CALENDAR_ID`, `ALLOWED_EMAILS`, and Mongo settings. Do not deploy or claim live OAuth/Atlas verification.
7. Update this handoff with final files/results/limitations. No commit, push, or deploy without owner approval.

### Git state at stop

Branch `feat/google-oauth`; HEAD `218fdc1df076292813cf841061709f7350cc429f`. Worktree contains the T-006 changes above, the handoff edit, and the pre-existing untracked `backend/.gitignore` (untouched). Central `docs/HANDOFF.md` and `docs/TASK_BOARD.md` were not edited.

## T-006 Resume Stop — 2026-12-03

The owner authorized resuming T-006. Branch and HEAD were rechecked as `feat/google-oauth` / `218fdc1df076292813cf841061709f7350cc429f`. No code was changed in this resume attempt. Existing uncommitted T-006 files and the pre-existing untracked `backend/.gitignore` remain as recorded above.

A bounded source-inspection tool response was nevertheless truncated. Per the mandatory usage/context safeguard in `docs/AGENT_INSTRUCTIONS.md`, stop here; no usage meter is available and no percentage is estimated.

### Test stall diagnosis captured previously

The focused run's last visible progress was ten passing dots, then a stall. A targeted `pytest -vv -s -o faulthandler_timeout=4 tests/unit/test_oauth_google.py::test_refresh_success_and_invalid_grant` identified the active test as `test_refresh_success_and_invalid_grant`, at `asyncio.run` on line 259. The stack was blocked in Windows Python 3.12 Proactor event-loop initialization: `socket.py:accept` -> `_fallback_socketpair` -> `_make_self_pipe`. This occurs before the test coroutine and MockTransport handler execute, so evidence points to the sandbox/event-loop test harness, not OAuth application code or async client lifecycle. The run was interrupted and is not a pass. Next agent should run tests with approved local execution outside the restricted sandbox, or use a supported test event-loop harness without weakening tests.

No dependency installation, source edits, tests, commit, push, or deployment occurred in this resume attempt. Resume tasks remain: install `google-auth` from requirements in the existing venv; run focused groups and full suite under a working Windows event loop; fix concrete failures; verify `google_sub` negative paths; rerun compileall/diff check; update final test evidence. No live Google or Atlas checks have been made.

# T-006 Completion — 2026-12-03

## Status

`LOCALLY TESTED`. This section supersedes the earlier T-006 `PLANNED` and `WRITTEN` checkpoints. No commit, push, merge, or deployment occurred.

## Implemented files

Modified:
- `backend/app/config.py`
- `backend/app/main.py`
- `backend/requirements.txt`
- `docs/handoffs/HANDOFF-codex-1.md`

Created:
- `backend/app/routers/__init__.py`
- `backend/app/routers/auth.py`
- `backend/app/security/browser_origin.py`
- `backend/app/security/oauth_google.py`
- `backend/app/security/sessions.py`
- `backend/tests/unit/test_oauth_google.py`
- `backend/tests/integration/test_auth_routes.py`

No T-005 auth module was modified. `backend/.env.example` already contained safe placeholders for the required OAuth/session variables and was left unchanged. The pre-existing untracked `backend/.gitignore` was not modified. Central `docs/HANDOFF.md` and `docs/TASK_BOARD.md` were not modified.

## Implemented behavior and identity evidence

- Login uses configured redirect URI, `access_type=offline`, `prompt=consent`, a 256-bit opaque state whose SHA-256 digest is stored server-side, a 10-minute expiry, and S256 PKCE. Callback atomically consumes the state once and sends the stored verifier to Google's token endpoint.
- `google-auth==2.63.2` verifies Google's signed ID token; code additionally checks issuer, configured audience (including authorized multi-audience `azp`), expiry, nonempty subject/email, and `email_verified is True`. No identity comes from query parameters, headers, or request Host.
- `google_sub` is assigned only by `persist_verified_user`, which requires the proof-wrapped result produced after successful official verification. The unit tests reject forged signature errors, wrong issuer, wrong audience, expired claims, unverified/missing identity claims, and non-allow-listed email; they assert no user creation or mutation. Existing account subject mismatch is rejected. Callback tests assert a forged ID token produces 401 with no user/session created.
- Shared calendar `calendarList` role is fetched with the verified access token. `owner`/`writer` are write-capable; `reader`, `freeBusyReader`, and unknown roles are not. The safe `/api/me` profile exposes the role and `can_write`; `require_calendar_write_access` is available to mutation handlers. T-006 adds no calendar mutation routes.
- Refresh and access tokens are Fernet-encrypted at rest. Existing refresh tokens are preserved when Google omits a replacement; absent expiry metadata gets the seven-day Testing-mode fallback, while malformed explicit expiry is rejected. Access tokens refresh with under 60 seconds remaining. `invalid_grant` clears unusable tokens and sets `needs_reauth`; conditional updates preserve a concurrently refreshed token.
- Session IDs use 32 cryptographically random bytes; Mongo stores only SHA-256 digests. Sessions expire absolutely after 24 hours and logout revokes them. Production cookies use `__Host-session`, HttpOnly, Secure, SameSite=Lax, Path=/, and no Domain.
- `/api/auth/google/login`, `/api/auth/google/callback`, `POST /api/auth/logout`, and `GET /api/me` are mounted. `/api/me` returns safe identity/calendar data only. State-changing `/api/*` requests require exactly one Origin equal to configured `FRONTEND_ORIGIN`; there is no CORS middleware.
- Browser sessions do not authenticate `/mcp`; MCP bearer headers do not authenticate browser routes. Existing MCP middleware ordering and T-005 behavior remain covered by the full suite.

## Verification

The earlier Windows hang was not caused by application code, an async client leak, or the test fixture. It occurred before the coroutine ran while Python 3.12's Proactor loop initialized `_fallback_socketpair` under the restricted command sandbox. The exact stalled test, `test_refresh_success_and_invalid_grant`, passed when run with local socket access. No pytest event-loop policy change or test skip was needed.

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests\unit\test_oauth_google.py
```

Result: **20 passed**.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests\integration\test_auth_routes.py
```

Result: **7 passed**.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

Result: **124 passed, 2 skipped**. Skips: `tests/integration/test_locks_atlas.py` requires `MONGODB_TEST_URI`; `tests/integration/test_mcp_mount_live.py` requires `MCP_TEST_BASE_URL` and a locally issued `MCP_TEST_BEARER_TOKEN`.

```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pip check
```

Both passed; pip reported no broken requirements. `google-auth` 2.63.2 was installed in the existing venv and pinned in `requirements.txt`.

From repository root, `git diff --check` passed. Git emitted only existing LF-to-CRLF conversion warnings for modified text files.

All Google HTTP responses in ordinary tests are mocked. No live Google OAuth call, Atlas connection, or production setting inspection was performed. No `.env` value was read or exposed.

## Remaining configuration and limitations

Owner must provide/configure names and values for `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `SHARED_CALENDAR_ID`, `ALLOWED_EMAILS`, and Mongo settings (`MONGODB_URI`, `MONGODB_DB`). No production URLs or secrets were invented. Actual Google OAuth credentials, callback registration, and calendar sharing remain unverified. Atlas and deployed MCP tests remain skipped as described above. When calendar mutation routes are added in T-009, they must call `require_calendar_write_access` before writes.

## Git state

- Branch: `feat/google-oauth`
- HEAD: `218fdc1df076292813cf841061709f7350cc429f`
- T-006 source/tests and this handoff are uncommitted; no push/deploy.
- Pre-existing untracked `backend/.gitignore` remains untouched.
- No other branches were changed.

## T-006 Final Pre-Commit Review — 2026-12-03

### Review result

Reviewed every modified and newly created T-006 application/test file, tracked diffs, and the identity/token paths. No actual credentials, environment values, debug prints, breakpoints, or unfinished TODO/FIXME markers were found. Test-only strings such as `client-secret`, `access-secret`, and `refresh-secret` are synthetic fixtures. No concrete T-005 regression or accidental non-T-006 change was found.

One concrete issue was fixed during review: `SESSION_TTL_HOURS` was typed but not connected to cookie/session behavior. Settings now reject any value other than 24; the cookie max age and session creation use that setting. Added a regression test and an explicit production-cookie `Max-Age=86400` assertion.

`google_sub` is only assigned in `persist_verified_user`, which requires the identity wrapper produced after `google-auth` verification. Invalid signature/verifier failure, wrong issuer/audience, expiry, unverified/missing claims, and allow-list rejection tests assert no user creation/update. The callback forged-token test asserts no user or session is persisted.

### Final verification

From `backend/`:

- `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests\unit\test_oauth_google.py tests\integration\test_auth_routes.py` — **28 passed**.
- `.\.venv\Scripts\python.exe -m pytest -q -rs` — **125 passed, 2 skipped**. Atlas lock test skipped because `MONGODB_TEST_URI` is unset; live MCP test skipped because its URL and local test bearer token are unset.
- `.\.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- `.\.venv\Scripts\python.exe -m pip check` — no broken requirements.
- From repository root, `git diff --check` — passed; Git printed only LF-to-CRLF warnings.

### Commit-ready file list (T-006 only)

Modified:
- `backend/app/config.py`
- `backend/app/main.py`
- `backend/requirements.txt`
- `docs/handoffs/HANDOFF-codex-1.md`

Created:
- `backend/app/routers/__init__.py`
- `backend/app/routers/auth.py`
- `backend/app/security/browser_origin.py`
- `backend/app/security/oauth_google.py`
- `backend/app/security/sessions.py`
- `backend/tests/integration/test_auth_routes.py`
- `backend/tests/unit/test_oauth_google.py`

`backend/.gitignore` remains a pre-existing untracked file, is untouched, and is not part of the commit-ready list. No files are staged. T-005 files including `backend/app/security/mcp_keys.py` and `backend/tests/unit/test_mcp_keys.py` are unchanged. Central `docs/HANDOFF.md` and `docs/TASK_BOARD.md` are unchanged.

### Git state

Branch `feat/google-oauth`; HEAD `218fdc1df076292813cf841061709f7350cc429f`. No commit, push, merge, or deployment occurred. Production OAuth configuration/live Google verification and Atlas verification remain outstanding; no `.env` values were read.

---

## T-009A Google Calendar API Foundation — 2026-12-04

### Status

`IMPLEMENTED` and `LOCALLY TESTED` on `feat/calendar-api-foundation`. No Google account or live Calendar API was used. No push or deployment occurred.

### Implementation

- Added `backend/app/services/calendar_gateway.py` with `GoogleCalendarGateway.list_events(user_id, start, end)`.
- The gateway resolves credentials only through existing `get_valid_access_token`; encrypted refresh-token storage and `invalid_grant` handling remain in the OAuth module.
- Uses the configured `SHARED_CALENDAR_ID`, aware time bounds, Calendar v3 `events.list`, deleted-event visibility, and page-token pagination.
- Maps unauthorized credentials to existing `ReauthRequired`; maps permission denial, unavailable calendar, transient provider/network failure, and malformed provider responses to sanitized typed errors.
- On one API 401, conditionally expires only the access-token cache that was used, asks the existing OAuth helper to refresh, and retries once. A repeated 401 requires reauthentication.
- Added the architecture-approved, pinned `google-api-python-client==2.203.0` dependency and mocked unit coverage.

### Files

- Created `backend/app/services/calendar_gateway.py`.
- Created `backend/tests/unit/test_calendar_gateway.py`.
- Modified `backend/requirements.txt`.
- This handoff addendum is recorded in a follow-up documentation commit.

### Verification

- `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests\unit\test_calendar_gateway.py` — **18 passed**. Run outside the restricted sandbox because this Windows Python build initializes asyncio using a local TCP socketpair blocked inside the sandbox; Google/OAuth network calls were mocked.
- `backend\.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- `backend\.venv\Scripts\python.exe -m pip check` — no broken requirements.
- `git diff --check` — passed; staged patch whitespace check also passed.
- Full backend suite, live Google Calendar, MongoDB Atlas, and deployed API were not tested in this phase.

### Git and next step

- Implementation commit: `b990fb5` (`feat(calendar): add read-only Google Calendar gateway`).
- Branch: `feat/calendar-api-foundation`; no push, merge, or deployment.
- The pre-existing untracked `backend/.gitignore` and `docs/reviews/T-008-authentication-security-review.md` remain untouched and unstaged.
- Exact next phase: **T-009B**, calendar CRUD integration. Do not add CRUD routes or conflict/slot integration in T-009A.

---

## T-009B and T-009C Addendum — 2026-12-04

### Status

Both phases are `IMPLEMENTED` and `LOCALLY TESTED` on `feat/calendar-crud-conflict-integration`. Neither phase was pushed, merged, or deployed.

### T-009B — CRUD integration

- Added session-only `/api/events` list/create and `/api/events/{event_id}` get/patch/delete endpoints.
- Extracted shared browser-session resolution so `/api/me` and event routes use the same active-session, allow-list, Google-subject, and strict `disabled is False` checks. MCP bearer tokens and caller identity headers do not authenticate these routes.
- Added timed-event request validation, timezone conversion, event-ID validation, all-day PATCH rejection, writer/owner authorization, sanitized Google errors, and safe event projections.
- Added Google Calendar v3 insert/get/patch/delete methods using the configured shared calendar and the existing token resolver/refresh mechanism.
- T-009B implementation commit: `a5535f9 feat(calendar): add session-protected event CRUD`.

### T-009C — conflicts and locking

- Mutations acquire `calendar:<SHARED_CALENDAR_ID>` using the existing Mongo-compatible lease implementation, retry contention for up to five seconds, extend/fence the lease before the Google write, and owner-release in `finally`.
- Create and time-changing updates fetch the relevant window through the T-009A gateway, normalize via `busy_from_events` in configured calendar timezone, enforce strict half-open overlap, and exclude the edited event.
- Cancelled and `transparency=transparent` events do not block; all-day events block their exclusive Google date range.
- Conflicts return the 409 contract with event owner details and no Google write. Slot alternatives are left for T-009D (`alternatives=[]`, `insufficient_slots=true`). Google failures propagate as errors; event metadata is recorded only after provider success.
- T-009C implementation commit: `2d908ae feat(calendar): enforce conflicts and mutation locks`.

### Verification

- T-009B focused command: `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests\unit\test_calendar_gateway.py tests\unit\test_events_service.py tests\integration\test_events_routes.py` — **36 passed** at the T-009B commit.
- T-009B auth regression: `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests\integration\test_auth_routes.py` — **7 passed**.
- T-009C conflict/lock command: `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests\unit\test_events_service.py tests\integration\test_events_routes.py tests\unit\test_conflicts.py tests\unit\test_locks.py` — **44 passed**.
- T-009C gateway/auth/slots command: `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short tests\unit\test_calendar_gateway.py tests\integration\test_auth_routes.py tests\unit\test_slots.py` — **37 passed**.
- Full backend command: `backend\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` — **184 passed, 2 skipped**. Skips: Atlas lock test (`MONGODB_TEST_URI` unset) and live MCP test (live URL/token unset).
- `backend\.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- `backend\.venv\Scripts\python.exe -m pip check` — no broken requirements.
- `git diff --check` and staged diff checks — passed. The Windows asyncio tests were run outside the restricted sandbox because its loopback socketpair restriction blocks event-loop startup; no Google/Atlas requests were made.

### Limitations and next step

- No real Google Calendar or MongoDB Atlas test was run. Production credentials and calendar sharing remain unverified.
- T-009D remains: slot suggestion route/API integration and alternatives in conflict responses.
- Branch: `feat/calendar-crud-conflict-integration`. Implementation HEAD at handoff preparation: `2d908ae` (a documentation commit follows this handoff update).
- `backend/.gitignore` and `docs/reviews/T-008-authentication-security-review.md` remain untracked, untouched, and unstaged.

## T-009D and T-009E Addendum — 2026-12-04

### Status

T-009D and T-009E are implemented and locally tested on `feat/calendar-slots-integration`. Both phases have separate commits. No push, merge, deployment, or T-010 work was performed.

### T-009D — Alternative slot suggestions

- Added validated settings for working hours (09:00–18:00), 30-minute grid, and existing calendar timezone configuration.
- Reused the existing `suggest`, `next_day_alternatives`, `busy_from_events`, and strict `find_conflicts` implementations.
- Added authenticated `GET /api/slots/suggest?date=YYYY-MM-DD&duration_minutes=N[&around=HH:MM]`; it retrieves real shared-calendar events through the configured gateway, preserves duration, filters all candidates against busy intervals, and returns the existing slot response shape with working hours and insufficient/next-day fields.
- Conflict 409 responses now include generated and checked alternatives. Cancelled and transparent events stay non-blocking; all-day events block their full date range.
- Commit: `f12f876b76561d8837527a87ac3fcb44b3ecc109` (`feat(calendar): add alternative slot suggestions`).

### T-009E — End-to-end mocked workflow coverage

- Added `backend/tests/integration/test_calendar_workflow.py` with a shared thread-safe fake provider, mongomock users/sessions, and separate authenticated Alice and Bob clients.
- Coverage includes cross-user shared visibility and attribution, protected-route rejection, reader write denial, create/read/update/delete, overlap versus back-to-back behavior, cancelled/transparent/all-day rules, self-exclusion on update, actual-availability slot checking, sanitized provider errors, lease release on failure, lease expiry recovery, active contention, lost-fence abort, and concurrent overlapping creates where only one provider write succeeds.
- Commit: `23b649a391aa48ddf0bf86c819a1724e80eafe14` (`test(calendar): cover end-to-end shared calendar workflows`).

### Verification

- T-009D focused: `backend\\.venv\\Scripts\\python.exe -m pytest -q -rs --tb=short tests\\unit\\test_slot_config.py tests\\unit\\test_events_service.py tests\\integration\\test_events_routes.py tests\\unit\\test_slots.py` — **40 passed**.
- T-009E workflow: `backend\\.venv\\Scripts\\python.exe -m pytest -q -rs --tb=short tests\\integration\\test_calendar_workflow.py` — **13 passed**.
- T-009A through T-009E focused group (gateway, event service/routes/workflow, conflicts, slots, locks, slot config) — **93 passed**.
- Full backend: `backend\\.venv\\Scripts\\python.exe -m pytest -q -rs --tb=short` — **203 passed, 2 skipped**. Skips: Atlas lock integration because `MONGODB_TEST_URI` is unset; live MCP because `MCP_TEST_BASE_URL` and local `MCP_TEST_BEARER_TOKEN` are unset.
- `python -m compileall -q app tests` — passed.
- `python -m pip check` — no broken requirements.
- `git diff --check`, staged `git diff --cached --check`, and T-009D `git show --check` — passed.
- An initial run of the TestClient group in the restricted Windows environment stalled before pytest output due to the known loopback socket-pair restriction. It was terminated; the same group passed outside the restriction. It is not counted as a test failure or pass.

### Limitations and next step

- Tests use mongomock and a fake Google Calendar provider. No live Google Calendar or Atlas verification was performed.
- The two opt-in external integration tests remain unrun due to missing configuration.
- Branch: `feat/calendar-slots-integration`; implementation HEAD after T-009E: `23b649a391aa48ddf0bf86c819a1724e80eafe14`. This handoff update will be a separate documentation commit.
- `backend/.gitignore` and `docs/reviews/T-008-authentication-security-review.md` remain untracked, untouched, and unstaged.
- Exact next phase: **T-010**.

## T-010 Addendum — 2026-12-04

### Status

T-010 is **IMPLEMENTED** and **LOCALLY TESTED** on `feat/engine-integration`. The implementation commit is `18eb24ff9ef6613813e5cf9bc8001603bc641ebf` (`test(calendar): add T-010 smoke and race checks`). T-009A through T-009E remain ancestors. No merge or deployment occurred.

### Files in the T-010 implementation commit

- Modified `backend/tests/integration/test_calendar_workflow.py`: added AT-02 conflict owner/range, valid alternatives, no-write and conflict-log assertions; repeated-delete 404; UTC/IST overlap and adjacency; update-to-conflict immutability; and multi-day all-day exclusive-end coverage. The fake gateway now returns not-found for repeated deletes.
- Added `backend/tests/unit/test_t010_scripts.py`: safe config validation, URL/session non-leak behavior, timezone-aware free-slot selection, calendar-busy retry, exact lock-row query, and exact-marker-only smoke cleanup.
- Added `scripts/_t010_support.py`, `scripts/smoke_test.py`, and `scripts/race_test.py`.

### Script behavior and commands

Run from the repository root using the backend virtual environment:

- `backend\\.venv\\Scripts\\python.exe scripts\\smoke_test.py --confirm-live-test-target`
- `backend\\.venv\\Scripts\\python.exe scripts\\race_test.py --confirm-live-test-target`

Smoke checks `/health`, Alice and Bob `/api/me`, shared event visibility, `/api/events`, `/api/slots/suggest`, and a uniquely marked create/read/update/delete cycle. Cleanup targets only the returned event ID or an exact unique marker plus creator/time match; it verifies the event is gone. Script output omits session values and arbitrary API bodies.

Race runs 20 simultaneous Alice/Bob attempts at 20 separate free 30-minute slots, retries only a `503 calendar_busy` loser, checks one 201 and one 409 identifying the winning event, checks both users see exactly one event in each slot, and checks the exact `calendar:<SHARED_CALENDAR_ID>` lock row through a primary/read-only Mongo query after each round and after cleanup. The script creates no public lock-inspection API and deletes only returned or uniquely marker-matched events.

Required local environment-variable names (values are not stored here): `T010_BASE_URL`, `T010_FRONTEND_ORIGIN` (or existing `FRONTEND_ORIGIN`), `T010_ALICE_SESSION`, `T010_BOB_SESSION`; optionally `T010_SESSION_COOKIE_NAME` (or `SESSION_COOKIE_NAME`), `T010_CALENDAR_TZ` (or `CALENDAR_TZ`), and `T010_TIMEOUT_SECONDS`. Race additionally requires the explicit test URI `MONGODB_TEST_URI`, database name `T010_MONGODB_DB` (or `MONGODB_DB`), and shared calendar ID `T010_SHARED_CALENDAR_ID` (or `SHARED_CALENDAR_ID`). The URI is never read from ordinary `MONGODB_URI`. Both scripts require `--confirm-live-test-target` and HTTPS except loopback development. Use a dedicated test deployment/calendar and a test URI pointing to that deployment's database.

- Help: `backend\\.venv\\Scripts\\python.exe scripts\\smoke_test.py --help` and corresponding `race_test.py --help`.
- Without configuration, both scripts return exit code 2 and list missing variable names without connecting or making event requests.

### Verification results

- Focused T-010 plus workflow/routes/locks command: **35 passed, 1 skipped**. The skip is the Atlas test because `MONGODB_TEST_URI` is unset.
- Relevant T-009A–T-010 group: **104 passed, 1 skipped** (same Atlas test).
- Full backend: **214 passed, 2 skipped**. Skips: Atlas lock integration (`MONGODB_TEST_URI` unset), and live MCP integration (live URL/token unset).
- Python compilation `backend\\.venv\\Scripts\\python.exe -m compileall -q app tests ..\\scripts` — passed.
- Dependency check `backend\\.venv\\Scripts\\python.exe -m pip check` — no broken requirements.
- Both script `--help` commands exited 0; both missing-configuration checks returned script exit 2.
- `git diff --check` and staged `git diff --cached --check` — passed.

### Unrun/live limitations

- No deployment URL, Alice/Bob session values, or `MONGODB_TEST_URI` were configured in this environment. Therefore the live smoke test, all 20 live race rounds, and real Atlas verification were not run. No Google, production, or Atlas request was made. The full suite's Atlas and live MCP skips are reported above.
- Mocked/local coverage does not establish live Google Calendar behavior, deployed permissions, or real Atlas lease behavior.
- The live scripts are intentionally mutating and require explicit test-target confirmation; do not point them at a user's production calendar.

### Git and next phase

- Branch: `feat/engine-integration`; T-010 implementation HEAD: `18eb24ff9ef6613813e5cf9bc8001603bc641ebf`.
- The two protected files remain untracked and untouched: `backend/.gitignore` and `docs/reviews/T-008-authentication-security-review.md`.
- Exact next phase: **T-011**, independent review of locking and all-day logic.

---

# T-011 Locking and All-Day Remediation — 2026-12-04

## Status

`LOCALLY TESTED` on `feat/t011-locking-all-day-remediation`, based on T-010 HEAD
`4cd6072c6904dae10c2bdd3af871667f8ea38b95`. Implementation commit:
`0632c4244f82d3cd339861f3a3415bfcdc99d95f`. T-009 and T-010 history remains unchanged.

## Findings and changes

- **In-flight provider call / lease expiry:** confirmed. Before this remediation, the service
  extended the lease only immediately before the Google write; the synchronous Google request ran
  in a worker thread without a configured transport timeout. A request exceeding the remaining
  lease could overlap a later owner's mutation. Mutations now renew their Mongo lease every third
  of its duration (capped at five seconds) from acquisition until completion, validate ownership
  before and after each provider mutation, and fail closed if renewal or ownership is lost. The
  Google `httplib2` transport now has a configurable per-request timeout (default 8 seconds), which
  must be less than the configured lease.
- Google Calendar does not receive or enforce this application's Mongo fencing owner. The
  heartbeat and client-side transport timeout reduce the race window, but cannot prove remote
  fencing if a process is paused long enough to lose its lease or Google accepts a request whose
  client times out. A post-write ownership check prevents reporting a successful result in that
  case, but cannot roll back or prove whether Google committed the mutation. Release failure is
  likewise surfaced as HTTP 503 even if the provider already completed; callers should reconcile
  calendar state before retrying an outcome-unknown mutation.
- **Lease configuration:** `LOCK_LEASE_SECONDS` is now typed, read by Settings and the event
  service, defaults to 15, and rejects non-positive values. `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS`
  defaults to 8, rejects non-positive values, and must be lower than the lease. Both are documented
  in `backend/.env.example`.
- **Release:** a false owner-checked delete or storage exception raises sanitized
  `CalendarLockReleaseFailed` (a `CalendarLockLost`), mapped by the existing router to HTTP 503
  `calendar_lock_unavailable`; it cannot silently return the provider result as success.
- **All-day/DST:** conversion remains calendar-zone local midnight to exclusive end-date midnight.
  Added tests for 23-hour spring-forward and 25-hour fall-back dates in `America/New_York`. No
  change to the approved all-day rule: PATCH remains forbidden; DELETE remains allowed.

## Files changed

- `backend/.env.example`
- `backend/app/config.py`
- `backend/app/services/calendar_gateway.py`
- `backend/app/services/events.py`
- `backend/tests/integration/test_calendar_workflow.py`
- `backend/tests/unit/test_calendar_gateway.py`
- `backend/tests/unit/test_conflicts.py`
- `backend/tests/unit/test_events_service.py`
- `backend/tests/unit/test_slot_config.py`
- `docs/handoffs/HANDOFF-codex-1.md`

The protected untracked `backend/.gitignore` and
`docs/reviews/T-008-authentication-security-review.md` were not modified, staged, or deleted.

## Verification

From `backend/`:

- Focused tests: `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests\unit\test_locks.py tests\unit\test_conflicts.py tests\unit\test_slot_config.py tests\unit\test_calendar_gateway.py tests\unit\test_events_service.py tests\integration\test_calendar_workflow.py` — **93 passed**. Includes a delayed-provider competitor test and a simulated lease-loss-during-provider test.
- Full suite: `.\.venv\Scripts\python.exe -m pytest -q -rs --tb=short` — **225 passed, 2 skipped**. Atlas lock verification skipped because `MONGODB_TEST_URI` is unset; deployed MCP live test skipped because its URL and test bearer token are unset.
- `.\.venv\Scripts\python.exe -m compileall -q app tests` — passed.
- `.\.venv\Scripts\python.exe -m pip check` — no broken requirements.
- From repository root, `git diff --check` — passed (Git emitted existing LF/CRLF conversion notices only).
- The focused event-service and full-suite commands required local Windows socket access; the sandbox-only event-service invocation stalled before producing output. The local run completed successfully. No live Atlas, Google, Vercel, or deployment test was performed.

## Git and next action

- Branch: `feat/t011-locking-all-day-remediation`; base T-010 HEAD:
  `4cd6072c6904dae10c2bdd3af871667f8ea38b95`.
- T-011 implementation commit: `0632c4244f82d3cd339861f3a3415bfcdc99d95f`. Handoff follow-up commit `ebac644e61578bcce618e4f083ef80bd3d0e83a2` was pushed normally to `origin/feat/t011-locking-all-day-remediation`; `git ls-remote` verified that exact SHA.
- No merge or deployment. The protected untracked files remain intact. The current handoff update records the verified push; its commit will be the branch's next normal commit.
- Exact next action: owner reviews the T-011 remediation branch; do not begin T-012 or merge/deploy.
## T-012 integrated frontend handoff

- Integrated T-012 frontend commits `3572c84ddd22cf32d611cffeaa8415a42587a28a` and handoff `9105deed75fec71825aa5a8ae99a5bde390644bc` into the verified T-011 backend base. T-009A–T-009E, T-010, and T-011 remain ancestors on this branch.
- Frontend includes FullCalendar month/week/day, `Asia/Kolkata` display and entry, ownership colors, typed `/api/events` client, create/edit/delete dialog, backend conflict alternatives, polling, manual refresh, all-day read-only behavior, and reauthentication.
- Actual backend contracts are present here: `/api/events`, `POST/PATCH/DELETE /api/events/{id}`, `/api/slots/suggest`, `/api/me`, `/api/auth/google/login`, and `/api/auth/logout`. Backend route/schema source remains from T-009; no backend behavior was changed for this merge.
- T-012 checks before integration: `npm test -- --reporter=dot` — 19 passed; `npm run typecheck` — passed; `npm run build` — passed. Full backend verification remains to run on this integrated tree. No live calendar/Atlas/production tests run. G2 remains unverified and incomplete.
- Integration branch: `integration/calendar-full-stack`, created from T-011 HEAD `5b6a342411afc66b9a1379b41f4e0a3cb77ac8f7`. Merge conflict in this handoff resolved by retaining the complete T-011 handoff and appending this integration section.
- No push, deploy, or merge into `main`.
### T-009–T-012 integration verification

- The integration branch includes T-009A–T-009E, T-010, T-011, and T-012 histories. The one handoff conflict was resolved by retaining the T-011 version and appending this integration record.
- Frontend verification on the integrated tree: `npm test -- --reporter=dot` — **19 passed**; `npm run typecheck` — **passed**; `npm run build` — **passed** (app and calendar chunks separated).
- Backend verification on the integrated tree: `python -m pytest -q -rs --tb=short` — **225 passed, 2 skipped**; skips are real Atlas locks (`MONGODB_TEST_URI` absent) and deployed MCP (`MCP_TEST_BASE_URL`/`MCP_TEST_BEARER_TOKEN` absent). The backend command used the existing local Python 3.12 venv with approved local execution.
- Focused backend fake-gateway integration: `python -m pytest -q -rs --tb=short tests/integration/test_calendar_workflow.py tests/integration/test_events_routes.py` — **24 passed**.
- No live Google, Atlas, deployed API, smoke, race, or personal-calendar tests were run. Do not claim G2 complete. AT-02–AT-07b production evidence, frozen-contract/OpenAPI snapshot, and review evidence remain outstanding.
- `docs/TASK_BOARD.md` marks T-009–T-012 implementation/review tasks done and retains G2/G3 gates; the G2 acceptance checklist remains unchecked.
