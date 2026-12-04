import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { DateTime } from "luxon";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CalendarEvent, ConflictResponse, CurrentUserResponse } from "../lib/types";
import { ApiError, createCalendarEvent, deleteCalendarEvent, getCalendarEvents, updateCalendarEvent } from "../lib/api";
import { CalendarWorkspace } from "./CalendarWorkspace";

vi.mock("../lib/api", () => ({
  ApiError: class ApiError extends Error {
    constructor(message: string, public status: number, public detail: string | null = null, public conflict: ConflictResponse | null = null) { super(message); }
  },
  getCalendarEvents: vi.fn(),
  createCalendarEvent: vi.fn(),
  updateCalendarEvent: vi.fn(),
  deleteCalendarEvent: vi.fn(),
}));

const profile: CurrentUserResponse = {
  user: { email: "alice@example.test", name: "Alice" },
  calendar: { access_role: "writer", can_write: true },
  refresh_token_hours_remaining: 72,
};
const day = DateTime.now().setZone("Asia/Kolkata").plus({ days: 1 }).startOf("day");
const ownEvent: CalendarEvent = {
  id: "own-1", title: "Alice planning", description: "Design review",
  start: day.set({ hour: 10 }).toISO()!, end: day.set({ hour: 11 }).toISO()!,
  time_zone: "Asia/Kolkata", all_day: false, status: "confirmed",
  created_by: "alice@example.test", updated_by: "alice@example.test", is_mine: true,
};
const sharedEvent: CalendarEvent = {
  ...ownEvent, id: "shared-1", title: "Bob focus time", start: day.set({ hour: 12 }).toISO()!, end: day.set({ hour: 13 }).toISO()!,
  created_by: "bob@example.test", is_mine: false,
};
const conflict: ConflictResponse = {
  error: "conflict", message: "requested time conflicts with an existing calendar event",
  conflicts: [{ event_id: "shared-1", title: "Bob focus time", owner_name: "Bob", owner_email: "bob@example.test", start: sharedEvent.start, end: sharedEvent.end, all_day: false }],
  alternatives: [{ start: day.set({ hour: 14 }).toISO()!, end: day.set({ hour: 15 }).toISO()! }],
  insufficient_slots: false, next_day_alternatives: [],
};

function renderCalendar(events: CalendarEvent[] = [], onUnauthorized = vi.fn()) {
  return render(<CalendarWorkspace profile={profile} onUnauthorized={onUnauthorized} />);
}

beforeEach(() => {
  vi.mocked(getCalendarEvents).mockResolvedValue([]);
  vi.mocked(createCalendarEvent).mockResolvedValue(ownEvent);
  vi.mocked(updateCalendarEvent).mockResolvedValue(ownEvent);
  vi.mocked(deleteCalendarEvent).mockResolvedValue(undefined);
  vi.stubGlobal("confirm", vi.fn(() => true));
});

describe("shared calendar workspace", () => {
  it("offers month, week, and day views and distinguishes event owners", async () => {
    vi.mocked(getCalendarEvents).mockResolvedValue([ownEvent, sharedEvent]);
    renderCalendar();
    expect(await screen.findByText("Alice planning")).toBeInTheDocument();
    expect(screen.getByText("Bob focus time")).toBeInTheDocument();
    expect(screen.getAllByText("You").length).toBeGreaterThan(0);
    expect(screen.getByText("bob@example.test")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Month" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Week" }));
    expect(screen.getByRole("button", { name: "Week" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Day" }));
    expect(screen.getByRole("button", { name: "Day" })).toHaveAttribute("aria-pressed", "true");
  });

  it("validates the event time range and posts a valid create with IST offset", async () => {
    renderCalendar();
    fireEvent.click(screen.getByRole("button", { name: /new event/i }));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Team sync" } });
    fireEvent.change(screen.getByLabelText("Starts"), { target: { value: "2026-05-01T11:00" } });
    fireEvent.change(screen.getByLabelText("Ends"), { target: { value: "2026-05-01T10:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Create event" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("end time must be after");
    fireEvent.change(screen.getByLabelText("Ends"), { target: { value: "2026-05-01T12:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Create event" }));
    await waitFor(() => expect(createCalendarEvent).toHaveBeenCalledTimes(1));
    expect(createCalendarEvent).toHaveBeenCalledWith(expect.objectContaining({
      title: "Team sync", start: "2026-05-01T11:00:00+05:30", end: "2026-05-01T12:00:00+05:30", time_zone: "Asia/Kolkata",
    }));
    expect(await screen.findByRole("status")).toHaveTextContent("Event created.");
    expect(getCalendarEvents).toHaveBeenCalledTimes(2);
  });

  it("shows backend conflict owner and submits the chosen backend alternative", async () => {
    vi.mocked(createCalendarEvent)
      .mockRejectedValueOnce(new ApiError("conflict", 409, "conflict", conflict))
      .mockResolvedValueOnce(ownEvent);
    renderCalendar();
    fireEvent.click(screen.getByRole("button", { name: /new event/i }));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Team sync" } });
    fireEvent.click(screen.getByRole("button", { name: "Create event" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Bob");
    expect(screen.getByText(/Bob focus time/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Suggested time/ }));
    await waitFor(() => expect(createCalendarEvent).toHaveBeenCalledTimes(2));
    expect(createCalendarEvent).toHaveBeenLastCalledWith(expect.objectContaining({ start: conflict.alternatives[0].start, end: conflict.alternatives[0].end }));
    expect(await screen.findByRole("status")).toHaveTextContent("Event created.");
  });

  it("edits and deletes an event through the existing endpoints", async () => {
    vi.mocked(getCalendarEvents).mockResolvedValue([ownEvent]);
    renderCalendar();
    fireEvent.click(await screen.findByText("Alice planning"));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Updated planning" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(updateCalendarEvent).toHaveBeenCalledWith("own-1", expect.objectContaining({ title: "Updated planning" })));
    fireEvent.click(await screen.findByText("Alice planning"));
    fireEvent.click(screen.getByRole("button", { name: "Delete event" }));
    await waitFor(() => expect(deleteCalendarEvent).toHaveBeenCalledWith("own-1"));
    expect(window.confirm).toHaveBeenCalled();
  });

  it("treats all-day events as read-only while allowing deletion", async () => {
    vi.mocked(getCalendarEvents).mockResolvedValue([{ ...ownEvent, all_day: true, start: day.toISODate()!, end: day.plus({ days: 1 }).toISODate()! }]);
    renderCalendar();
    fireEvent.click(await screen.findByText("Alice planning"));
    expect(await screen.findByText(/All-day events are read-only/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete event" })).toBeInTheDocument();
  });

  it("redirects to reauthentication on an expired event API session", async () => {
    const onUnauthorized = vi.fn();
    vi.mocked(getCalendarEvents).mockRejectedValue(new ApiError("expired", 401, "reauth_required"));
    renderCalendar([], onUnauthorized);
    await waitFor(() => expect(onUnauthorized).toHaveBeenCalledOnce());
  });
});
