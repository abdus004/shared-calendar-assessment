# Frontend calendar

The authenticated React app provides a shared calendar in month, week, and day views. All event times are displayed and entered in `Asia/Kolkata` (IST). Alice's own events and events created by other shared-calendar members use separate colors; event ownership comes from the backend's `is_mine` and `created_by` fields.

## Development

From `frontend/`:

```powershell
npm ci
npm run dev
```

Vite proxies `/api` to `http://localhost:8000`. Set `VITE_CALENDAR_POLL_INTERVAL_MS` in a local `.env` to configure event polling; accepted values are 3000–60000 milliseconds and the default is 5000. No Google token or backend secret belongs in frontend environment variables.

Useful checks:

```powershell
npm test -- --reporter=dot
npm run typecheck
npm run build
```

## API integration

The browser uses same-origin `/api` requests with `credentials: include`; Vercel's `vercel.json` rewrite forwards them to the backend. It calls `GET /api/me`, `GET /api/events?start&end`, `POST /api/events`, `PATCH /api/events/{id}`, `DELETE /api/events/{id}`, and uses the existing `/api/auth/google/login` and `/api/auth/logout` routes. Conflicts and alternatives are consumed from the backend's 409 response; the frontend does not calculate or invent available slots.

The event routes and Pydantic request models exist in the completed T-009 implementation on `feat/t011-locking-all-day-remediation`, but are absent from the requested `main` base (`703be7a43c43bea27998f198cdd43a07f071857b`). This T-012 branch does not add backend routes. For end-to-end event flows, integrate the T-009 backend before running against a local backend. G2 live acceptance remains outstanding.

All-day events are displayed as read-only; existing backend policy allows delete but rejects all-day edits. The UI creates timed events only. If the session expires, the UI asks the user to sign in again through the backend's Google OAuth flow.
