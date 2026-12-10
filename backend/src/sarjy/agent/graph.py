"""Sarjy's agent: one LangChain agent that typed chat and the voice worker both run.

The graph keeps no history of its own. Each run gets the conversation's summary and the messages
after it, each reply with the tool calls and answers behind it: from the database for typed chat,
from LiveKit's chat context during a call.
"""

from collections.abc import AsyncIterator, Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware, ToolRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    ToolMessage,
    messages_from_dict,
    messages_to_dict,
)
from sqlalchemy.exc import DBAPIError

from sarjy.agent.context import SarjyContext
from sarjy.agent.middleware import load_user, log_model_errors, monitor_tool, sarjy_prompt
from sarjy.agent.models import chat_model, gemini, groq, muse
from sarjy.agent.tools import list_events, update_calendar, update_memory


def build_graph(model: BaseChatModel, fallbacks: Sequence[BaseChatModel] = (groq, gemini)):
    return create_agent(
        model=model,
        tools=[list_events, update_calendar, update_memory],
        context_schema=SarjyContext,
        middleware=[
            load_user,
            sarjy_prompt,
            monitor_tool,
            # Only failures a second try can fix. The model fixes its own bad input from the tool's answer.
            ToolRetryMiddleware(
                max_retries=3,
                retry_on=(DBAPIError, OSError, TimeoutError),
                backoff_factor=2.0,
                initial_delay=1.0,
            ),
            *([ModelFallbackMiddleware(*fallbacks)] if fallbacks else []),
            log_model_errors,
        ],
    )


graph = build_graph(muse)


def to_message(role: str, text: str) -> HumanMessage | AIMessage:
    return HumanMessage(text) if role == "user" else AIMessage(text)


def to_step(message: AIMessage | ToolMessage) -> AIMessage | ToolMessage:
    """What a run keeps of a tool call or a tool's answer. The words are saved as the answer, so
    a call keeps only its tool calls."""
    if isinstance(message, ToolMessage):
        return ToolMessage(
            message.text,
            tool_call_id=message.tool_call_id,
            name=message.name,
            status=message.status,
        )
    return AIMessage("", tool_calls=message.tool_calls)


def to_messages(role: str, text: str, steps: list[dict]) -> list[BaseMessage]:
    """A saved message as the agent sees it: a reply's tool calls and their answers, then its
    words."""
    return [*messages_from_dict(steps), to_message(role, text)]


async def stream_events(
    messages: list[BaseMessage], summary: str, context: SarjyContext, memory: str | None = None
) -> AsyncIterator[dict]:
    """The run as events: the answer's text as the model writes it, each tool's start and end,
    and last the run's steps, to save with the answer. Without `memory`, the agent reads it
    itself."""
    state = {"messages": messages, "summary": summary}
    if memory is not None:
        state["memory"] = memory
    wrote, tool_since = False, False
    steps = []
    async for mode, payload in graph.astream(
        state, context=context, stream_mode=["messages", "updates"]
    ):
        if mode == "messages":
            chunk, metadata = payload
            # Only the model's own words, never tool results.
            if (
                metadata["langgraph_node"] == "model"
                and isinstance(chunk, AIMessageChunk)
                and chunk.text
            ):
                # Text before and after a tool are separate thoughts, so they go on separate lines.
                if wrote and tool_since:
                    yield {"type": "text", "text": "\n"}
                wrote, tool_since = True, False
                yield {"type": "text", "text": chunk.text}
            continue
        tool_since = tool_since or "tools" in payload
        for node, update in payload.items():
            for message in (update or {}).get("messages", []):
                if node == "model" and message.tool_calls:
                    steps.append(to_step(message))
                    for call in message.tool_calls:
                        yield {"type": "tool_start", "name": call["name"]}
                elif node == "tools":
                    steps.append(to_step(message))
                    # A tool that still fails after its retries comes back as an error message.
                    yield {
                        "type": "tool_end",
                        "name": message.name,
                        "ok": message.status != "error",
                    }
    yield {"type": "steps", "steps": messages_to_dict(steps)}


async def generate_title(turns: Sequence[tuple[str, str]]) -> str:
    transcript = "\n".join(f"{role}: {text}" for role, text in turns[:30])
    response = await chat_model.ainvoke(
        "Write a short title, at most six words, for this conversation. "
        f"Reply with the title only, without quotes.\n\n{transcript}"
    )
    return response.text.strip().strip('"')[:160] or "New conversation"
