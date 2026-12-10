from datetime import datetime
from zoneinfo import ZoneInfo

from sarjy.agent.prompt import build_prompt


def test_prompt_includes_memory():
    assert "Favorite color: green." in build_prompt("Favorite color: green.", "", "text")


def test_prompt_says_when_memory_is_empty():
    assert "Nothing yet." in build_prompt("", "", "text")


def test_prompt_includes_summary_only_when_there_is_one():
    assert "We planned a trip to Cairo." in build_prompt("", "We planned a trip to Cairo.", "text")
    assert "Summary of the earlier part" not in build_prompt("", "", "text")


def test_prompt_gives_the_users_date_weekday_and_timezone():
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    prompt = build_prompt("", "", "text", "Asia/Tokyo")
    assert f"{now:%A %Y-%m-%d}" in prompt
    assert "timezone Asia/Tokyo" in prompt


def test_voice_style_comes_last_and_only_in_calls():
    assert build_prompt("", "", "voice").rstrip().endswith("briefly to repeat.")
    assert "read aloud" not in build_prompt("", "", "text")


def test_offer_to_connect_google_only_when_not_connected():
    assert "has not connected" in build_prompt("", "", "text", google_connected=False)
    assert "copied there too" in build_prompt("", "", "text", google_connected=True)
    assert "has not connected" not in build_prompt("", "", "text", google_connected=True)


def test_calendar_is_shown():
    calendar = "From 2026-12-03 (Thursday) to 2027-01-09 (Saturday), both included:\ne1 | Gym | …"
    assert calendar in build_prompt("", "", "text", calendar=calendar)
