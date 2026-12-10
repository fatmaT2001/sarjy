from typing import NotRequired

from langchain.agents import AgentState


class SarjyState(AgentState):
    memory: NotRequired[str]
    # The calendar around today, read at the start of each run.
    calendar: NotRequired[str]
    # Given by the caller with the messages that come after it.
    summary: NotRequired[str]
