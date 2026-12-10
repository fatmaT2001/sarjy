from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from sarjy.agent.tools import to_utc
from sarjy.calendar_sync import make_state, read_state, to_google, to_google_task


def test_state_names_the_user_who_started_the_connection():
    user_id = uuid4()
    assert read_state(make_state(user_id)) == user_id


def test_changed_state_is_refused():
    state = make_state(uuid4())
    assert read_state(f"{uuid4()}{state[36:]}") is None
    assert read_state(state[:-1] + ("0" if state[-1] != "0" else "1")) is None
    assert read_state("") is None


def test_timed_event_keeps_its_time_and_timezone():
    starts, ends = to_utc("2026-12-10T19:00", None, False, "Africa/Cairo")
    event = SimpleNamespace(title="Gym", notes="", all_day=False, starts_at=starts, ends_at=ends)
    body = to_google(event, "Africa/Cairo")
    assert datetime.fromisoformat(body["start"]["dateTime"]) == datetime(
        2026, 12, 10, 17, tzinfo=UTC
    )
    assert body["start"]["timeZone"] == "Africa/Cairo"


def test_all_day_event_uses_local_dates_with_an_exclusive_end():
    starts, ends = to_utc("2026-12-20", "2026-12-23", True, "Africa/Cairo")
    event = SimpleNamespace(title="Trip", notes="", all_day=True, starts_at=starts, ends_at=ends)
    body = to_google(event, "Africa/Cairo")
    assert body["start"] == {"date": "2026-12-20"}
    assert body["end"] == {"date": "2026-12-24"}


def test_task_goes_to_google_tasks_as_its_local_day():
    starts, ends = to_utc("2026-12-13", None, True, "Africa/Cairo")
    task = SimpleNamespace(
        title="Renew passport", notes="", starts_at=starts, ends_at=ends, done=True
    )
    body = to_google_task(task, "Africa/Cairo")
    assert body["due"] == "2026-12-13T00:00:00.000Z"
    assert body["status"] == "completed"
