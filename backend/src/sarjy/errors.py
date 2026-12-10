import re
from enum import StrEnum

TOO_MANY = re.compile(r"\b429\b|rate.?limit|resource.?exhausted|too many requests", re.IGNORECASE)


class Failure(StrEnum):
    """Why an answer failed, as the browser and the voice worker tell the user."""

    RATE_LIMITED = "rate_limited"
    FAILED = "failed"


def is_rate_limited(error: object) -> bool:
    """True when a provider refused for too many requests. Each SDK raises its own error type
    (OpenAI's, Groq's, Google's, httpx's), so this reads the status code, then the name and text."""
    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    return status == 429 or bool(TOO_MANY.search(f"{type(error).__name__} {error}"))


def failure_of(error: object) -> Failure:
    return Failure.RATE_LIMITED if is_rate_limited(error) else Failure.FAILED
