from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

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
        id=uuid4(), title="Gym", starts_at=starts, ends_at=ends, all_day=False, notes=""
    )
    assert describe(event, "Africa/Cairo").endswith("| Gym | 2026-12-10 (Thursday) 19:00 to 20:00")


def test_all_day_event_names_its_last_day():
    starts, ends = to_utc("2026-12-20", "2026-12-23", True, "Africa/Cairo")
    event = SimpleNamespace(
        id=uuid4(), title="Trip", starts_at=starts, ends_at=ends, all_day=True, notes=""
    )
    assert describe(event, "Africa/Cairo").endswith(
        "2026-12-20 (Sunday) to 2026-12-23 (Wednesday), all day"
    )
