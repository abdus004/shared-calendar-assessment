# T-007 Frontend Skeleton Handoff

## Status

**LOCALLY TESTED** — the frontend skeleton is implemented and the frontend test, TypeScript, and production build checks pass. The implementation was committed and pushed on `feat/frontend-skeleton`; no deployment was performed.

## Implemented

- Vite + React 18 + TypeScript application with Tailwind CSS and Vitest.
- Responsive sign-in, session loading, signed-out, authenticated, logout, and retryable error states.
- Typed API client uses the existing backend contracts: `GET /api/me`, `GET /api/auth/google/login`, and `POST /api/auth/logout`.
- Session requests include browser credentials. User name/email and calendar role/write permission are displayed only from `/api/me` data.
- Vercel rewrite forwards `/api/*` to `https://shared-calendar-backend-ten.vercel.app/api/*`, retaining the API path; query strings are forwarded by the rewrite.
- Vite development server proxies `/api` to `http://localhost:8000`.
- No calendar editing, polling, MCP, chatbot, or assistant interface was added.

## Files in this task

- `frontend/index.html`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/postcss.config.js`
- `frontend/tailwind.config.js`
- `frontend/tsconfig.json`
- `frontend/vercel.json`
- `frontend/vite.config.ts`
- `frontend/src/App.tsx`
- `frontend/src/App.test.tsx`
- `frontend/src/main.tsx`
- `frontend/src/index.css`
- `frontend/src/components/BrandMark.tsx`
- `frontend/src/components/ErrorView.tsx`
- `frontend/src/components/LoadingView.tsx`
- `frontend/src/components/SessionWorkspace.tsx`
- `frontend/src/components/SignInView.tsx`
- `frontend/src/hooks/useSession.ts`
- `frontend/src/lib/api.ts`
- `frontend/src/lib/types.ts`
- `frontend/src/test/setup.ts`
- `docs/handoffs/HANDOFF-codex-frontend.md`

The existing `frontend/.env.example` was not changed. The pre-existing untracked `backend/.gitignore` was not changed or staged.

## Verification

Run from `frontend/`:

- `npm install --no-audit --no-fund` — installed 255 packages.
- `npm test -- --reporter=dot` — **7 passed**.
- `npm run typecheck` — passed (`tsc --noEmit`).
- `npm run build` — passed; Vite emitted the production bundle.

No lint script or lint configuration exists, so lint was not run. `git diff --cached --check` passed before the implementation commit. Tests use mocked `/api/me` and logout responses; no live authentication or deployment was performed.

## Configuration and limitations

- For local API integration, run the backend at `http://localhost:8000`; Vite forwards `/api` there. No frontend secret or custom environment variable is required.
- The production backend origin is configured in `frontend/vercel.json`; update it if the backend domain changes.
- Vercel frontend project creation and deployment remain outstanding.
- Live Google sign-in, production proxy routing, and browser session behavior have not been integration tested.
- The authenticated screen is a frontend foundation only; the calendar interface is intentionally deferred.

## Git and next steps

- Base branch: `origin/feat/google-oauth` at `8e90e54d5d71970486dea024e2a372a25c603e01`.
- Working branch: `feat/frontend-skeleton`.
- Implementation commit: `c33820d3a6c480f0e8ae5be24fcc3f6aa10c5fd8` (`feat(frontend): add React frontend skeleton and session UI`).
- Push verification: `git ls-remote origin refs/heads/feat/frontend-skeleton` returned `c33820d3a6c480f0e8ae5be24fcc3f6aa10c5fd8` for the branch immediately after the implementation push.
- The handoff verification update is a documentation-only follow-up commit on the same branch; it does not change frontend implementation files.
- Next: hand off to the owner for review and the next task-board assignment. Do not deploy as part of T-007.
