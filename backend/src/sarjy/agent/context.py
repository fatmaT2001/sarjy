from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass
class SarjyContext:
    """Passed with every run, so the middleware and tools know whose memory and calendar to use."""

    user_id: str
    conversation_id: str
    # "voice" when the reply is spoken by the voice worker, "text" when it is shown in the chat.
    channel: str = "text"
    # An IANA name such as "Africa/Cairo". The model reads and writes times in it.
    timezone: str = "UTC"
    # When true, the tools copy each change to Google Calendar and Sarjy does not offer to connect.
    google_connected: bool = False
    # Set during a call, to tell the page to reload the calendar. Typed chat learns it from the
    # tool events in the answer stream.
    on_calendar_change: Callable[[], Awaitable[None]] | None = None
