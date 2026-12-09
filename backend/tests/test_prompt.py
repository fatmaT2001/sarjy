from sarjy.agent.prompt import build_prompt


def test_prompt_includes_memory():
    assert "Favorite color: green." in build_prompt("Favorite color: green.", "", "text")


def test_prompt_says_when_memory_is_empty():
    assert "Nothing yet." in build_prompt("", "", "text")


def test_prompt_includes_summary_only_when_there_is_one():
    assert "We planned a trip to Cairo." in build_prompt("", "We planned a trip to Cairo.", "text")
    assert "Summary of the earlier part" not in build_prompt("", "", "text")


def test_voice_replies_avoid_markdown():
    assert "spoken aloud" in build_prompt("", "", "voice")
    assert "spoken aloud" not in build_prompt("", "", "text")
