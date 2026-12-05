import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getCalendarEvents } from "../lib/api";
import { useCalendarEvents } from "./useCalendarEvents";

vi.mock("../lib/api", () => ({
  ApiError: class ApiError extends Error {
    constructor(message: string, public status: number, public detail: string | null = null) { super(message); }
  },
  getCalendarEvents: vi.fn(),
}));

beforeEach(() => {
  vi.useRealTimers();
  vi.mocked(getCalendarEvents).mockResolvedValue([]);
});

describe("useCalendarEvents synchronization", () => {
  it("polls on the configured cadence without overlapping and clears its timer", async () => {
    vi.useFakeTimers();
    let resolveFirst: ((events: never[]) => void) | undefined;
    vi.mocked(getCalendarEvents).mockImplementationOnce(() => new Promise((resolve) => { resolveFirst = resolve; }));
    const { result, unmount } = renderHook(() => useCalendarEvents(vi.fn()));
    act(() => result.current.setRange({ start: "2026-05-01T00:00:00+05:30", end: "2026-06-01T00:00:00+05:30" }));
    expect(getCalendarEvents).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
    expect(getCalendarEvents).toHaveBeenCalledTimes(1);
    await act(async () => { resolveFirst?.([]); await Promise.resolve(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(getCalendarEvents).toHaveBeenCalledTimes(2);
    unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
    expect(getCalendarEvents).toHaveBeenCalledTimes(2);
  });

  it("refreshes immediately after a range changes while a request is in flight", async () => {
    vi.useFakeTimers();
    const resolvers: Array<(events: never[]) => void> = [];
    vi.mocked(getCalendarEvents).mockImplementation(() => new Promise((resolve) => resolvers.push(resolve)));
    const { result } = renderHook(() => useCalendarEvents(vi.fn()));
    act(() => result.current.setRange({ start: "a", end: "b" }));
    act(() => result.current.setRange({ start: "c", end: "d" }));
    expect(getCalendarEvents).toHaveBeenCalledTimes(1);
    await act(async () => { resolvers[0]?.([]); await Promise.resolve(); await Promise.resolve(); });
    expect(getCalendarEvents).toHaveBeenCalledTimes(2);
    expect(getCalendarEvents).toHaveBeenLastCalledWith("c", "d");
  });

  it("retains already loaded events when a refresh fails", async () => {
    const saved = [{ id: "kept", title: "Keep visible", status: "confirmed" }] as never[];
    vi.mocked(getCalendarEvents).mockResolvedValueOnce(saved).mockRejectedValueOnce(new Error("Network unavailable"));
    const { result } = renderHook(() => useCalendarEvents(vi.fn()));
    act(() => result.current.setRange({ start: "a", end: "b" }));
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    expect(result.current.events).toEqual(saved);
    await act(async () => { await result.current.refresh(); });
    expect(result.current.events).toEqual(saved);
    expect(result.current.error).toBe("Network unavailable");
  });
});
