# Shared Calendar MCP Connector

The backend mounts the stateless Streamable HTTP MCP endpoint at `/mcp`. Configure a Claude custom connector with the HTTPS origin of the deployed backend followed by `/mcp` and provide the issued user-scoped MCP bearer credential through Claude's connector authentication settings. Never put a bearer key in this document, source code, a URL, or a shared screenshot.

The credential resolves to one allow-listed, enabled user and is revalidated against MongoDB on every MCP request. The tools do not accept a user ID or email override. Issue and revoke keys using the backend key-management scripts and follow the repository's credential handling instructions.

## Registered tools

The server exposes `ping`, `whoami`, `get_current_time`, `list_events`, `create_event`, `update_event`, `delete_event`, and `suggest_slots`. The complete caller workflow and argument schemas are documented in [`skill/shared-calendar/SKILL.md`](../skill/shared-calendar/SKILL.md). Calendar operations delegate in-process to the existing FastAPI event and slot routes, which repeat authorization and apply the shared event service's validation, conflict checks, locks, and Google Calendar gateway.

## Local verification

Run the backend from `backend/` using the configured local environment. The test suite discovers the tools through `tools/list` and invokes them against a fake Google Calendar gateway; it does not require live Google credentials. Live deployment verification requires a deployed integration build, a dedicated test calendar, an issued test-user MCP credential, and the configured live MCP test variables. Do not run destructive smoke or race tests against a personal calendar.

The previously observed backend deployment is stale and does not include the integrated `/api/events` and database-backed MCP implementation. Do not configure Claude against that deployment for calendar operations until the integration branch has been deliberately deployed and its live OpenAPI and MCP behavior verified.

## Current production verification (2026-12-05)

The integrated backend is deployed at `https://shared-calendar-backend-ten.vercel.app` and the frontend at `https://shared-calendar-frontend-lovat.vercel.app`. Live checks verified the health and OpenAPI routes, and the frontend login proxy returns a Google authorization redirect with the frontend callback, state, and PKCE S256. A callback request without state reached backend validation and returned `oauth_state_invalid`. An unauthenticated `/mcp` initialize request returned HTTP 401. Authenticated MCP initialize, `tools/list`, and calls have not been verified because no dedicated test bearer credential is configured. Do not claim Claude is connected until a real authenticated tool call succeeds. See [`FINAL_COMPLETION_REPORT.md`](FINAL_COMPLETION_REPORT.md).
