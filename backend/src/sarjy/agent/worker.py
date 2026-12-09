"""LiveKit voice worker, in LiveKit's pattern for LangChain agents: LiveKit's chat context holds the
call's conversation, and Sarjy's agent (graph.py) answers each turn from it.

The call starts from the conversation's summary and saved messages, and every message is saved as
it is committed, so typed chat and later calls pick up where the call ended.
"""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ChatContext,
    ConversationItemAddedEvent,
    JobContext,
    JobProcess,
    TurnHandlingOptions,
    UserInputTranscribedEvent,
    cli,
    inference,
    llm,
    room_io,
)
from livekit.plugins import langchain, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

from sarjy.agent.context import SarjyContext
from sarjy.agent.graph import graph, stream_answer, to_message
from sarjy.agent.summary import summarize_old_messages
from sarjy.config import settings
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.google_connections import GoogleConnectionRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory
from sarjy.voice import AGENT_NAME

conversation_repository = ConversationRepository()
google_connection_repository = GoogleConnectionRepository()
message_repository = MessageRepository()
profile_repository = ProfileRepository()

ARABIC = re.compile(r"[؀-ۿ]")


class SarjyAgent(Agent):
    def __init__(self, context: SarjyContext, summary: str, chat_ctx: ChatContext) -> None:
        # The adapter is the session's LLM; llm_node runs the same graph and picks what is spoken.
        super().__init__(
            instructions="",  # the agent's middleware writes the prompt
            chat_ctx=chat_ctx,
            llm=langchain.LLMAdapter(graph=graph, context=context),
        )
        self.context = context
        self.summary = summary

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list, model_settings: Any
    ) -> AsyncIterator[str]:
        messages = [
            to_message(item.role, item.text_content)
            for item in chat_ctx.messages()
            if item.role in ("user", "assistant") and item.text_content
        ]
        async for text in stream_answer(messages, self.summary, self.context):
            yield text


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()


server = AgentServer(
    ws_url=settings.livekit_url,
    api_key=settings.livekit_api_key,
    api_secret=settings.livekit_api_secret,
)
server.setup_fnc = prewarm


@server.rtc_session(agent_name=AGENT_NAME)
async def sarjy_voice(ctx: JobContext) -> None:
    metadata = json.loads(ctx.job.metadata)
    user_id, conversation_id = UUID(metadata["user_id"]), UUID(metadata["conversation_id"])

    async with SessionFactory() as db:
        conversation = await conversation_repository.get_owned(db, conversation_id, user_id)
        rows = await message_repository.list_after(
            db, conversation_id, conversation.summarized_until
        )
        profile = await profile_repository.get_by_id(db, user_id)
        google = await google_connection_repository.get(db, user_id)
    chat_ctx = ChatContext.empty()
    for row in rows:
        chat_ctx.add_message(role=row.role, content=row.content)

    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=inference.STT(
            model=settings.stt_model,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
            extra_kwargs={"language_codes": ["ar", "en"]},
        ),
        tts=inference.TTS(
            model=settings.tts_model,
            voice=settings.tts_voice,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
        ),
        turn_handling=TurnHandlingOptions(turn_detection=MultilingualModel()),
    )

    @session.on("user_input_transcribed")
    def _on_transcript(event: UserInputTranscribedEvent) -> None:
        # The voice speaks the language the user just spoke.
        if event.is_final:
            session.tts.update_options(language="ar" if ARABIC.search(event.transcript) else "en")

    # One save at a time keeps the saved order the same as the spoken order.
    save_lock = asyncio.Lock()
    saves: set[asyncio.Task] = set()

    async def save(role: str, content: str) -> None:
        async with save_lock, SessionFactory() as db:
            await message_repository.create(db, conversation_id, user_id, role, content)

    @session.on("conversation_item_added")
    def _on_item(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if item.type == "message" and item.role in ("user", "assistant") and item.text_content:
            task = asyncio.create_task(save(item.role, item.text_content))
            saves.add(task)
            task.add_done_callback(saves.discard)

    async def calendar_changed() -> None:
        # The page reloads its calendar when this arrives.
        await ctx.room.local_participant.publish_data(b"changed", topic="calendar")

    async def finish(_reason: str) -> None:
        await asyncio.gather(*saves, return_exceptions=True)
        await summarize_old_messages(conversation_id)

    ctx.add_shutdown_callback(finish)

    await session.start(
        agent=SarjyAgent(
            SarjyContext(
                str(user_id),
                str(conversation_id),
                channel="voice",
                timezone=profile.timezone if profile else "UTC",
                google_connected=google is not None,
                on_calendar_change=calendar_changed,
            ),
            conversation.summary,
            chat_ctx,
        ),
        room=ctx.room,
        room_options=room_io.RoomOptions(delete_room_on_close=True),
    )
    await ctx.connect()


if __name__ == "__main__":
    cli.run_app(server)
