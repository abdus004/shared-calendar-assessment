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
