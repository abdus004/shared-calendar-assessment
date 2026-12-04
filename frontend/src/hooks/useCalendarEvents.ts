import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getCalendarEvents } from "../lib/api";
import type { CalendarEvent } from "../lib/types";

export type EventRange = { start: string; end: string };
const DEFAULT_POLL_MS = 5_000;

function pollInterval(): number {
  const configured = Number(import.meta.env.VITE_CALENDAR_POLL_INTERVAL_MS);
  return Number.isFinite(configured) && configured >= 3_000 && configured <= 60_000 ? configured : DEFAULT_POLL_MS;
}

export function useCalendarEvents(onUnauthorized: () => void) {
  const [range, setRange] = useState<EventRange | null>(null);
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);
  const rerun = useRef(false);
  const latestRange = useRef<EventRange | null>(null);
  const generation = useRef(0);
  const unauthorizedRef = useRef(onUnauthorized);

  useEffect(() => { unauthorizedRef.current = onUnauthorized; }, [onUnauthorized]);
  useEffect(() => {
    latestRange.current = range;
    generation.current += 1;
  }, [range]);

  const updateRange = useCallback((next: EventRange) => {
    setRange((previous) => previous?.start === next.start && previous.end === next.end ? previous : next);
  }, []);

  const load = useCallback(async (force = false) => {
    if (!latestRange.current) return;
    if (inFlight.current) {
      if (force) rerun.current = true;
      return;
    }
    inFlight.current = true;
    setRefreshing(true);
    try {
      do {
        rerun.current = false;
        const requestedRange = latestRange.current;
        if (!requestedRange) break;
        const requestGeneration = generation.current;
        try {
          const result = await getCalendarEvents(requestedRange.start, requestedRange.end);
          if (requestGeneration === generation.current) {
            setEvents(result.filter((event) => event.status !== "cancelled"));
            setError(null);
          } else rerun.current = true;
        } catch (cause) {
          if (cause instanceof ApiError && cause.status === 401) {
            unauthorizedRef.current();
            return;
          }
          if (requestGeneration === generation.current) {
            setError(cause instanceof Error ? cause.message : "Unable to load calendar events.");
          } else rerun.current = true;
        }
      } while (rerun.current);
    } finally {
      inFlight.current = false;
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    if (!range) return;
    void load(true);
    const timer = window.setInterval(() => void load(false), pollInterval());
    return () => window.clearInterval(timer);
  }, [range, load]);

  return { events, loading, refreshing, error, setRange: updateRange, refresh: () => load(true) };
}
