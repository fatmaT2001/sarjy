"""Sarjy's agent: one LangChain agent that typed chat and the voice worker both run.

The graph keeps no history of its own. Each run gets the conversation's summary and the messages
after it: from the database for typed chat, from LiveKit's chat context during a call.
"""

from collections.abc import Sequence
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware, ToolRetryMiddleware
from langchain_core.messages import AIMessage, HumanMessage

from sarjy.agent.context import SarjyContext
from sarjy.agent.middleware import load_memory, monitor_tool, sarjy_prompt
from sarjy.agent.models import chat_model, gemini, groq
from sarjy.agent.tools import update_memory
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.session import SessionFactory

conversation_repository = ConversationRepository()
message_repository = MessageRepository()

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


async def reply(user_id: UUID, conversation_id: UUID) -> str:
    """The answer to the conversation's latest user message."""
    async with SessionFactory() as db:
        conversation = await conversation_repository.get_owned(db, conversation_id, user_id)
        rows = await message_repository.list_after(
            db, conversation_id, conversation.summarized_until
        )
    result = await graph.ainvoke(
        {
            "messages": [to_message(row.role, row.content) for row in rows],
            "summary": conversation.summary,
        },
        context=SarjyContext(str(user_id), str(conversation_id)),
    )
    return result["messages"][-1].text


async def generate_title(turns: Sequence[tuple[str, str]]) -> str:
    transcript = "\n".join(f"{role}: {text}" for role, text in turns[:30])
    response = await chat_model.ainvoke(
        "Write a short title, at most six words, for this conversation. "
        f"Reply with the title only, without quotes.\n\n{transcript}"
    )
    return response.text.strip().strip('"')[:160] or "New conversation"
