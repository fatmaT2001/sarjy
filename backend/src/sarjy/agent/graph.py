"""Sarjy's agent: one LangChain agent that typed chat and the voice worker both run.

The graph keeps no history of its own. Each run gets the conversation's summary and the messages
after it: from the database for typed chat, from LiveKit's chat context during a call.
"""

from collections.abc import AsyncIterator, Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware, ToolRetryMiddleware
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage

from sarjy.agent.context import SarjyContext
from sarjy.agent.middleware import load_memory, monitor_tool, sarjy_prompt
from sarjy.agent.models import chat_model, gemini, groq
from sarjy.agent.tools import update_memory

graph = create_agent(
    model=groq,
    tools=[update_memory],
    context_schema=SarjyContext,
    middleware=[
        load_memory,
        sarjy_prompt,
        monitor_tool,
        ToolRetryMiddleware(max_retries=3, backoff_factor=2.0, initial_delay=1.0),
        ModelFallbackMiddleware(gemini),
    ],
)


def to_message(role: str, text: str) -> HumanMessage | AIMessage:
    return HumanMessage(text) if role == "user" else AIMessage(text)


async def stream_answer(
    messages: list[BaseMessage], summary: str, context: SarjyContext, memory: str | None = None
) -> AsyncIterator[str]:
    """The answer's text as the model writes it. Without `memory`, the agent reads it itself."""
    state = {"messages": messages, "summary": summary}
    if memory is not None:
        state["memory"] = memory
    async for chunk, metadata in graph.astream(state, context=context, stream_mode="messages"):
        # Only the model's own words, never tool results.
        if (
            metadata["langgraph_node"] == "model"
            and isinstance(chunk, AIMessageChunk)
            and chunk.text
        ):
            yield chunk.text


async def generate_title(turns: Sequence[tuple[str, str]]) -> str:
    transcript = "\n".join(f"{role}: {text}" for role, text in turns[:30])
    response = await chat_model.ainvoke(
        "Write a short title, at most six words, for this conversation. "
        f"Reply with the title only, without quotes.\n\n{transcript}"
    )
    return response.text.strip().strip('"')[:160] or "New conversation"
