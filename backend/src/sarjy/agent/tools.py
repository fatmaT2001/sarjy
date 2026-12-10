import logging
from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from sarjy import calendar_sync
from sarjy.agent.context import SarjyContext
from sarjy.data.models import Event
from sarjy.data.repositories.events import EventRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory

logger = logging.getLogger(__name__)

event_repository = EventRepository()
profile_repository = ProfileRepository()

# Bad input from the model gets a plain answer, not an error, so the model fixes it and calls again.
NOT_FOUND = "no event has this id; call list_events to get the ids"
BAD_TIME = (
    "give times as local date and time, like 2026-12-11T19:00, or a date like 2026-12-11, "
    "with the end after the start"
)
NOT_A_TASK = "only a task can be marked done"


@tool
async def update_memory(memory: str, runtime: ToolRuntime[SarjyContext]) -> Command:
    """Save what you know about the user so you remember it in future conversations. Pass the
    user's whole memory as it should be after the change: the current memory with a new fact
    added, a fact corrected, or a fact removed. It replaces the old memory completely."""
    async with SessionFactory() as db:
        await profile_repository.update_memory(db, UUID(runtime.context.user_id), memory)
    # The prompt is rebuilt from state on the next model call, so it sees the new memory at once.
    return Command(
        update={
            "memory": memory,
            "messages": [ToolMessage("Saved.", tool_call_id=runtime.tool_call_id)],
        }
    )


def to_utc(start: str, end: str | None, all_day: bool, timezone: str) -> tuple[datetime, datetime]:
    """UTC start and end from the local times the model gives. Without an end, a timed event
    lasts an hour and an all-day event lasts its one day. An all-day event's end is the last
    day it covers, and it is stored as midnight after that day."""
    zone = ZoneInfo(timezone)
    starts = datetime.fromisoformat(start)
    if all_day:
        last_day = datetime.fromisoformat(end).date() if end else starts.date()
        starts = datetime.combine(starts.date(), time(), zone)
        ends = datetime.combine(last_day + timedelta(days=1), time(), zone)
    else:
        starts = starts.replace(tzinfo=zone)
        ends = (
            datetime.fromisoformat(end).replace(tzinfo=zone) if end else starts + timedelta(hours=1)
        )
    return starts.astimezone(UTC), ends.astimezone(UTC)


def describe(event: Event, timezone: str) -> str:
    """One line for the model: id, title and local time, with the weekday spelled out."""
    zone = ZoneInfo(timezone)
    starts, ends = event.starts_at.astimezone(zone), event.ends_at.astimezone(zone)
    if event.kind == "task":
        when = f"{starts:%Y-%m-%d (%A)}, task" + (", done" if event.done else "")
    elif event.all_day:
        last_day = (ends - timedelta(days=1)).date()
        when = f"{starts:%Y-%m-%d (%A)}, all day"
        if last_day != starts.date():
            when = f"{starts:%Y-%m-%d (%A)} to {last_day:%Y-%m-%d (%A)}, all day"
    elif ends.date() == starts.date():
        when = f"{starts:%Y-%m-%d (%A) %H:%M} to {ends:%H:%M}"
    else:
        when = f"{starts:%Y-%m-%d (%A) %H:%M} to {ends:%Y-%m-%d (%A) %H:%M}"
    notes = f" | notes: {event.notes}" if event.notes else ""
    return f"{event.id} | {event.title} | {when}{notes}"


async def calendar_changed(
    context: SarjyContext, saved: Sequence[Event] = (), removed: Sequence[Event] = ()
) -> None:
    if context.google_connected:
        await calendar_sync.sync(UUID(context.user_id), context.timezone, saved, removed)
    if context.on_calendar_change is None:
        return
    # The change is saved; a page that misses the refresh shows it on its next load.
    try:
        await context.on_calendar_change()
    except Exception:
        logger.exception("calendar refresh message failed")


@tool
async def list_events(start_date: str, end_date: str, runtime: ToolRuntime[SarjyContext]) -> str:
    """Read the user's calendar from start_date to end_date, both included, as dates like
    2026-12-11. Each line gives an item's id, title and local time; tasks say "task", and "done"
    once done."""
    try:
        starts, _ = to_utc(start_date, None, True, runtime.context.timezone)
        _, ends = to_utc(end_date, None, True, runtime.context.timezone)
    except ValueError:
        return BAD_TIME.capitalize() + "."
    async with SessionFactory() as db:
        events = await event_repository.list_between(
            db, UUID(runtime.context.user_id), starts, ends
        )
    if not events:
        return "Nothing on the calendar in these days."
    return "\n".join(describe(event, runtime.context.timezone) for event in events)


class NewEvent(BaseModel):
    title: str = Field(description="Short, in the language the user used for it.")
    kind: Literal["event", "task"] = Field(
        default="event",
        description="An event takes up time; a task is something to get done on a day.",
    )
    start: str = Field(
        description="Local start, like 2026-12-11T19:00, or a date like 2026-12-11 for an all-day "
        "event. For a task, only the day, like 2026-12-11."
    )
    end: str | None = Field(
        default=None,
        description="Local end. Without it, a timed event lasts one hour. For an all-day event, "
        "the last day it covers. A task has no end.",
    )
    all_day: bool = False
    notes: str = ""


class EventChange(BaseModel):
    event_id: str = Field(description="The event's id from list_events.")
    title: str | None = None
    start: str | None = Field(
        default=None, description="New local start. Without a new end, the event keeps its length."
    )
    end: str | None = None
    notes: str | None = None
    done: bool | None = Field(
        default=None, description="Tasks only: true when the user did it, false to undo."
    )


def parse_id(text: str) -> UUID | None:
    try:
        return UUID(text)
    except ValueError:
        return None


def changed_fields(event: Event, change: EventChange, timezone: str) -> dict:
    """The columns a change sets. Raises ValueError for a time it cannot read, or an end before
    the start."""
    fields = {name: getattr(change, name) for name in ("title", "notes", "done")}
    fields = {name: value for name, value in fields.items() if value is not None}
    if change.start is None and change.end is None:
        return fields
    if change.end is None:
        starts, _ = to_utc(change.start, None, event.all_day, timezone)
        ends = starts + (event.ends_at - event.starts_at)
    else:
        start = change.start or f"{event.starts_at.astimezone(ZoneInfo(timezone)):%Y-%m-%dT%H:%M}"
        starts, ends = to_utc(start, change.end, event.all_day, timezone)
    if ends < starts:
        raise ValueError("The end is before the start.")
    return fields | {"starts_at": starts, "ends_at": ends}


@tool
async def add_events(events: list[NewEvent], runtime: ToolRuntime[SarjyContext]) -> str:
    """Add events and tasks to the user's calendar: every new one for the request in one call.
    When any has a problem, none is added."""
    timezone = runtime.context.timezone
    items, problems = [], []
    for event in events:
        task = event.kind == "task"
        try:
            # A task is its one whole day.
            starts, ends = to_utc(
                event.start, None if task else event.end, task or event.all_day, timezone
            )
            if ends < starts:
                raise ValueError
        except ValueError:
            problems.append(f"{event.title}: {BAD_TIME}")
            continue
        items.append(
            {
                "title": event.title,
                "starts_at": starts,
                "ends_at": ends,
                "all_day": task or event.all_day,
                "notes": event.notes,
                "kind": event.kind,
                "done": False,
            }
        )
    if problems or not items:
        return "Nothing was added. Fix these and call again:\n" + "\n".join(
            problems or ["no events"]
        )
    async with SessionFactory() as db:
        created = await event_repository.create(db, UUID(runtime.context.user_id), items)
    await calendar_changed(runtime.context, saved=created)
    return "Added:\n" + "\n".join(describe(event, timezone) for event in created)


@tool
async def change_events(changes: list[EventChange], runtime: ToolRuntime[SarjyContext]) -> str:
    """Change events and tasks on the user's calendar: every change for the request in one call.
    Give only what changes. When any change has a problem, nothing is changed."""
    timezone = runtime.context.timezone
    ids = [parse_id(change.event_id) for change in changes]
    async with SessionFactory() as db:
        owned = await event_repository.get_owned(
            db, [i for i in ids if i], UUID(runtime.context.user_id)
        )
        updates, problems = [], []
        for change, event_id in zip(changes, ids, strict=True):
            event = owned.get(event_id)
            if event is None:
                problems.append(f"{change.event_id}: {NOT_FOUND}")
                continue
            if change.done is not None and event.kind != "task":
                problems.append(f"{event.title}: {NOT_A_TASK}")
                continue
            try:
                updates.append((event, changed_fields(event, change, timezone)))
            except ValueError:
                problems.append(f"{event.title}: {BAD_TIME}")
        if problems or not updates:
            return "Nothing was changed. Fix these and call again:\n" + "\n".join(
                problems or ["no changes"]
            )
        await event_repository.update(db, updates)
    await calendar_changed(runtime.context, saved=[event for event, _ in updates])
    return "Changed:\n" + "\n".join(describe(event, timezone) for event, _ in updates)


@tool
async def remove_events(event_ids: list[str], runtime: ToolRuntime[SarjyContext]) -> str:
    """Remove events and tasks from the user's calendar: every removal for the request in one
    call. When any id is not found, nothing is removed."""
    ids = [parse_id(event_id) for event_id in event_ids]
    async with SessionFactory() as db:
        owned = await event_repository.get_owned(
            db, [i for i in ids if i], UUID(runtime.context.user_id)
        )
        missing = [text for text, i in zip(event_ids, ids, strict=True) if i not in owned]
        if missing or not owned:
            return (
                f"Nothing was removed: {NOT_FOUND}. Unknown: {', '.join(missing) or 'none given'}"
            )
        await event_repository.delete(db, list(owned.values()))
    await calendar_changed(runtime.context, removed=list(owned.values()))
    return "Removed: " + ", ".join(event.title for event in owned.values())
