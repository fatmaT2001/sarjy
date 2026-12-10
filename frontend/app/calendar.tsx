"use client";

import { useEffect, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import type { EventContentArg } from "@fullcalendar/core";
import { useDataChannel } from "@livekit/components-react";
import { Check, ChevronLeft, ChevronRight, Circle, CircleCheck, X } from "lucide-react";
import { api, describeError, type CalendarEvent } from "@/lib/api";
import { Skeleton } from "./skeleton";
import { useToast } from "./toast";

const views = [["timeGridDay", "Day"], ["timeGridWeek", "Week"], ["dayGridMonth", "Month"]] as const;

// How long a new or changed event glows after Sarjy touches it.
const GLOW_MS = 2200;

// The calendar's width limits when dragged, so the chat always keeps room.
const MIN_WIDTH = 340;
const MAX_SHARE = 0.6;

function EventContent({ event, timeText }: EventContentArg) {
  const { kind, done } = event.extendedProps;
  return <div className="calendar-event" dir="auto">
    {kind === "task" && <span className="calendar-task-mark" aria-label={done ? "Done task" : "Task"}>{done ? <CircleCheck size={11} /> : <Circle size={11} />}</span>}
    <span className="calendar-event-title">{event.title}</span>{timeText && <span className="calendar-event-time">{timeText}</span>}
  </div>;
}

function when(event: CalendarEvent) {
  const start = new Date(event.start);
  const end = new Date(event.end);
  const day = (date: Date) => date.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  const time = (date: Date) => date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (event.kind === "task") return day(start);
  if (event.all_day) {
    // An all-day event ends at midnight after its last day.
    const lastDay = new Date(end.getTime() - 1);
    return lastDay.toDateString() === start.toDateString() ? `${day(start)}, all day` : `${day(start)} to ${day(lastDay)}`;
  }
  return start.toDateString() === end.toDateString() ? `${day(start)}, ${time(start)} to ${time(end)}` : `${day(start)}, ${time(start)} to ${day(end)}, ${time(end)}`;
}

/** Reloads the calendar each time the voice worker says Sarjy changed it. Renders nothing. */
export function CalendarUpdates({ onChange }: { onChange: () => void }) {
  useDataChannel("calendar", onChange);
  return null;
}

/**
 * The user's calendar. Only Sarjy changes it: `version` goes up after each change, and the panel
 * reloads and makes the new or changed events glow.
 */
export function CalendarPanel({ version, onClose, width, onResize }: { version: number; onClose: () => void; width: number | null; onResize: (width: number | null) => void }) {
  const calendarRef = useRef<FullCalendar>(null);
  const panelRef = useRef<HTMLElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);

  // FullCalendar measures itself only on window resizes; this also catches the panel being dragged.
  useEffect(() => {
    const observer = new ResizeObserver(() => calendarRef.current?.getApi().updateSize());
    observer.observe(bodyRef.current!);
    return () => observer.disconnect();
  }, []);

  function resizeTo(next: number) {
    onResize(Math.round(Math.min(Math.max(next, MIN_WIDTH), window.innerWidth * MAX_SHARE)));
  }
  const [range, setRange] = useState<{ start: Date; end: Date } | null>(null);
  const [title, setTitle] = useState("");
  const [view, setView] = useState("dayGridMonth");
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  // The range the shown events belong to; until it matches the visible range, placeholders show.
  const [loadedRange, setLoadedRange] = useState("");
  const [glowing, setGlowing] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<CalendarEvent | null>(null);
  const shownVersion = useRef(version);
  const shownEvents = useRef<CalendarEvent[]>([]);
  const notify = useToast();
  // null while it loads.
  const [google, setGoogle] = useState<boolean | "failed" | null>(null);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [eventsFailed, setEventsFailed] = useState(false);
  // Goes up when the user asks to load the events again after a failure.
  const [attempt, setAttempt] = useState(0);

  function checkGoogle() {
    setGoogle(null);
    api<{ connected: boolean }>("/api/google").then(({ connected }) => setGoogle(connected)).catch(() => setGoogle("failed"));
  }

  useEffect(checkGoogle, []);

  async function connectGoogle() {
    setGoogleBusy(true);
    try {
      const { url } = await api<{ url: string }>("/api/google/connect", { method: "POST" });
      window.location.href = url;
    } catch (error) {
      setGoogleBusy(false);
      notify(describeError(error, "Couldn’t open Google to connect your calendar."));
    }
  }

  async function disconnectGoogle() {
    if (!window.confirm("Stop copying your plans to Google Calendar and Google Tasks? What's already there stays.")) return;
    setGoogleBusy(true);
    try {
      await api("/api/google", { method: "DELETE" });
      setGoogle(false);
    } catch (error) {
      notify(describeError(error, "Couldn’t disconnect Google Calendar."));
    } finally {
      setGoogleBusy(false);
    }
  }

  useEffect(() => {
    if (!range) return;
    let current = true;
    const key = `${range.start.toISOString()}/${range.end.toISOString()}`;
    const query = new URLSearchParams({ start: range.start.toISOString(), end: range.end.toISOString() });
    api<CalendarEvent[]>(`/api/events?${query}`).then((items) => {
      if (!current) return;
      // Only a change by Sarjy glows; moving to another week does not.
      if (version !== shownVersion.current) {
        const before = new Set(shownEvents.current.map((item) => `${item.id}@${item.updated_at}`));
        const changed = items.filter((item) => !before.has(`${item.id}@${item.updated_at}`));
        if (changed.length) setGlowing(new Set(changed.map((item) => item.id)));
      }
      shownVersion.current = version;
      shownEvents.current = items;
      setEvents(items);
      setEventsFailed(false);
      setLoadedRange(key);
    }).catch(() => {
      if (!current) return;
      setEventsFailed(true);
      setLoadedRange(key);
    });
    return () => { current = false; };
  }, [range, version, attempt]);

  useEffect(() => {
    if (!glowing.size) return;
    const timer = setTimeout(() => setGlowing(new Set()), GLOW_MS);
    return () => clearTimeout(timer);
  }, [glowing]);

  const calendar = () => calendarRef.current?.getApi();
  const loading = !range || loadedRange !== `${range.start.toISOString()}/${range.end.toISOString()}`;

  return <aside ref={panelRef} className={`calendar-panel ${width ? "is-sized" : ""}`} style={width ? { "--calendar-width": `${width}px` } as React.CSSProperties : undefined} aria-label="Calendar">
    <div
      className="calendar-resizer"
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize the calendar"
      title="Drag to resize. Double-click to reset."
      tabIndex={0}
      onPointerDown={(event) => { event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId); }}
      onPointerMove={(event) => { if (event.currentTarget.hasPointerCapture(event.pointerId)) resizeTo(panelRef.current!.getBoundingClientRect().right - event.clientX); }}
      onDoubleClick={() => onResize(null)}
      onKeyDown={(event) => {
        const step = event.key === "ArrowLeft" ? 24 : event.key === "ArrowRight" ? -24 : 0;
        if (step) resizeTo(panelRef.current!.getBoundingClientRect().width + step);
      }}
    />
    <header className="calendar-header">
      <div className="calendar-title">{title}</div>
      <div className="calendar-nav">
        <button className="icon-button" onClick={() => calendar()?.prev()} aria-label="Previous"><ChevronLeft size={17} /></button>
        <button className="calendar-today" onClick={() => calendar()?.today()}>Today</button>
        <button className="icon-button" onClick={() => calendar()?.next()} aria-label="Next"><ChevronRight size={17} /></button>
      </div>
      <div className="calendar-views" role="tablist">{views.map(([name, label]) => <button key={name} role="tab" aria-selected={view === name} onClick={() => calendar()?.changeView(name)}>{label}</button>)}</div>
      <button className="icon-button calendar-close" onClick={onClose} aria-label="Back to chat"><X size={18} /></button>
    </header>
    <div className="google-bar">
      {google === null ? <Skeleton className="skeleton-pill" /> : google === "failed"
        ? <p className="load-error" role="alert">Couldn’t check Google Calendar.<button onClick={checkGoogle}>Try again</button></p>
        : google
        ? <button className="google-sync is-connected" onClick={disconnectGoogle} disabled={googleBusy} title="Disconnect Google Calendar"><Check size={13} /> Synced with Google Calendar</button>
        : <button className="google-sync" onClick={connectGoogle} disabled={googleBusy}>{googleBusy ? "Opening Google…" : "Connect Google Calendar"}</button>}
    </div>
    {eventsFailed && <p className="load-error" role="alert">Couldn’t load your calendar.<button onClick={() => { setLoadedRange(""); setAttempt((count) => count + 1); }}>Try again</button></p>}
    {!loading && !eventsFailed && !events.length && <p className="calendar-empty">Nothing here yet. Ask Sarjy to plan your week.</p>}
    <div ref={bodyRef} className={`calendar-body ${loading ? "is-loading" : ""}`} aria-busy={loading}>
      <FullCalendar
        ref={calendarRef}
        plugins={[timeGridPlugin, dayGridPlugin]}
        initialView="dayGridMonth"
        headerToolbar={false}
        height="100%"
        nowIndicator
        scrollTime="08:00:00"
        dayMaxEvents
        // A 15-minute event still has room for one line of text.
        eventMinHeight={22}
        eventDisplay="block"
        editable={false}
        events={events.map((item) => ({
          id: item.id, title: item.title, start: item.start, end: item.end, allDay: item.all_day,
          extendedProps: { kind: item.kind, done: item.done },
          classNames: [item.kind === "task" && "is-task", item.done && "is-done", glowing.has(item.id) && "event-glow"].filter((name): name is string => !!name),
        }))}
        eventContent={EventContent}
        eventClick={({ event }) => setSelected(events.find((item) => item.id === event.id) ?? null)}
        datesSet={({ start, end, view }) => { setRange({ start, end }); setTitle(view.title); setView(view.type); }}
      />
    </div>
    {selected && <div className="memory-scrim" onClick={() => setSelected(null)}><div className="memory-panel" role="dialog" aria-label={selected.title} onClick={(event) => event.stopPropagation()}>
      <div className="memory-header"><h2 dir="auto">{selected.title}</h2><button className="icon-button" onClick={() => setSelected(null)} aria-label="Close"><X size={18} /></button></div>
      <p className="event-when">{when(selected)}{selected.kind === "task" && (selected.done ? " · Task · Done" : " · Task")}</p>
      {selected.notes && <p className="memory-text" dir="auto">{selected.notes}</p>}
      {selected.synced && <p className="event-synced"><Check size={12} /> {selected.kind === "task" ? "In your Google Tasks" : "In your Google Calendar"}</p>}
      <p className="event-hint">To change it, ask Sarjy.</p>
    </div></div>}
  </aside>;
}
