import asyncio
import json

from langchain.agents import create_agent
from langchain.agents.middleware import ToolRetryMiddleware
from langchain.tools import tool
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_core.outputs import ChatGenerationChunk

from sarjy import main
from sarjy.agent import graph as agent
from sarjy.agent.context import SarjyContext


class ScriptedModel(GenericFakeChatModel):
    """Streams each scripted reply as one chunk, tool calls included."""

    def bind_tools(self, tools, **kwargs):
        return self

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        reply = next(self.messages)
        calls = [
            {"name": call["name"], "args": json.dumps(call["args"]), "id": call["id"], "index": i}
            for i, call in enumerate(reply.tool_calls)
        ]
        yield ChatGenerationChunk(
            message=AIMessageChunk(content=reply.content, tool_call_chunks=calls)
        )


@tool
async def remember(fact: str) -> str:
    """Remember a fact."""
    return "Saved."


@tool
async def broken(fact: str) -> str:
    """Always fails."""
    raise RuntimeError("down")


async def collect(events):
    return [event async for event in events]


def test_events_report_each_tool_and_the_answer(monkeypatch):
    model = ScriptedModel(
        messages=iter(
            [
                AIMessage(
                    "",
                    tool_calls=[
                        {"name": "remember", "args": {"fact": "likes tea"}, "id": "1"},
                        {"name": "broken", "args": {"fact": "x"}, "id": "2"},
                    ],
                ),
                AIMessage("Noted."),
            ]
        )
    )
    fake = create_agent(
        model=model,
        tools=[remember, broken],
        middleware=[ToolRetryMiddleware(max_retries=1, initial_delay=0.01)],
    )
    monkeypatch.setattr(agent, "graph", fake)

    events = asyncio.run(
        collect(agent.stream_events([HumanMessage("hi")], "", SarjyContext("u", "c"), memory=""))
    )

    *shown, last = events
    assert shown == [
        {"type": "tool_start", "name": "remember"},
        {"type": "tool_start", "name": "broken"},
        {"type": "tool_end", "name": "remember", "ok": True},
        {"type": "tool_end", "name": "broken", "ok": False},
        {"type": "text", "text": "Noted."},
    ]
    # The steps come last, and rebuild before the answer they led to.
    assert last["type"] == "steps"
    call, *answers, reply = agent.to_messages("assistant", "Noted.", last["steps"])
    assert [c["id"] for c in call.tool_calls] == ["1", "2"]
    assert [(a.tool_call_id, a.status) for a in answers] == [("1", "success"), ("2", "error")]
    assert reply == AIMessage("Noted.")


def test_only_the_final_answer_is_text(monkeypatch):
    model = ScriptedModel(
        messages=iter(
            [
                AIMessage(
                    "Got it.",
                    tool_calls=[{"name": "remember", "args": {"fact": "likes tea"}, "id": "1"}],
                ),
                AIMessage("Noted."),
            ]
        )
    )
    monkeypatch.setattr(agent, "graph", create_agent(model=model, tools=[remember]))

    events = asyncio.run(
        collect(agent.stream_events([HumanMessage("hi")], "", SarjyContext("u", "c"), memory=""))
    )

    # "Got it." came with a tool call, so the status covered it.
    assert [e["text"] for e in events if e["type"] == "text"] == ["Noted."]


def test_quiet_run_gets_heartbeats(monkeypatch):
    monkeypatch.setattr(main, "HEARTBEAT_EVERY", 0.01)

    async def slow():
        await asyncio.sleep(0.05)
        yield {"type": "text", "text": "hi"}

    events = asyncio.run(collect(main.with_heartbeats(slow())))

    assert events[0] == {"type": "heartbeat"}
    assert events[-1] == {"type": "text", "text": "hi"}


def test_run_failure_reaches_the_caller():
    async def failing():
        yield {"type": "text", "text": "half"}
        raise RuntimeError("model down")

    async def run():
        received = []
        try:
            async for event in main.with_heartbeats(failing()):
                received.append(event)
        except RuntimeError as error:
            return received, str(error)

    assert asyncio.run(run()) == ([{"type": "text", "text": "half"}], "model down")
