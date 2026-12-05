import { useCallback, useMemo, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import type { CalendarApi, DatesSetArg, EventClickArg, EventContentArg, DateSelectArg } from "@fullcalendar/core";
import type { DateClickArg } from "@fullcalendar/interaction";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import luxonPlugin from "@fullcalendar/luxon3";
import { DateTime } from "luxon";
import { ApiError, createCalendarEvent, deleteCalendarEvent, updateCalendarEvent } from "../lib/api";
import type { CalendarEvent, ConflictResponse, CurrentUserResponse, EventWritePayload } from "../lib/types";
import { useCalendarEvents } from "../hooks/useCalendarEvents";
import { EventDialog } from "./EventDialog";

const TIME_ZONE = "Asia/Kolkata";
const PLUGINS = [dayGridPlugin, timeGridPlugin, interactionPlugin, luxonPlugin];
type DialogState = { event: CalendarEvent | null; start: string; end: string };
type Props = { profile: CurrentUserResponse; onUnauthorized: () => void };

function makeDateTime(date: Date, allDay: boolean, dateStr?: string): DateTime {
  const value = dateStr
    ? DateTime.fromISO(dateStr, { zone: TIME_ZONE, setZone: true }).setZone(TIME_ZONE)
    : DateTime.fromJSDate(date, { zone: TIME_ZONE });
  return allDay ? value.set({ hour: 9, minute: 0, second: 0, millisecond: 0 }) : value;
}

function isoWithOffset(value: DateTime): string {
  return value.toISO({ suppressMilliseconds: true }) ?? value.toUTC().toISO()!;
}

function eventOwner(event: CalendarEvent): string {
  if (event.is_mine) return "You";
  const email = event.created_by;
  return email && email !== "external" ? email : "Shared calendar member";
}

function renderEvent(info: EventContentArg) {
  const event = info.event.extendedProps.calendarEvent as CalendarEvent | undefined;
  return (
    <div className="calendar-event-content">
      {info.timeText && <span className="calendar-event-time">{info.timeText}</span>}
      <span className="calendar-event-title">{info.event.title}</span>
      {event && <span className="calendar-event-owner">{event.is_mine ? "You" : eventOwner(event)}</span>}
    </div>
  );
}

export function CalendarWorkspace({ profile, onUnauthorized }: Props) {
  const calendarRef = useRef<FullCalendar | null>(null);
  const [viewTitle, setViewTitle] = useState("");
  const [activeView, setActiveView] = useState("dayGridMonth");
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [conflict, setConflict] = useState<ConflictResponse | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const { events, loading, refreshing, error, setRange, refresh } = useCalendarEvents(onUnauthorized);
  const canWrite = profile.calendar.can_write;

  const calendarEvents = useMemo(() => events.map((event) => ({
    id: event.id,
    title: event.title || "Untitled event",
    start: event.start,
    end: event.end,
    allDay: event.all_day,
    classNames: [event.is_mine ? "event-mine" : "event-shared"],
    extendedProps: { calendarEvent: event },
  })), [events]);

  const onDatesSet = useCallback((info: DatesSetArg) => {
    setViewTitle(info.view.title);
    setActiveView(info.view.type);
    setRange({ start: info.startStr, end: info.endStr });
  }, [setRange]);

  const openNew = useCallback((start: string, end: string) => {
    setConflict(null);
    setMutationError(null);
    setNotice(null);
    setDialog({ event: null, start, end });
  }, []);

  const onDateClick = useCallback((info: DateClickArg) => {
    if (!canWrite) return;
    const startDate = makeDateTime(info.date, info.allDay, info.dateStr);
    openNew(isoWithOffset(startDate), isoWithOffset(startDate.plus({ hours: 1 })));
  }, [canWrite, openNew]);

  const onSelect = useCallback((info: DateSelectArg) => {
    if (!canWrite) return;
    const start = makeDateTime(info.start, info.allDay, info.startStr);
    const end = info.allDay ? start.plus({ hours: 1 }) : DateTime.fromISO(info.endStr, { zone: TIME_ZONE, setZone: true }).setZone(TIME_ZONE);
    openNew(isoWithOffset(start), isoWithOffset(end));
    info.view.calendar.unselect();
  }, [canWrite, openNew]);

  const onEventClick = useCallback((info: EventClickArg) => {
    const event = info.event.extendedProps.calendarEvent as CalendarEvent | undefined;
    if (!event) return;
    setConflict(null);
    setMutationError(null);
    setNotice(null);
    setDialog({ event, start: event.start, end: event.end });
  }, []);

  function navigate(action: "today" | "prev" | "next") {
    const api: CalendarApi | undefined = calendarRef.current?.getApi();
    if (!api) return;
    api[action]();
  }

  function changeView(view: "dayGridMonth" | "timeGridWeek" | "timeGridDay") {
    calendarRef.current?.getApi().changeView(view);
    setActiveView(view);
  }

  async function saveEvent(payload: EventWritePayload, event: CalendarEvent | null) {
    setSaving(true);
    setMutationError(null);
    setConflict(null);
    try {
      if (event) await updateCalendarEvent(event.id, payload);
      else await createCalendarEvent(payload);
      await refresh();
      setDialog(null);
      setNotice(event ? "Event updated." : "Event created.");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        onUnauthorized();
      } else if (cause instanceof ApiError && cause.conflict) {
        setConflict(cause.conflict);
      } else {
        setMutationError(cause instanceof Error ? cause.message : "Unable to save this event.");
      }
    } finally {
      setSaving(false);
    }
  }

  async function removeEvent(event: CalendarEvent) {
    if (!window.confirm(`Delete “${event.title || "Untitled event"}”? This cannot be undone.`)) return;
    setDeleting(true);
    setMutationError(null);
    try {
      await deleteCalendarEvent(event.id);
      await refresh();
      setDialog(null);
      setConflict(null);
      setNotice("Event deleted.");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      else setMutationError(cause instanceof Error ? cause.message : "Unable to delete this event.");
    } finally {
      setDeleting(false);
    }
  }

  const refreshHours = profile.refresh_token_hours_remaining;
  const expiryWarning = refreshHours !== null && refreshHours <= 24;
  const eventCountLabel = `${events.length} ${events.length === 1 ? "event" : "events"}`;

  return (
    <section className="mt-8 space-y-5" aria-label="Shared calendar workspace">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-forest">Shared calendar · Asia/Kolkata</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-[-0.04em] text-ink sm:text-4xl">Make room for what matters.</h1>
          <p className="mt-2 text-sm text-muted">See everyone’s plans in one place, all times shown in IST.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => void refresh()} disabled={refreshing} className="min-h-10 rounded-xl border border-line bg-white px-4 text-sm font-semibold text-ink hover:bg-canvas focus:outline-none focus:ring-2 focus:ring-forest disabled:opacity-60" aria-label="Refresh calendar events">
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
          {canWrite && <button type="button" onClick={() => {
            const start = DateTime.now().setZone(TIME_ZONE).set({ hour: 9, minute: 0, second: 0, millisecond: 0 });
            openNew(isoWithOffset(start), isoWithOffset(start.plus({ hours: 1 })));
          }} className="min-h-10 rounded-xl bg-forest px-4 text-sm font-semibold text-white hover:bg-[#20563f] focus:outline-none focus:ring-2 focus:ring-forest focus:ring-offset-2">+ New event</button>}
        </div>
      </div>

      {expiryWarning && <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">Your Google session may need renewal in {Math.ceil(refreshHours)} hours. If it expires, sign in again to continue.</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">{notice}</div>}
      {error && <div className="flex flex-col gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 sm:flex-row sm:items-center sm:justify-between"><span role="alert">{error} Calendar data already loaded is still shown.</span><button type="button" onClick={() => void refresh()} className="w-fit rounded-lg border border-red-300 px-3 py-1.5 font-semibold hover:bg-red-100">Retry</button></div>}

      <div className="rounded-3xl border border-line bg-white p-3 shadow-card sm:p-5">
        <div className="mb-4 flex flex-col gap-3 border-b border-line px-1 pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => navigate("today")} className="rounded-lg border border-line px-3 py-2 text-sm font-semibold text-ink hover:bg-canvas">Today</button>
            <button type="button" onClick={() => navigate("prev")} aria-label="Previous date range" className="grid h-9 w-9 place-items-center rounded-lg border border-line text-lg text-ink hover:bg-canvas">‹</button>
            <button type="button" onClick={() => navigate("next")} aria-label="Next date range" className="grid h-9 w-9 place-items-center rounded-lg border border-line text-lg text-ink hover:bg-canvas">›</button>
            <h2 className="ml-1 min-w-[9rem] text-lg font-semibold text-ink" aria-live="polite">{viewTitle || "Calendar"}</h2>
          </div>
          <div className="flex rounded-xl bg-canvas p-1" role="group" aria-label="Calendar view">
            {([ ["dayGridMonth", "Month"], ["timeGridWeek", "Week"], ["timeGridDay", "Day"] ] as const).map(([view, label]) => (
              <button key={view} type="button" aria-pressed={activeView === view} onClick={() => changeView(view)} className={`rounded-lg px-3 py-2 text-sm font-semibold transition ${activeView === view ? "bg-white text-forest shadow-sm" : "text-muted hover:text-ink"}`}>{label}</button>
            ))}
          </div>
        </div>
        <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2 px-1 text-xs text-muted" aria-label="Event owners">
          <span className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-forest" /> Your events</span>
          <span className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-indigo-500" /> Shared member events</span>
          <span className="ml-auto">{loading ? "Loading events…" : eventCountLabel}</span>
        </div>
        {events.length === 0 && !loading && !error && <p className="mb-3 rounded-xl bg-canvas px-4 py-3 text-center text-sm text-muted">No events in this date range. Select a time or create a new event.</p>}
        <div className="calendar-shell">
          <FullCalendar
            ref={calendarRef}
            plugins={PLUGINS}
            initialView="dayGridMonth"
            timeZone={TIME_ZONE}
            locale="en-gb"
            firstDay={1}
            nowIndicator
            selectable={canWrite}
            selectMirror
            dayMaxEvents
            height="auto"
            events={calendarEvents}
            datesSet={onDatesSet}
            dateClick={onDateClick}
            select={onSelect}
            eventClick={onEventClick}
            eventContent={renderEvent}
            eventTimeFormat={{ hour: "numeric", minute: "2-digit", meridiem: "short" }}
            slotMinTime="09:00:00"
            slotMaxTime="18:00:00"
            slotDuration="00:30:00"
            allDayText="All day · IST"
            headerToolbar={false}
          />
        </div>
      </div>

      <p className="text-center text-xs text-muted">Calendar data refreshes every {Math.round((Number(import.meta.env.VITE_CALENDAR_POLL_INTERVAL_MS) || 5_000) / 1_000)} seconds. Times are in Asia/Kolkata.</p>

      {dialog && <EventDialog key={dialog.event?.id ?? "new-event"} event={dialog.event} initialStart={dialog.start} initialEnd={dialog.end} canWrite={canWrite} saving={saving} deleting={deleting} error={mutationError} conflict={conflict} onClose={() => { if (!saving && !deleting) setDialog(null); }} onSave={saveEvent} onDelete={removeEvent} />}
    </section>
  );
}
