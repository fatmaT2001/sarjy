import logging
from datetime import UTC, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from sarjy.agent.context import SarjyContext
from sarjy.data.models import Event
from sarjy.data.repositories.events import EventRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory

logger = logging.getLogger(__name__)

event_repository = EventRepository()
profile_repository = ProfileRepository()

# Bad input from the model comes back as one of these, not as an error: the retry middleware
# would retry an error for seconds, and the model fixes its input faster from a plain answer.
NOT_FOUND = "No event has that id. Call list_events to get the ids."
BAD_TIME = "Give times as local date and time, like 2026-12-11T19:00, or a date like 2026-12-11."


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
    if event.all_day:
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


async def calendar_changed(context: SarjyContext) -> None:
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
    2026-12-11. Each line gives an event's id, title and local time. Read the calendar before you
    plan, change or remove anything, and when the user asks what is on it."""
    try:
        starts, _ = to_utc(start_date, None, True, runtime.context.timezone)
        _, ends = to_utc(end_date, None, True, runtime.context.timezone)
    except ValueError:
        return BAD_TIME
    async with SessionFactory() as db:
        events = await event_repository.list_between(
            db, UUID(runtime.context.user_id), starts, ends
        )
    if not events:
        return "Nothing on the calendar in these days."
    return "\n".join(describe(event, runtime.context.timezone) for event in events)


@tool
async def add_event(
    title: str,
    start: str,
    runtime: ToolRuntime[SarjyContext],
    end: str | None = None,
    all_day: bool = False,
    notes: str = "",
) -> str:
    """Add an event to the user's calendar. Give start and end in the user's local time, like
    2026-12-11T19:00. Without an end, the event lasts one hour. For an all-day event, set all_day
    and give dates like 2026-12-11; the end is the last day it covers. Keep the title short, in
    the user's language, and put any details in notes."""
    try:
        starts, ends = to_utc(start, end, all_day, runtime.context.timezone)
    except ValueError:
        return BAD_TIME
    if ends < starts:
        return "The end is before the start."
    async with SessionFactory() as db:
        event = await event_repository.create(
            db,
            UUID(runtime.context.user_id),
            title=title,
            starts_at=starts,
            ends_at=ends,
            all_day=all_day,
            notes=notes,
        )
    await calendar_changed(runtime.context)
    return "Added: " + describe(event, runtime.context.timezone)


@tool
async def change_event(
    event_id: str,
    runtime: ToolRuntime[SarjyContext],
    title: str | None = None,
    start: str | None = None,
    end: str | None = None,
    notes: str | None = None,
) -> str:
    """Change an event on the user's calendar. Give only what changes. Times are in the user's
    local time, like 2026-12-11T19:00, or dates for an all-day event. A new start without a new
    end keeps the event's length."""
    try:
        event_uuid = UUID(event_id)
    except ValueError:
        return NOT_FOUND
    user_id, timezone = UUID(runtime.context.user_id), runtime.context.timezone
    async with SessionFactory() as db:
        event = await event_repository.get_owned(db, event_uuid, user_id)
        if event is None:
            return NOT_FOUND
        fields = {}
        if title is not None:
            fields["title"] = title
        if notes is not None:
            fields["notes"] = notes
        if start is not None or end is not None:
            try:
                if end is None:
                    starts, _ = to_utc(start, None, event.all_day, timezone)
                    ends = starts + (event.ends_at - event.starts_at)
                else:
                    local_start = (
                        start or f"{event.starts_at.astimezone(ZoneInfo(timezone)):%Y-%m-%dT%H:%M}"
                    )
                    starts, ends = to_utc(local_start, end, event.all_day, timezone)
            except ValueError:
                return BAD_TIME
            if ends < starts:
                return "The end is before the start."
            fields["starts_at"], fields["ends_at"] = starts, ends
        event = await event_repository.update(db, event_uuid, user_id, **fields)
    await calendar_changed(runtime.context)
    return "Changed: " + describe(event, timezone)


@tool
async def remove_event(event_id: str, runtime: ToolRuntime[SarjyContext]) -> str:
    """Remove an event from the user's calendar."""
    try:
        event_uuid = UUID(event_id)
    except ValueError:
        return NOT_FOUND
    async with SessionFactory() as db:
        event = await event_repository.delete(db, event_uuid, UUID(runtime.context.user_id))
    if event is None:
        return NOT_FOUND
    await calendar_changed(runtime.context)
    return f"Removed: {event.title}"
