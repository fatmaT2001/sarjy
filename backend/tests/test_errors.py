from types import SimpleNamespace

from sarjy.errors import is_rate_limited


class RateLimitError(Exception):
    pass


def test_status_429_is_rate_limited():
    error = Exception("refused")
    error.status_code = 429
    assert is_rate_limited(error)


def test_status_on_the_response_counts_too():
    error = Exception("refused")
    error.response = SimpleNamespace(status_code=429)
    assert is_rate_limited(error)


def test_provider_names_and_messages_are_recognised():
    assert is_rate_limited(RateLimitError("slow down"))
    assert is_rate_limited(Exception("429 RESOURCE_EXHAUSTED: quota"))
    assert is_rate_limited(Exception("Too Many Requests"))


def test_other_failures_are_not_rate_limits():
    assert not is_rate_limited(Exception("connection reset"))
    assert not is_rate_limited(Exception("model returned 4290 tokens"))
