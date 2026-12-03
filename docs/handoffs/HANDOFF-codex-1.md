# T-004 Takeover Handoff — 2026-12-03

## Overall status

`LOCALLY TESTED` for the local T-001 mount suite. T-004 is partially complete; it is not `DEPLOYED` or `INTEGRATION TESTED` because T-003 Vercel setup is not done. The owner confirmed T-003 is incomplete. No deployment or live URL test is claimed.

## Completed

- Confirmed remote `feat/backend-mcp-skeleton` at `4813e29bd764ed2b717cc170d5f21bcb92113251`.
- Confirmed remote `feat/backend-deploy` was absent. An existing local branch was already at the exact latest skeleton commit; published it to `origin/feat/backend-deploy` without overwriting existing remote work.
- Read the engineering instructions, spec, assessment acceptance checklist, task board, project status, decisions, architecture and existing handoffs.
- Ran the local mount suite: 4 passed.
- Added an opt-in live deployment test for `/health`, `/mcp` auth, no redirect, `tools/list`, and `ping`.
- Verified `backend/.env` is ignored and untracked. Production host protection is not yet safe to deploy: the local `MCP_ALLOWED_HOSTS` setting remains `*`.

## Partial and uncompleted

- T-003 is `READY`, not complete. The machine has no Vercel CLI auth file, no backend `.vercel` project link, and no Vercel CLI. The configured `FRONTEND_ORIGIN` is not a Vercel production origin. No backend project domain is available.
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
.\.venv\Scripts\python.exe -m pytest -q tests/integration/test_mcp_mount.py tests/integration/test_mcp_mount_live.py
```

Result: **4 passed, 1 skipped**. The skipped test requires `MCP_TEST_BASE_URL` set to the deployed backend HTTPS origin. Coverage is not applicable to this deployment-only check.

Security preflight: `backend/.env` is git-ignored and untracked; production must replace wildcard `MCP_ALLOWED_HOSTS` with the deployed backend domain before deploy. The temporary `/mcp` middleware is intentionally format-only scaffolding (`S-01`) for G1a and must not be mistaken for real key authentication; real key auth is T-005.

## Branch and commits

- Branch: `feat/backend-deploy`
- Starting/latest skeleton commit: `4813e29bd764ed2b717cc170d5f21bcb92113251`
- Remote branch created and pushed: `origin/feat/backend-deploy`, based on that exact commit.
- T-004 live-test checkpoint commit: `b33c9ed` (`test(deploy): add live MCP mount verification`).
- Push status: the T-004 checkpoint and final handoff are pushed to `origin/feat/backend-deploy`; the task report records the final HEAD.
- Do not merge this branch.

## Exact next steps

1. Complete T-003: create/configure the backend Vercel project with root directory `backend`, authenticate the Vercel CLI on this machine, and record the non-secret production domain.
2. Link from `backend/`, set production `MCP_ALLOWED_HOSTS` to the backend domain (never `*`), and ensure deployment protection does not intercept unauthenticated G1a checks.
3. Deploy the latest `feat/backend-deploy` branch to the backend Vercel project.
4. Set `MCP_TEST_BASE_URL=https://<backend-domain>` and run the command above; also verify from curl that `/health` is the app response and `POST /mcp` has no redirect.
5. Record the live deployment URL, deployment ID, test output, and remaining G1a checks here. Stop before T-005/T-006.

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
