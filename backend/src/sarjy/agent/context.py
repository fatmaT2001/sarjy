from dataclasses import dataclass


@dataclass
class SarjyContext:
    """Passed with every run, so the middleware and tools know whose memory to read and write."""

    user_id: str
    conversation_id: str
    # "voice" when the reply is spoken by the voice worker, "text" when it is shown in the chat.
    channel: str = "text"
