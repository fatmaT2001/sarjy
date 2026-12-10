import asyncio
from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from sarjy.agent import tools
from sarjy.agent.context import SarjyContext
from sarjy.agent.tools import describe, to_utc


def test_local_time_is_stored_as_utc():
    starts, ends = to_utc("2026-12-10T19:00", None, False, "Africa/Cairo")
    assert starts == datetime(2026, 12, 10, 17, 0, tzinfo=UTC)
    assert ends == datetime(2026, 12, 10, 18, 0, tzinfo=UTC)


def test_given_end_is_kept():
    starts, ends = to_utc("2026-12-10T19:00", "2026-12-10T21:30", False, "UTC")
    assert ends - starts == datetime(1, 1, 1, 2, 30) - datetime(1, 1, 1)


def test_all_day_event_covers_whole_local_days():
    starts, ends = to_utc("2026-12-20", "2026-12-23", True, "Africa/Cairo")
    assert starts == datetime(2026, 12, 19, 22, 0, tzinfo=UTC)
    assert ends == datetime(2026, 12, 23, 22, 0, tzinfo=UTC)


def test_event_is_described_in_local_time_with_weekday():
    starts, ends = to_utc("2026-12-10T19:00", None, False, "Africa/Cairo")
    event = SimpleNamespace(
        id=uuid4(),
        title="Gym",
        starts_at=starts,
        ends_at=ends,
        all_day=False,
        notes="",
        kind="event",
    )
    assert describe(event, "Africa/Cairo").endswith(
        "| Gym | 2026-12-10 (Thursday) 19:00 to 2026-12-10 (Thursday) 20:00"
    )


def test_all_day_event_names_its_last_day():
    starts, ends = to_utc("2026-12-20", "2026-12-23", True, "Africa/Cairo")
    event = SimpleNamespace(
        id=uuid4(),
        title="Trip",
        starts_at=starts,
        ends_at=ends,
        all_day=True,
        notes="",
        kind="event",
    )
    assert describe(event, "Africa/Cairo").endswith(
        "2026-12-20 (Sunday) to 2026-12-23 (Wednesday), all day"
    )


class MemoryRepository:
    def __init__(self):
        self.events = {}

    async def get_owned(self, _session, event_ids, _user_id):
        return {i: self.events[i] for i in event_ids if i in self.events}

    async def create(self, _session, user_id, items):
        created = [SimpleNamespace(id=uuid4(), user_id=user_id, **item) for item in items]
        self.events |= {event.id: event for event in created}
        return created

    async def update(self, _session, changes):
        for event, fields in changes:
            vars(event).update(fields)

    async def delete(self, _session, events):
        for event in events:
            self.events.pop(event.id)


@pytest.fixture
def calendar(monkeypatch):
    repository = MemoryRepository()
    monkeypatch.setattr(tools, "event_repository", repository)
    monkeypatch.setattr(tools, "SessionFactory", nullcontext)
    return repository


RUNTIME = SimpleNamespace(context=SarjyContext(str(uuid4()), str(uuid4()), timezone="Africa/Cairo"))


def run(tool, **args):
    return asyncio.run(tool.coroutine(runtime=RUNTIME, **args))


def add(*events):
    return run(tools.update_calendar, add=list(events))


def test_adds_every_event_in_one_call(calendar):
    events = [
        tools.NewEvent(title="Check-in", start=f"2026-12-{day}T10:00", end=f"2026-12-{day}T10:10")
        for day in (13, 14, 15)
    ]
    assert add(*events).startswith("Added:")
    assert len(calendar.events) == 3


def test_a_bad_time_adds_nothing(calendar):
    result = add(
        tools.NewEvent(title="Gym", start="2026-12-10T19:00"),
        tools.NewEvent(title="Dinner", start="Friday evening"),
    )
    assert result.startswith("Nothing was saved") and "Dinner" in result
    assert not calendar.events


def test_moving_keeps_the_length(calendar):
    add(tools.NewEvent(title="Gym", start="2026-12-10T19:00", end="2026-12-10T20:30"))
    (event,) = calendar.events.values()
    move = tools.EventChange(event_id=str(event.id), start="2026-12-11T19:00")
    run(tools.update_calendar, change=[move])
    assert describe(event, "Africa/Cairo").endswith(
        "2026-12-11 (Friday) 19:00 to 2026-12-11 (Friday) 20:30"
    )


def test_an_unknown_id_saves_nothing(calendar):
    add(tools.NewEvent(title="Gym", start="2026-12-10T19:00"))
    (gym,) = calendar.events.values()
    result = run(
        tools.update_calendar,
        add=[tools.NewEvent(title="Yoga", start="2026-12-11T08:00")],
        remove=[str(gym.id), "not-an-id"],
    )
    assert result.startswith("Nothing was saved") and "not-an-id" in result
    assert list(calendar.events.values()) == [gym]


def test_add_change_and_remove_in_one_call(calendar):
    add(
        tools.NewEvent(title="Gym", start="2026-12-10T19:00"),
        tools.NewEvent(title="Meeting", start="2026-12-12T11:00"),
    )
    gym, meeting = calendar.events.values()
    result = run(
        tools.update_calendar,
        add=[tools.NewEvent(title="Yoga", start="2026-12-11T08:00")],
        change=[tools.EventChange(event_id=str(gym.id), start="2026-12-10T20:00")],
        remove=[str(meeting.id)],
    )
    assert "Added:" in result and "Changed:" in result and "Removed: Meeting" in result
    assert sorted(event.title for event in calendar.events.values()) == ["Gym", "Yoga"]


def test_task_covers_its_one_day(calendar):
    add(tools.NewEvent(title="Renew passport", kind="task", start="2026-12-13T09:00"))
    (event,) = calendar.events.values()
    assert event.kind == "task" and event.all_day and not event.done
    assert (event.starts_at, event.ends_at) == to_utc("2026-12-13", None, True, "Africa/Cairo")


def test_marking_a_task_done(calendar):
    add(tools.NewEvent(title="Renew passport", kind="task", start="2026-12-13"))
    (event,) = calendar.events.values()
    result = run(
        tools.update_calendar, change=[tools.EventChange(event_id=str(event.id), done=True)]
    )
    assert event.done
    assert result.endswith(
        "| Renew passport | 2026-12-13 (Sunday) to 2026-12-13 (Sunday), task, done"
    )


def test_done_on_an_event_changes_nothing(calendar):
    add(tools.NewEvent(title="Gym", start="2026-12-10T19:00"))
    (event,) = calendar.events.values()
    result = run(
        tools.update_calendar, change=[tools.EventChange(event_id=str(event.id), done=True)]
    )
    assert result.startswith("Nothing was saved") and tools.NOT_A_TASK in result
    assert not event.done


def test_a_change_with_nothing_in_it_saves_nothing(calendar):
    add(tools.NewEvent(title="Pay the water bill", kind="task", start="2026-12-13"))
    (event,) = calendar.events.values()
    # As when the model misspells "done": the schema drops the field.
    result = run(tools.update_calendar, change=[tools.EventChange(event_id=str(event.id))])
    assert result.startswith("Nothing was saved") and tools.NOTHING_TO_CHANGE in result
    assert not event.done
