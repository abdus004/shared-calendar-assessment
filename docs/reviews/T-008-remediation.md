# T-008 Authentication Security Remediation

**Status:** LOCALLY TESTED

**Branch:** `fix/t008-auth-security`

**Implementation commit:** `ad47d2dda021dc5048bdfdcaf521c9c42c7c8dba`

**Implementation push:** verified on `origin/fix/t008-auth-security` at the same SHA before this report-only follow-up.

## Findings addressed

### T008-02 — Concurrent first-login email/subject race (MEDIUM)

- Added `email_normalized`, computed with the same `strip().casefold()` rule used by OAuth allow-list checks.
- Added `ensure_user_email_index()` to inspect all existing user records, detect duplicate canonical emails and malformed/mismatched values, safely backfill only missing canonical fields, and create/verify a global unique index.
- Startup now initializes the user-email index before serving requests through the existing Mongo-backed authentication service. Duplicate data or an unsafe index fails startup without deleting or merging users. Existing indexes are not dropped or replaced.
- OAuth persistence looks up users by canonical email and stores that value with new records. If concurrent first logins collide on the unique index, the losing request rereads the row and proceeds only when it is enabled and its stored verified Google subject matches. A different subject is rejected. The update remains conditional on the same user ID, canonical email, subject, and enabled state.
- Regression coverage includes two concurrent first-login outcomes: same subject (one user row, both logins resolve to it) and different subjects (one wins, the other is rejected). Tests also cover duplicate existing records, backfill, mismatched canonical data, partial/sparse/non-unique indexes, and startup/index failures.

### T008-01 — Missing `revoked_at` accepted as active (LOW)

- MCP credential authentication now rejects rows that lack `revoked_at` or whose value is not explicitly `None`.
- MCP last-used conditional writes and key-revocation updates require the field to exist and equal `None`.
- Browser session lookup and session-revocation conditional updates use the same explicit-field rule.
- Regression tests remove the field from otherwise valid credential/session records and verify authentication and active-record revocation both fail closed.

## Files changed

- `backend/app/security/user_email_index.py` — new canonical email migration and index verification helper.
- `backend/app/security/oauth_google.py` — canonical lookup/storage and duplicate-key race recovery.
- `backend/app/security/mcp_keys.py` — startup index enforcement and explicit MCP revocation-marker checks.
- `backend/app/security/sessions.py` — explicit browser-session revocation-marker checks.
- `backend/tests/unit/test_user_email_index.py` — new email backfill/index/duplicate/failure tests.
- `backend/tests/unit/test_oauth_google.py` — concurrent login and missing-session-marker regressions; test collections establish the index.
- `backend/tests/unit/test_mcp_keys.py` — missing credential marker and duplicate-email startup regressions.
- `docs/reviews/T-008-remediation.md` — this report.

No frontend, central handoff/task-board, or other backend files were modified. The pre-existing untracked `backend/.gitignore` was preserved and not staged. No secret values were read into or written to the report.

## Existing database inspection

Before implementation, the configured users collection was inspected read-only. The query returned **0 user records**, **0 duplicate normalized-email groups**, **0 malformed/missing email records**, and no missing or mismatched canonical fields. Only aggregate counts were printed; no user addresses or configuration values were emitted. No records or indexes were changed by this inspection. Startup migration behavior is tested with mongomock; this was not an Atlas integration test.

## Verification

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs tests/unit/test_user_email_index.py tests/unit/test_mcp_keys.py tests/unit/test_oauth_google.py tests/integration/test_auth_routes.py tests/integration/test_mcp_mount.py
```

Result: **104 passed in 1.76s**.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

Result: **137 passed, 2 skipped in 1.80s**.

Skipped tests:

- `tests/integration/test_locks_atlas.py` — `MONGODB_TEST_URI` was not configured.
- `tests/integration/test_mcp_mount_live.py` — `MCP_TEST_BASE_URL` and `MCP_TEST_BEARER_TOKEN` were not configured.

Also passed:

- `.\.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`
- `git diff --cached --check`

No real Atlas integration test, deployed MCP test, live Google OAuth flow, or production configuration inspection was performed.

## Remaining risks and next steps

- If a future configured users collection contains duplicate normalized emails, malformed email values, mismatched preexisting `email_normalized` values, or an incompatible index, startup will fail closed. An operator must manually investigate and resolve duplicates; this code never deletes or merges user records.
- Production deployment and live Google/MongoDB behavior remain unverified. Run the optional Atlas and live MCP tests when their dedicated test configuration is available; deploy only through the owner's normal review process.
- The existing project had no T-008 source commit yet; implementation was pushed as commit `ad47d2dda021dc5048bdfdcaf521c9c42c7c8dba`. This report is committed separately as a documentation follow-up.
