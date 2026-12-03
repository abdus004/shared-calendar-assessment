# Project Master Plan (`PROJECT_MASTER_PLAN.md`)

> Source: `ENGINEERING_SPEC_V3.md` Sections 0, 4, 10, 14, and 15.

## 0. Status, Precedence, and Clocks

- **Status of planning text:** `WRITTEN`. Nothing in the application layer is Implemented, Tested, or Verified. Items marked `[verify]` depend on platform behaviour that nobody has checked yet and become explicit gate checks.
- **Exact status vocabulary:** `PLANNED`, `WRITTEN`, `IMPLEMENTED`, `LOCALLY TESTED`, `INTEGRATION TESTED`, `DEPLOYED`, `VERIFIED LIVE`. Never claim a level not actually run.
- **Precedence when sources disagree:** (1) the assessment PDF, (2) the owner's continuation brief, (3) `ENGINEERING_SPEC_V3.md`, (4) earlier chat outputs.
- **Clock rule:** Hours (`H0`, `H7`, ...) are elapsed wall-clock hours since `T0`, the moment the 48-hour assessment clock started. `T0 = ________` (owner fills in). `Deadline = T0 + 48 h = ________`. The 32-hour development target ends at `H32` (code freeze). Open risk: the plan has 48 elapsed hours of work and no sleep (see risk `R-01`).

## 4. Execution Roadmap (32-hour development target)

Gates are pass or fail. A missed gate triggers the fallback in section 14, not more effort.

| Phase | Hours | Content | Gate (deadline) |
| --- | --- | --- | --- |
| P0 | H0-3:30 | Human track: `T-000` repo (25 min), then cloud setup (section 11). Agent track from H0:25: Antigravity #1 builds `T-001`, Codex #1 builds `T-002`. | none |
| P1 | H3:30-7 | Deploy skeleton, MCP ping from `claude.ai`, DB-backed MCP credentials and `whoami`, OAuth with cookie session through the `/api` proxy, `/me`, token refresh. | `G1a` (H4:30): deployed `/mcp` with ping, connected from `claude.ai`. `G1` (H7): both accounts sign in on prod, `whoami` correct per key, cookie flags verified, MCP mount suite passes. |
| P2 | H7-13 | Real CRUD, gateway, locking with fencing, all-day and cancelled handling, any-user edit and delete, 409 contract, `/slots/suggest`, redeploy. | `G2` (H13): smoke and race scripts pass on prod (`AT-02` to `AT-07`). Contract freezes. |
| P3 | H13-21 | Frontend: calendar, badges, modal, conflict banner, polling, all-day row, `next_day_alternatives`, reauth redirect and expiry warning. | `G3` (H21): `AT-11` web parts |
| P4 | H13-23 | MCP tools, `SKILL.md`, server instructions, connector docs. | `G4` (H23): `AT-09`, `AT-10` by typed prompts |
| P5 | H23-29 | Full AT run, voice runs, security pass, cold-start timing. | `G5` (H29): `AT-01` to `AT-13` recorded |
| P6 | H29-32 | README, report draft, code freeze. | `G6` (H32): tag `v1.0-freeze` |
| Tail | H32-48 | H32-38 dry runs (fix blockers only). H38-42 final report. H42-46 record the video (warm all services, both users re-sign-in the day before). H46-48 submit and buffer. | Submission |

## 10. Mandatory Assessment Deliverables (PDF Section 5)

- [ ] **1. GitHub repo (public):** frontend, backend including MCP, `SKILL.md`, comprehensive `README.md` with setup, `.env.example` files, no secrets.
- [ ] **2. Live URLs:** Vercel frontend URL, backend/MCP HTTPS URL (`/mcp`), instructions for adding the custom connector and Skill in `claude.ai`.
- [ ] **3. Reviewer demo access:** how to inspect the live frontend. Reviewers who are not test users cannot sign in, so the video is the proof for both accounts. Never send passwords. Document the Testing-mode 7-day token limit.
- [ ] **4. AI Code Evaluation & Testing Report (Markdown or PDF):** (a) which AI assistants were used and how they were prompted; (b) edge cases and bugs from AI-generated code and the fixes (timezones, token refresh, race conditions); (c) unit and integration test results for conflict detection and slot suggestion. Source material: `ERROR_LOG.md`, `TEST_REPORT.md`, the exact voice prompts used.
- [ ] **5. Split-screen video, 3 to 5 minutes, narrated:** Claude on the left, Google Calendar top-right, Vercel frontend bottom-right (no AI chat in that window). Must show: both accounts adding, editing and removing; at least one cross-user conflict resolved through an AI-suggested alternative; Calendar and website both updating accurately; manual conflict detection in the website.

## 14. Risks and Fallbacks

| ID | Risk | Fallback that still meets the PDF |
| --- | --- | --- |
| R-01 | Schedule: 48 elapsed hours with no sleep is not realistic. If the clock is already running, roughly 7 hours of sleep leaves about 41 hours, so the tail (testing, report, video) shrinks from 16 hours to about 9. | Record T0 now. Put the sleep block after G4. Cut P5 and P6 first (security pass depth, extra tests), never the `AT-02` to `AT-07` set, the three voice operations, or any mandatory deliverable. Keep a 2-hour submission buffer. |
| R-02 | MCP mount fails on Vercel (lifespan, host header, redirect, header access) | Two time-boxed fix attempts, 90 minutes maximum, then deploy `mcp_server/` as a separate project (or a container on Railway or Cloud Run) with `BACKEND_BASE_URL` pointing at the API. The backend and contract do not change. |
| R-03 | Vercel rewrite drops `Set-Cookie` or the 302 | Cross-site cookie mode (`SameSite=None; Secure`, CORS for the exact frontend origin), owner approval required. Record the demo in a browser that accepts third-party cookies (not Safari). |
| R-04 | Vercel Deployment Protection returns a login page to `claude.ai` | Turn protection off for the production domain, verify with unauthenticated curl at G1a. |
| R-05 | Request time exceeds the Vercel function limit (lock wait up to 5 s plus a 15 s lease) | Set `maxDuration` in the backend project config `[verify the Hobby limit]`. Reduce the retry window if needed. |
| R-06 | `claude.ai` connector or Skill upload unavailable on an account | Claude Desktop with a local stdio MCP server in `claude_desktop_config.json`. The `SKILL.md` workflow is also embedded in the MCP server instructions, so behaviour does not depend on Skill upload. |
| R-07 | Voice mode does not expose connectors | OS dictation (macOS Dictation or Windows Voice Typing) into the chat box. The PDF allows it. |
| R-08 | Refresh tokens expire after about 7 days in Testing mode | Both users sign in again the day before recording. Run `check_tokens.py` before dry run and recording. Stay in Testing mode. |
| R-09 | Cold start visible in the demo | External free pinger on `/health` every 5 minutes, plus a manual warm-up before recording. |
| R-10 | Bob's calendar list lacks the shared calendar, so `calendarList.get` fails | Bob accepts the share (`T-003` step 6). If it persists, insert the calendar into his list through the API at first login. |
| R-11 | `__Host-session` cookie behaves differently on `http://localhost` (Safari rejects Secure cookies there) | Use `SESSION_COOKIE_NAME=session` in local `.env` only `[verify]`. Develop in Chrome. |
| R-12 | AI-generated code has timezone or boundary bugs | The unit test list in master prompt section 8, plus the `AT-05` and `AT-06` cases. Ban `datetime.now()` without a timezone. |
| R-13 | A tool gets stuck in a loop | Two-attempt rule, then the Error Report goes to ChatGPT or Antigravity #3. |
| R-14 | Claude chat usage runs low on the Alice or Bob accounts | They are reserved from the start. If low, use Claude Desktop with the other key. |
| R-15 | Behind at a gate | Cut in this order: extra alternatives beyond 2, user-color polish, Day view polish (keep Week), `suggest_slots` as a separate tool. Never cut: conflict detection, the 409 contract, all three voice operations, two-user verification, any mandatory deliverable. |

## 15. Open Questions for the Owner

1. **T0 and deadline.** Has the 48-hour clock started? What is the timestamp? (Needed for section 0 and R-01.)
2. **D-07.** Confirm: transparency ignored, all-day events not editable by the app, delete allowed.
3. **C-1 to C-8.** Confirm each, or reject any.
4. **Tool quotas.** What are the real limits of Antigravity, Codex and ChatGPT? The allocation assumes small tasks and no tool being unlimited.
5. **Vercel project names.** Which two names? They go into the redirect URI and `vercel.json`.
6. **Who is Alice and who is Bob** (which Gmail account owns the calendar)?
7. **Git host and visibility.** Public GitHub is assumed from the PDF.

**Not verified by anyone yet:** the exact Vercel Python entrypoint and function limits; whether `Set-Cookie` passes the Vercel rewrite; whether `FastMCP` tools can read the incoming `Authorization` header in stateless mode; whether `claude.ai` voice mode lists custom connectors; whether Skill upload exists on your Claude plans; the exact current Testing-mode token lifetime.
