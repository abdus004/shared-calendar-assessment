import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, createCalendarEvent, deleteCalendarEvent, getCalendarEvents, updateCalendarEvent } from "./api";

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("calendar API client", () => {
  it("lists events with the requested interval and browser credentials", async () => {
    vi.mocked(fetch).mockResolvedValue(response([]));
    await getCalendarEvents("2026-05-01T00:00:00+05:30", "2026-06-01T00:00:00+05:30");
    expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/^\/api\/events\?/), { credentials: "include" });
    const url = String(vi.mocked(fetch).mock.calls[0][0]);
    expect(url).toContain("start=2026-05-01T00%3A00%3A00%2B05%3A30");
    expect(url).toContain("end=2026-06-01T00%3A00%3A00%2B05%3A30");
  });

  it("uses the exact create, patch, and delete routes and methods", async () => {
    const payload = { title: "Sync", description: null, start: "2026-05-01T10:00:00+05:30", end: "2026-05-01T11:00:00+05:30", time_zone: "Asia/Kolkata" };
    vi.mocked(fetch).mockResolvedValueOnce(response({ id: "event/1" })).mockResolvedValueOnce(response({ id: "event/1" })).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await createCalendarEvent(payload);
    await updateCalendarEvent("event/1", { title: "Updated" });
    await deleteCalendarEvent("event/1");
    expect(fetch).toHaveBeenNthCalledWith(1, "/api/events", expect.objectContaining({ method: "POST", credentials: "include", body: JSON.stringify(payload) }));
    expect(fetch).toHaveBeenNthCalledWith(2, "/api/events/event%2F1", expect.objectContaining({ method: "PATCH", credentials: "include", body: JSON.stringify({ title: "Updated" }) }));
    expect(fetch).toHaveBeenNthCalledWith(3, "/api/events/event%2F1", expect.objectContaining({ method: "DELETE", credentials: "include" }));
  });

  it("parses a typed 409 conflict without exposing arbitrary provider details", async () => {
    vi.mocked(fetch).mockResolvedValue(response({ error: "conflict", message: "requested time conflicts", conflicts: [{ event_id: "1", title: "Hold", owner_name: "Bob", owner_email: "bob@example.test", start: "2026-05-01T10:00:00+05:30", end: "2026-05-01T11:00:00+05:30", all_day: false }], alternatives: [], insufficient_slots: true }, 409));
    try {
      await createCalendarEvent({ title: "X", description: null, start: "a", end: "b", time_zone: "Asia/Kolkata" });
      throw new Error("expected conflict");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ status: 409, message: "We couldn't complete that request. Please try again.", conflict: { conflicts: [{ owner_name: "Bob" }] } });
    }
  });
});
