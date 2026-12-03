# Acceptance Testing Checklist (Section 9)

Alice = User A and calendar owner. Bob = User B. Record every result in `TEST_REPORT.md` with date, commit and environment.

## Acceptance Tests (`AT-01` to `AT-13`)

| ID | Test | Pass when |
| --- | --- | --- |
| [ ] AT-01 | Alice and Bob sign in on prod. A third non-allow-listed account tries. | `/me` shows each correct email, name and a distinct color. Third account rejected. Both have writer or owner role. |
| [ ] AT-02 | Alice holds 14:30-15:30 IST. Bob creates 14:00-15:00. | 409 names Alice and the range. At least 2 alternatives, all inside 09:00-18:00 IST, same duration, none overlapping. No event created. A `conflict_logs` row exists. |
| [ ] AT-03 | Alice PATCHes Bob's event. Then edits one into a conflict. Then moves one into its own old slot. | 200, `created_by` still Bob, `updated_by` Alice, Google reflects it. Edit into conflict gives 409 and the event is unchanged. Self-overlap edit gives 200. |
| [ ] AT-04 | Alice deletes Bob's event, then deletes it again. | Gone from Google and the site within one poll. `deleted_by` and `deleted_at` set. Second delete gives 404. |
| [ ] AT-05 | Existing 14:00-15:00 IST. Create 15:00-16:00 and 13:00-14:00. Repeat with UTC input (08:30Z = 14:00 IST). Try 14:59. | Both adjacent bookings give 201 in either order and either timezone. 14:59 gives 409. |
| [ ] AT-06 | All-day event made in Google's UI. Timed attempt that day. Repeat for a multi-day event, a timed event ending exactly at midnight, a 23:00Z event on the previous UTC day, and a cancelled event. | 409 with `all_day: true`, holder named, empty same-day alternatives, `insufficient_slots`, at least 2 `next_day_alternatives`. Multi-day blocks only covered days. Midnight-boundary event accepted. 23:00Z event conflicts (04:30 IST). Cancelled never blocks. |
| [ ] AT-07 | `race_test.py` fires Alice's and Bob's POSTs for one slot simultaneously, 20 rounds. | Each round: exactly one 201 and one 409 (or a 503 that resolves to 409 on retry). Exactly one Google event per round. No lock left behind. |
| [ ] AT-07b | Lock mechanics: unit tests on mongomock, integration on real Atlas. | Live lock blocks. Expired lock is reclaimable immediately. Non-owner release is a no-op. Lost lease aborts the write. No TTL dependence. |
| [ ] AT-08 | Set Bob's cached access-token expiry to the past, then call `GET /events` via web and via `list_events`. | Both succeed. New expiry stored. `token_refreshed` log line. |
| [ ] AT-08b | Revoke the app in Bob's Google account, use the site and a tool, then re-login. | 401 `reauth_required`. UI redirects to sign-in. Tool says Bob must sign in again. Works after re-login. Remaining-days display is accurate. |
| [ ] AT-09 | `whoami` with each key. Create with Alice's key while passing Bob's email as an extra field. Revoked key. Rotated-out key. `/auth/*` with a key. `/mcp` with a session cookie. | Each key returns only its own user. Extra field rejected or ignored, event is Alice's. Revoked and rotated keys give 401 at once. Cross-principal calls give 401 or 403. `mcp_audit` holds `key_id` and no secrets. |
| [ ] AT-10 | Per user, voice (note whether OS dictation or Claude voice): "Schedule a 1-hour design sync tomorrow at 3 PM IST", "Move my architecture review to 4:30 PM today", "Cancel the design sync tomorrow at 3 PM". Then a forced conflict. | Each operation succeeds 3 runs in a row per user. Conflict: Claude names the holder and range in IST, lists the API's alternatives verbatim, stops, and books the chosen one next turn at the exact slot. Ambiguous matches trigger a question. A match only on someone else's event triggers a confirmation. |
| [ ] AT-11 | Create, edit and delete in Google's UI, via Claude, and via the site. Press Refresh. Leave the tab idle, then refocus. | Each change shows on the other surfaces within 10 s. Refresh is immediate. Polling survives idle and focus. No chatbot UI (`check_no_chatbot.sh` plus visual check). |
| [ ] AT-12 | Inspect cookie flags. Cross-origin POST. Unauthenticated direct backend call. Secret scan. | `HttpOnly; Secure; SameSite=Lax`. Cross-origin POST rejected by the Origin check. Direct calls give 401. No secrets in repo or history (`check_secrets.sh`). |
| [ ] AT-13 | After 10+ minutes idle, time the first `/events` and the first MCP call. | Timings recorded. Warm-up routine documented. |

## Gate Checklists

- [ ] **G1a (H4:30):** deployed `POST /mcp` without a slash returns 200 with no redirect; `initialize`, `tools/list`, `tools/call ping` work; missing or invalid key gives 401; no Host-header 421; unauthenticated curl to the production URL is not a Vercel login page (Deployment Protection off) `[verify]`; `claude.ai` connects for both accounts; note whether Skill upload is available on both plans `[verify]`.
- [ ] **G1 (H7):** mount suite also passes after an idle cold start; `/health` works; both accounts sign in on prod; `Set-Cookie` and the 302 survive the `/api` rewrite `[verify]`; cookie flags correct; `whoami` correct per key; tool can read the `Authorization` header in stateless mode `[verify]`; ChatGPT review done.
- [ ] **G2 (H13):** AT-02 to AT-07b pass on prod; contract frozen; OpenAPI snapshot saved; ChatGPT review done.
- [ ] **G3 (H21):** web parts of AT-11 and AT-12; proxy latency measured; no chat UI.
- [ ] **G4 (H23):** AT-09 and AT-10 pass with typed prompts for both users.
- [ ] **G5 (H29):** AT-01 to AT-13 recorded in `TEST_REPORT.md`.
- [ ] **G6 (H32):** README works from a clean clone; secret scan clean over full history; tag `v1.0-freeze`.
