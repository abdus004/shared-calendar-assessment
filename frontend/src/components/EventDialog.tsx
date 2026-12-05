import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { DateTime } from "luxon";
import type { CalendarEvent, ConflictResponse, EventWritePayload, TimeAlternative } from "../lib/types";

const CALENDAR_TZ = "Asia/Kolkata";
type Props = {
  event: CalendarEvent | null;
  initialStart: string;
  initialEnd: string;
  canWrite: boolean;
  saving: boolean;
  deleting: boolean;
  error: string | null;
  conflict: ConflictResponse | null;
  onClose: () => void;
  onSave: (payload: EventWritePayload, event: CalendarEvent | null) => Promise<void>;
  onDelete: (event: CalendarEvent) => Promise<void>;
};

function inputValue(value: string, allDay: boolean): string {
  const parsed = allDay
    ? DateTime.fromISO(value, { zone: CALENDAR_TZ }).set({ hour: 9, minute: 0 })
    : DateTime.fromISO(value, { zone: CALENDAR_TZ });
  return parsed.toFormat("yyyy-LL-dd'T'HH:mm");
}

function fromInput(value: string): string | null {
  const parsed = DateTime.fromFormat(value, "yyyy-LL-dd'T'HH:mm", { zone: CALENDAR_TZ });
  return parsed.isValid ? parsed.toISO({ suppressMilliseconds: true }) : null;
}

function formatRange(start: string, end: string, allDay = false): string {
  const from = DateTime.fromISO(start, { zone: CALENDAR_TZ });
  const to = DateTime.fromISO(end, { zone: CALENDAR_TZ });
  if (!from.isValid || !to.isValid) return `${start} – ${end}`;
  if (allDay) return `${from.toFormat('ccc, d LLL')} – ${to.minus({ days: 1 }).toFormat('ccc, d LLL')} (IST)`;
  return `${from.toFormat('ccc, d LLL · h:mm a')} – ${to.toFormat('h:mm a')} IST`;
}

function ConflictPanel({ conflict, onChoose }: { conflict: ConflictResponse; onChoose: (slot: TimeAlternative) => void }) {
  const options = [
    ...conflict.alternatives.map((slot) => ({ slot, label: "Suggested time" })),
    ...(conflict.next_day_alternatives ?? []).map((slot) => ({ slot, label: "Next-day option" })),
  ];
  return (
    <section className="mt-5 rounded-2xl border border-amber-300 bg-amber-50 p-4" aria-labelledby="conflict-heading" role="alert">
      <h3 id="conflict-heading" className="font-semibold text-amber-950">That time is already booked</h3>
      <ul className="mt-3 space-y-2 text-sm text-amber-950">
        {conflict.conflicts.map((item) => (
          <li key={`${item.event_id}-${item.start}`}>
            <strong>{item.title || "Busy event"}</strong> · {item.owner_name || item.owner_email || "Shared calendar member"} · {formatRange(item.start, item.end, item.all_day)}
          </li>
        ))}
      </ul>
      {options.length > 0 ? (
        <div className="mt-4">
          <p className="text-sm font-semibold text-amber-950">Choose an available time</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {options.map(({ slot, label }, index) => (
              <button key={`${slot.start}-${index}`} type="button" onClick={() => onChoose(slot)} className="rounded-lg border border-amber-400 bg-white px-3 py-2 text-sm font-medium text-amber-950 hover:bg-amber-100 focus:outline-none focus:ring-2 focus:ring-amber-600">
                {label}: {formatRange(slot.start, slot.end)}
              </button>
            ))}
          </div>
        </div>
      ) : <p className="mt-3 text-sm text-amber-950">No alternative times were returned for this day. Try another date.</p>}
      {conflict.insufficient_slots && <p className="mt-3 text-xs text-amber-900">The backend could not find enough same-day options.</p>}
    </section>
  );
}

export function EventDialog({ event, initialStart, initialEnd, canWrite, saving, deleting, error, conflict, onClose, onSave, onDelete }: Props) {
  const allDay = event?.all_day ?? false;
  const [title, setTitle] = useState(event?.title ?? "");
  const [description, setDescription] = useState(event?.description ?? "");
  const [start, setStart] = useState(inputValue(event?.start ?? initialStart, allDay));
  const [end, setEnd] = useState(inputValue(event?.end ?? initialEnd, allDay));
  const [validation, setValidation] = useState<string | null>(null);

  useEffect(() => {
    function onKey(eventKey: KeyboardEvent) {
      if (eventKey.key === "Escape" && !saving && !deleting) onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [deleting, onClose, saving]);

  async function submit(eventSubmit: FormEvent<HTMLFormElement>) {
    eventSubmit.preventDefault();
    setValidation(null);
    const cleanTitle = title.trim();
    const startIso = fromInput(start);
    const endIso = fromInput(end);
    if (!cleanTitle) return setValidation("Enter an event title.");
    if (!startIso || !endIso) return setValidation("Enter a valid date and time in Asia/Kolkata.");
    if (DateTime.fromISO(endIso).toMillis() <= DateTime.fromISO(startIso).toMillis()) {
      return setValidation("The end time must be after the start time.");
    }
    await onSave({ title: cleanTitle, description: description.trim() || null, start: startIso, end: endIso, time_zone: CALENDAR_TZ }, event);
  }

  async function chooseAlternative(slot: TimeAlternative) {
    const startIso = fromInput(start);
    const endIso = fromInput(end);
    if (!title.trim() || !startIso || !endIso) {
      setValidation("Complete the event details before choosing a time.");
      return;
    }
    await onSave({ title: title.trim(), description: description.trim() || null, start: slot.start, end: slot.end, time_zone: CALENDAR_TZ }, event);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/45 p-0 sm:items-center sm:p-5" onMouseDown={(e) => { if (e.target === e.currentTarget && !saving && !deleting) onClose(); }}>
      <section role="dialog" aria-modal="true" aria-labelledby="event-dialog-title" className="max-h-[94vh] w-full max-w-xl overflow-y-auto rounded-t-3xl bg-white p-5 shadow-2xl sm:rounded-3xl sm:p-7">
        <header className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-forest">Asia/Kolkata · IST</p>
            <h2 id="event-dialog-title" className="mt-1 text-xl font-semibold text-ink">{event ? (allDay ? "All-day event" : "Edit event") : "New event"}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Close event dialog" className="rounded-lg px-3 py-2 text-sm text-muted hover:bg-canvas focus:outline-none focus:ring-2 focus:ring-forest" disabled={saving || deleting}>Close</button>
        </header>
        {allDay && <p className="mt-4 rounded-xl bg-canvas p-3 text-sm text-muted">All-day events are read-only here. You may delete this event.</p>}
        <form onSubmit={(e) => void submit(e)} className="mt-5 space-y-4">
          <label className="block text-sm font-medium text-ink">Title
            <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} maxLength={1024} required disabled={!canWrite || allDay || saving} className="mt-1.5 min-h-11 w-full rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-forest focus:ring-2 focus:ring-forest/20 disabled:bg-slate-50" />
          </label>
          <label className="block text-sm font-medium text-ink">Description
            <textarea value={description} onChange={(e) => setDescription(e.target.value)} maxLength={8192} rows={3} disabled={!canWrite || allDay || saving} className="mt-1.5 w-full resize-y rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-forest focus:ring-2 focus:ring-forest/20 disabled:bg-slate-50" />
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block text-sm font-medium text-ink">Starts
              <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required disabled={!canWrite || allDay || saving} className="mt-1.5 min-h-11 w-full rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-forest focus:ring-2 focus:ring-forest/20 disabled:bg-slate-50" />
            </label>
            <label className="block text-sm font-medium text-ink">Ends
              <input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} required disabled={!canWrite || allDay || saving} className="mt-1.5 min-h-11 w-full rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-forest focus:ring-2 focus:ring-forest/20 disabled:bg-slate-50" />
            </label>
          </div>
          {validation && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{validation}</p>}
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
          {conflict && <ConflictPanel conflict={conflict} onChoose={(slot) => void chooseAlternative(slot)} />}
          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
            <div>{event && canWrite && <button type="button" disabled={deleting || saving} onClick={() => void onDelete(event)} className="rounded-xl px-4 py-2.5 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50">{deleting ? "Deleting…" : "Delete event"}</button>}</div>
            <div className="flex gap-2">
              <button type="button" onClick={onClose} disabled={saving || deleting} className="rounded-xl border border-line px-4 py-2.5 text-sm font-semibold text-ink hover:bg-canvas disabled:opacity-50">Cancel</button>
              {canWrite && !allDay && <button type="submit" disabled={saving || deleting} className="rounded-xl bg-forest px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#20563f] disabled:opacity-50">{saving ? "Saving…" : event ? "Save changes" : "Create event"}</button>}
            </div>
          </footer>
        </form>
      </section>
    </div>
  );
}
