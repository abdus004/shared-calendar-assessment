# Decision Register (`DECISIONS.md`)

> Append-only after bootstrap. Every new entry must have a unique ID (`D-xx` or `S-xx` for temporary scaffolding), date, owner, and status.
> Source: `ENGINEERING_SPEC_V3.md` Section 3.

## Frozen & Approved Decisions (`D-01` to `D-11`)

| ID | Decision | Status |
| --- | --- | --- |
| D-01 | Stack as in section 1 | Approved (owner brief) |
| D-02 | Two Vercel deployments; MCP mounted in backend; split only if the mount suite fails after two time-boxed attempts (max 90 min) | Approved |
| D-03 | Opaque HttpOnly cookie sessions through a same-origin proxy; cross-site cookie mode only as a fallback with owner approval | Approved, subject to the deployment test |
| D-04 | Permissions mirror the shared calendar: any allow-listed writer may edit or delete any event; `created_by` immutable; `updated_by`, `deleted_by` recorded; edits made in Google's UI show `updated_by: unknown` | Approved |
| D-05 | Conflict rule `a.start < b.end and b.start < a.end` on aware instants; back-to-back is allowed | Approved |
| D-06 | All-day events block as `[00:00 start.date, 00:00 end.date)` in `CALENDAR_TZ`; cancelled events never block | Approved |
| D-07 | Free/Busy transparency ignored in v1; app creates timed events only; PATCH on all-day returns 422; DELETE allowed | Assumed approved. Owner to confirm (it was the open item in the last round) |
| D-08 | Working hours 09:00-18:00 `CALENDAR_TZ`, 30-minute grid, same duration, ranked by closeness, minimum 2, up to 3 | Approved |
| D-09 | Lock: atomic upsert acquire, 15 s lease, unique owner, fencing check before the write, owner-checked release, no reliance on TTL | Approved |
| D-10 | MCP keys: `mcp_<key_id>_<secret>`, HMAC-SHA256 with pepper, one row to one user, `google_sub` match, no user parameter on tools, issued by script, 30-day expiry, instant revocation | Approved |
| D-11 | AI safety rule (confirm before editing or deleting an event that is not the caller's) lives in `SKILL.md` and tool descriptions, not in the backend | Approved |

## Consolidation Items (`C-1` to `C-8`, v3 — Pending Owner Confirmation)

| ID | Finding | Resolution proposed | Why it is needed | Owner Status |
| --- | --- | --- | --- | --- |
| C-1 | The old master prompt used 80% checkpoint and 90% stop. The owner's brief says 60/70/75/80. | Use the owner's thresholds (section 8, rule 9). | Owner instruction overrides. | Pending owner yes/no |
| C-2 | The old P0 checklist registered redirect URIs on localhost:8000 and the backend domain. The approved cookie design uses the frontend origin. | Register `http://localhost:5173/api/auth/google/callback` and `https://<frontend>.vercel.app/api/auth/google/callback`. | Wrong URIs give `redirect_uri_mismatch` at the first login test. | Pending owner yes/no |
| C-3 | The old secrets step generated a JWT secret and hand-made MCP keys. Both are gone. | Secrets are `FERNET_KEY` and `MCP_KEY_PEPPER`. Keys come only from `issue_mcp_key.py`. | Stale instructions would create unused secrets. | Pending owner yes/no |
| C-4 | `suggest_slots` was a tool, but no API route backed it. | Add `GET /slots/suggest` before the G2 freeze. | A thin MCP layer cannot hold logic. | Pending owner yes/no |
| C-5 | `is_mine` was used in the AI rules but missing from the event JSON. | Add `is_mine` computed per caller. | "My architecture review" cannot be resolved without it. | Pending owner yes/no |
| C-6 | Every agent was told to update one `HANDOFF.md` and `TASK_BOARD.md`. Parallel tools would collide on those files. | One handoff file per tool in `docs/handoffs/`. `docs/HANDOFF.md` and `TASK_BOARD.md` are edited by the integration owner (or ChatGPT on the owner's behalf) only. | One owner per file. | Pending owner yes/no |
| C-7 | `mcp_server/` was owned by Codex #2 from G2, but T-001 and the P1 `whoami` need it earlier. | Antigravity #1 owns `mcp_server/` until G2, then it is reassigned to Codex #2 on the task board. | Removes an ownership gap. | Pending owner yes/no |
| C-8 | Weekend handling and past slots were unspecified. | `WORKDAYS` default is all seven days. `next_day_alternatives` = the next day within 7 days that has at least 2 free slots. Alternatives may not start before "now". The engine takes an injected `now` so tests are deterministic. | Needed for deterministic tests and no empty weekend results. | Pending owner yes/no |

## Additional Decisions & Temporary Scaffolding Log

| ID | Date | Owner | Summary | Removal Gate / Status |
| --- | --- | --- | --- | --- |
| S-01 | 2026-12-03 | Antigravity #1 | Temporary `/mcp` auth middleware (`TempMcpBearerAuthMiddleware` in `backend/app/mcp_server/asgi.py`) checking only `"Authorization: Bearer mcp_<non-empty>"` format and returning `401` otherwise (no DB lookup yet). | Temporary scaffolding for `T-001` / `G1a`; must be replaced at `G1` (`T-005`) with MongoDB `mcp_credentials` HMAC-SHA256 verification. |
| D-12 | 2026-12-03 | Antigravity #1 | Pin `mcp==1.30.0` (`<2`) in `backend/requirements.txt` because `mcp>=2` removed `mcp.server.fastmcp.FastMCP`, whereas frozen stack `D-01` requires `FastMCP(stateless_http=True, json_response=True, streamable_http_path="/")`. | Active for `T-001` (`backend/requirements.txt` uses exact pins). |
| S-02 | 2026-12-03 | Codex | Replaced the format-only `/mcp` gate with per-request MongoDB MCP key HMAC validation, live user/allow-list/Google-subject checks, audit recording, and issuance/revocation scripts on `feat/mcp-db-auth`. | T-005 implementation is locally tested only; not committed, pushed, or deployed. The stored `users` documents must be created by verified Google sign-in in T-006. |
| S-03 | 2026-12-03 | Codex | T-005 security remediation: bound MCP bodies, validate required user schema, enforce a startup-verified unique key ID index, reject duplicate Authorization headers, and require explicit non-wildcard production hosts. The `google_sub` value is only shape/binding-checked by T-005; T-006 must populate it only after successful Google identity-token verification. | Remediation remains uncommitted and undeployed pending owner review; production host configuration has not been checked. |
