import type {
  CalendarEvent,
  ConflictResponse,
  CurrentUserResponse,
  EventPatchPayload,
  EventWritePayload,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly detail: string | null = null,
    public readonly conflict: ConflictResponse | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function parseBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function safeMessage(status: number, detail: string | null): string {
  if (status === 401 && detail === "reauth_required") return "Your Google session expired. Sign in again to continue.";
  if (status === 401) return "Your session has expired. Sign in again to continue.";
  if (status === 403) return "You do not have permission to make that change.";
  if (status === 404) return "That calendar event could not be found.";
  if (status === 422) return detail === "all_day_not_editable"
    ? "All-day events cannot be edited here. You can still delete them."
    : "Check the event details and try again.";
  if (status >= 500) return "The calendar service is temporarily unavailable. Try again shortly.";
  return "We couldn't complete that request. Please try again.";
}

function readConflict(body: unknown): ConflictResponse | null {
  if (typeof body !== "object" || body === null || !("error" in body) || body.error !== "conflict") return null;
  return body as ConflictResponse;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, credentials: "include" });
  if (!response.ok) {
    const body = await parseBody(response);
    const detail = typeof body === "object" && body !== null && "detail" in body && typeof body.detail === "string"
      ? body.detail
      : null;
    throw new ApiError(safeMessage(response.status, detail), response.status, detail, readConflict(body));
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}

export function getCurrentUser(): Promise<CurrentUserResponse> {
  return request<CurrentUserResponse>("/api/me");
}

export function logout(): Promise<void> {
  return request<void>("/api/auth/logout", { method: "POST" });
}

export function getCalendarEvents(start: string, end: string): Promise<CalendarEvent[]> {
  const query = new URLSearchParams({ start, end });
  return request<CalendarEvent[]>(`/api/events?${query.toString()}`);
}

export function createCalendarEvent(payload: EventWritePayload): Promise<CalendarEvent> {
  return request<CalendarEvent>("/api/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateCalendarEvent(eventId: string, payload: EventPatchPayload): Promise<CalendarEvent> {
  return request<CalendarEvent>(`/api/events/${encodeURIComponent(eventId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteCalendarEvent(eventId: string): Promise<void> {
  return request<void>(`/api/events/${encodeURIComponent(eventId)}`, { method: "DELETE" });
}
