# Deployment Preparation

The application uses two Vercel projects: FastAPI under `backend/` and Vite under `frontend/`. MongoDB Atlas stores application state; Google Calendar remains the event source of truth. Deployment and live verification are not complete on the current integration branch.

## Current project state

- Backend project: `shared-calendar-backend`, FastAPI preset, project root `.`, with Git repository not connected. Its production alias is `https://shared-calendar-backend-ten.vercel.app`.
- Frontend project: `shared-calendar-frontend`, created with root `frontend`, Vite preset, install `npm ci`, build `npm run build`, output `dist`. It is not Git-connected, not deployed, and has no verified production URL.
- The deployed backend alias responds to `/health`, but its `/openapi.json` exposes only `/health`. It is not the integrated backend build.
- The frontend rewrite in `frontend/vercel.json` currently targets the backend alias above.
- The backend Vercel production environment listing currently contains only the names `MCP_ALLOWED_HOSTS` and `CALENDAR_TZ`. Their values were not inspected. Required environment variables are not fully configured.

## Required secure configuration

Use `backend/.env.example` as the authoritative list of variable names. Configure values in the appropriate Vercel project environment settings; never put values in Git, a deployment command, a URL, or chat. Review existing production values before replacing anything.

The backend requires `APP_ENV`, `MONGODB_URI`, `MONGODB_DB`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_REDIRECT_URI`, `FRONTEND_ORIGIN`, `FERNET_KEY`, `MCP_KEY_PEPPER`, `SHARED_CALENDAR_ID`, `CALENDAR_TZ`, `ALLOWED_EMAILS`, `SESSION_TTL_HOURS`, `SESSION_COOKIE_NAME`, `MCP_ALLOWED_HOSTS`, `MCP_MAX_REQUEST_BODY_BYTES`, `WORKDAY_START`, `WORKDAY_END`, `SLOT_GRID_MINUTES`, `LOCK_LEASE_SECONDS`, and `GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS`.

For production, set `MCP_ALLOWED_HOSTS` to the exact backend hostname used by the MCP connector; do not use `*`. Configure Google OAuth redirect URI and frontend origin only after the final frontend domain is known and registered in Google Cloud. Keep `MONGODB_TEST_URI` and `T010_*` live-test settings local to the dedicated test environment; they are not production substitutes.

## Build and deployment sequence

1. Provision the dedicated Atlas test database and disposable shared calendar with dedicated Alice/Bob assessment accounts.
2. Configure and verify OAuth consent, required scopes, allow-listed test users, shared-calendar roles, frontend origin, and callback URI.
3. Enter the reviewed backend production values through Vercel's secure project settings. Confirm the exact backend allowed host.
4. Connect both projects to the intended repository and branch only after ensuring that connection will not trigger an unapproved production deployment. Keep backend root `backend/` and frontend root `frontend/` for monorepo Git deployments.
5. Run local backend/frontend checks. Before running either production command below, present the exact target project, commit, expected public impact, and risk to the owner and wait for explicit authorization:

   ```powershell
   cd backend
   vercel --prod
   cd ..\frontend
   vercel --prod
   ```

6. After authorization and successful deployment, verify the actual URLs, `/health`, deployed `/openapi.json` route set, OAuth callback/cookie behavior, frontend routing, `/mcp` bearer authentication, and all expected tools. A Ready build alone is not live verification.
7. Run live smoke/race and Alice/Bob acceptance only against the dedicated test calendar and separate test database. Review cleanup/event IDs and confirm no unrelated event can be touched.

No production environment values were changed and no deployment was published during the current G2 work. See [`G2_EXECUTION_REPORT.md`](G2_EXECUTION_REPORT.md) for exact verified status and missing prerequisites.
