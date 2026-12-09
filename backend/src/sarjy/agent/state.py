from typing import NotRequired

from langchain.agents import AgentState


class SarjyState(AgentState):
    memory: NotRequired[str]
    # Given by the caller with the messages that come after it.
    summary: NotRequired[str]
