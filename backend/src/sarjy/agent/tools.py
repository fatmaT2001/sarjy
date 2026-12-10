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
from sqlalchemy.ext.asyncio import AsyncSession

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
NOT_FOUND = "no event has this id; take the ids from Your calendar or list_events"
BAD_TIME = (
    "give times as local date and time, like 2026-12-11T19:00, or a date like 2026-12-11, "
    "with the end after the start"
)
NOT_A_TASK = "only a task can be marked done"
NOTHING_TO_CHANGE = "nothing to change; give the fields that change, like start or done"

# How the model sees an event: one line each, in local time with the weekday spelled out.
TIMED = "{id} | {title} | {start:%Y-%m-%d (%A) %H:%M} to {end:%Y-%m-%d (%A) %H:%M}{notes}"
WHOLE_DAYS = "{id} | {title} | {start:%Y-%m-%d (%A)} to {last_day:%Y-%m-%d (%A)}, {kind}{notes}"
NOTHING = "Nothing on the calendar in these days."

# The days the prompt shows the model, around today.
SNAPSHOT_DAYS_BEFORE = 7
SNAPSHOT_DAYS_AFTER = 30


# Schemas


class NewEvent(BaseModel):
    title: str = Field(description="Short.")
    kind: Literal["event", "task"] = "event"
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
    """Only the fields that change."""

    event_id: str
    title: str | None = None
    start: str | None = Field(
        default=None, description="New local start. Without a new end, the event keeps its length."
    )
    end: str | None = None
    notes: str | None = None
    done: bool | None = None


# Helpers


def parse_id(text: str) -> UUID | None:
    try:
        return UUID(text)
    except ValueError:
        return None


def to_utc(start: str, end: str | None, all_day: bool, timezone: str) -> tuple[datetime, datetime]:
    """UTC start and end from the local times the model gives. Without an end, a timed event
    lasts an hour and an all-day event lasts its one day. An all-day event's end is the last
    day it covers, and it is stored as midnight after that day. Raises ValueError for a time it
    cannot read, or an end before the start."""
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
    if ends < starts:
        raise ValueError("The end is before the start.")
    return starts.astimezone(UTC), ends.astimezone(UTC)


def describe(event: Event, timezone: str) -> str:
    """One line for the model: id, title and local time, with the weekday spelled out."""
    zone = ZoneInfo(timezone)
    start, end = event.starts_at.astimezone(zone), event.ends_at.astimezone(zone)
    notes = f" | notes: {event.notes}" if event.notes else ""
    if not event.all_day:
        return TIMED.format(id=event.id, title=event.title, start=start, end=end, notes=notes)
    kind = "all day" if event.kind == "event" else "task, done" if event.done else "task"
    # Whole days end at midnight after the last day.
    last_day = end - timedelta(days=1)
    return WHOLE_DAYS.format(
        id=event.id, title=event.title, start=start, last_day=last_day, kind=kind, notes=notes
    )


def describe_all(events: Sequence[Event], timezone: str) -> str:
    return "\n".join(describe(event, timezone) for event in events)


async def read_days(
    db: AsyncSession, user_id: UUID, start_date: str, end_date: str, timezone: str
) -> str:
    """The calendar's lines from start_date to end_date, both included. Raises ValueError like
    to_utc."""
    starts, _ = to_utc(start_date, None, True, timezone)
    _, ends = to_utc(end_date, None, True, timezone)
    events = await event_repository.list_between(db, user_id, starts, ends)
    return describe_all(events, timezone) if events else NOTHING


async def calendar_snapshot(db: AsyncSession, user_id: UUID, timezone: str) -> str:
    """The calendar around today, as the prompt shows it."""
    today = datetime.now(ZoneInfo(timezone)).date()
    first = today - timedelta(days=SNAPSHOT_DAYS_BEFORE)
    last = today + timedelta(days=SNAPSHOT_DAYS_AFTER)
    lines = await read_days(db, user_id, str(first), str(last), timezone)
    return f"From {first:%Y-%m-%d (%A)} to {last:%Y-%m-%d (%A)}, both included:\n{lines}"


def new_fields(event: NewEvent, timezone: str) -> dict:
    """The columns of a new event. Raises ValueError like to_utc."""
    task = event.kind == "task"
    # A task is its one whole day.
    starts, ends = to_utc(event.start, None if task else event.end, task or event.all_day, timezone)
    return {
        "title": event.title,
        "starts_at": starts,
        "ends_at": ends,
        "all_day": task or event.all_day,
        "notes": event.notes,
        "kind": event.kind,
        "done": False,
    }


def changed_fields(event: Event, change: EventChange, timezone: str) -> dict:
    """The columns a change sets. Raises ValueError like to_utc."""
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
    return fields | {"starts_at": starts, "ends_at": ends}


async def find_owned(db: AsyncSession, event_ids: list[str], user_id: UUID) -> dict[str, Event]:
    """The events for the ids the model gave, keyed by those ids. An id that is made up,
    mistyped or another user's is left out, and is reported as not found."""
    ids = {text: parse_id(text) for text in event_ids}
    owned = await event_repository.get_owned(db, [i for i in ids.values() if i], user_id)
    return {text: owned[i] for text, i in ids.items() if i in owned}


# Each check returns what is ready to save and the problems it found; it saves nothing.


def check_add(events: Sequence[NewEvent], timezone: str) -> tuple[list[dict], list[str]]:
    items, problems = [], []
    for event in events:
        try:
            items.append(new_fields(event, timezone))
        except ValueError:
            problems.append(f"{event.title}: {BAD_TIME}")
    return items, problems


def check_change(
    changes: Sequence[EventChange], owned: dict[str, Event], timezone: str
) -> tuple[list[tuple[Event, dict]], list[str]]:
    updates, problems = [], []
    for change in changes:
        event = owned.get(change.event_id)
        if event is None:
            problems.append(f"{change.event_id}: {NOT_FOUND}")
        elif change.done is not None and event.kind != "task":
            problems.append(f"{event.title}: {NOT_A_TASK}")
        else:
            try:
                fields = changed_fields(event, change, timezone)
            except ValueError:
                problems.append(f"{event.title}: {BAD_TIME}")
                continue
            # A misspelled field is dropped by the schema, which would leave an empty change.
            if fields:
                updates.append((event, fields))
            else:
                problems.append(f"{event.title}: {NOTHING_TO_CHANGE}")
    return updates, problems


def check_remove(
    event_ids: Sequence[str], owned: dict[str, Event]
) -> tuple[list[Event], list[str]]:
    events, problems = [], []
    for event_id in event_ids:
        if event_id in owned:
            events.append(owned[event_id])
        else:
            problems.append(f"{event_id}: {NOT_FOUND}")
    return events, problems


def report(added: list[Event], changed: list[Event], removed: list[Event], timezone: str) -> str:
    """What the model is told was saved."""
    parts = []
    if added:
        parts.append("Added:\n" + describe_all(added, timezone))
    if changed:
        parts.append("Changed:\n" + describe_all(changed, timezone))
    if removed:
        parts.append("Removed: " + ", ".join(event.title for event in removed))
    return "\n".join(parts)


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


# Tools


@tool
async def update_memory(memory: str, runtime: ToolRuntime[SarjyContext]) -> Command:
    """Replace the user's whole memory with this text: the current memory with a fact added,
    corrected or removed."""
    async with SessionFactory() as db:
        await profile_repository.update_memory(db, UUID(runtime.context.user_id), memory)
    # The prompt is rebuilt from state on the next model call, so it sees the new memory at once.
    return Command(
        update={
            "memory": memory,
            "messages": [ToolMessage("Saved.", tool_call_id=runtime.tool_call_id)],
        }
    )


@tool
async def list_events(start_date: str, end_date: str, runtime: ToolRuntime[SarjyContext]) -> str:
    """Read the calendar for days outside Your calendar, both dates included, like 2026-12-11."""
    context = runtime.context
    async with SessionFactory() as db:
        try:
            return await read_days(
                db, UUID(context.user_id), start_date, end_date, context.timezone
            )
        except ValueError:
            return BAD_TIME.capitalize() + "."


@tool
async def update_calendar(
    runtime: ToolRuntime[SarjyContext],
    add: Sequence[NewEvent] = (),
    change: Sequence[EventChange] = (),
    remove: Sequence[str] = (),
) -> str:
    """Add, change and remove events and tasks, every change for the request in one call. When
    anything has a problem, nothing is saved."""
    if not (add or change or remove):
        return "Nothing was saved: give add, change or remove."
    context = runtime.context
    user_id = UUID(context.user_id)
    async with SessionFactory() as db:
        owned = await find_owned(db, [*(item.event_id for item in change), *remove], user_id)
        new, add_problems = check_add(add, context.timezone)
        updates, change_problems = check_change(change, owned, context.timezone)
        removing, remove_problems = check_remove(remove, owned)
        problems = add_problems + change_problems + remove_problems
        if problems:
            return "Nothing was saved. Fix these and call again:\n" + "\n".join(problems)
        added = await event_repository.create(db, user_id, new) if new else []
        if updates:
            await event_repository.update(db, updates)
        if removing:
            await event_repository.delete(db, removing)
    changed = [event for event, _ in updates]
    await calendar_changed(context, saved=added + changed, removed=removing)
    return report(added, changed, removing, context.timezone)
