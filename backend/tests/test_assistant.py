from sarjy.assistant import build_instructions


def test_instructions_include_memory():
    assert "Favorite color: green." in build_instructions("Favorite color: green.")


def test_instructions_say_when_memory_is_empty():
    assert "Nothing yet." in build_instructions("")
