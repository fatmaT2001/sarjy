"""LiveKit voice worker: one Gemini Live session per call, primed with the user's memory and the
conversation's recent messages. Every spoken or typed turn is saved to the conversation."""

import asyncio
import json
from uuid import UUID

from dotenv import load_dotenv

load_dotenv()  # the LiveKit CLI reads LIVEKIT_* from the process environment

from google.genai import types  # noqa: E402
from livekit.agents import (  # noqa: E402
    Agent,
    AgentServer,
    AgentSession,
    ChatContext,
    ConversationItemAddedEvent,
    JobContext,
    RunContext,
    cli,
    function_tool,
    room_io,
)
from livekit.plugins import google  # noqa: E402

from sarjy.assistant import HISTORY_LIMIT, MEMORY_TOOL_DESCRIPTION, build_instructions  # noqa: E402
from sarjy.config import settings  # noqa: E402
from sarjy.data.repositories.messages import MessageRepository  # noqa: E402
from sarjy.data.repositories.profiles import ProfileRepository  # noqa: E402
from sarjy.data.session import SessionFactory  # noqa: E402
from sarjy.voice import AGENT_NAME  # noqa: E402

message_repository = MessageRepository()
profile_repository = ProfileRepository()


class SarjyAgent(Agent):
    def __init__(self, user_id: UUID, memory: str, chat_ctx: ChatContext) -> None:
        super().__init__(instructions=build_instructions(memory), chat_ctx=chat_ctx)
        self._user_id = user_id

    @function_tool(description=MEMORY_TOOL_DESCRIPTION)
    async def update_memory(self, context: RunContext, memory: str) -> str:
        async with SessionFactory() as db:
            await profile_repository.update_memory(db, self._user_id, memory)
        await self.update_instructions(build_instructions(memory))
        return "Saved."


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def sarjy_voice(ctx: JobContext) -> None:
    metadata = json.loads(ctx.job.metadata)
    user_id = UUID(metadata["user_id"])
    conversation_id = UUID(metadata["conversation_id"])

    async with SessionFactory() as db:
        profile = await profile_repository.get_by_id(db, user_id)
        history = await message_repository.list_recent(db, conversation_id, HISTORY_LIMIT)
    chat_ctx = ChatContext.empty()
    for message in history:
        chat_ctx.add_message(role=message.role, content=message.content)

    session = AgentSession(
        llm=google.realtime.RealtimeModel(
            model=settings.gemini_live_model,
            api_key=settings.gemini_api_key,
            voice=settings.gemini_live_voice,
            # Drops the oldest turns instead of ending the session when the context fills up.
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
        )
    )

    # One save at a time keeps the saved order the same as the spoken order.
    save_lock = asyncio.Lock()
    saves: set[asyncio.Task] = set()

    async def save(role: str, content: str) -> None:
        async with save_lock, SessionFactory() as db:
            await message_repository.create(db, conversation_id, user_id, role, content)

    @session.on("conversation_item_added")
    def _on_item(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if item.type != "message" or item.role not in ("user", "assistant") or not item.text_content:
            return
        task = asyncio.create_task(save(item.role, item.text_content))
        saves.add(task)
        task.add_done_callback(saves.discard)

    async def finish_saves(_reason: str) -> None:
        await asyncio.gather(*list(saves), return_exceptions=True)

    ctx.add_shutdown_callback(finish_saves)

    await session.start(
        agent=SarjyAgent(user_id, profile.long_term_memory if profile else "", chat_ctx),
        room=ctx.room,
        room_options=room_io.RoomOptions(delete_room_on_close=True),
    )
    await ctx.connect()
    session.generate_reply(
        instructions="Greet the user in one short sentence. If you have talked before, pick up naturally."
    )


if __name__ == "__main__":
    cli.run_app(server)
