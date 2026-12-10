"""LiveKit voice worker, in LiveKit's pattern for LangChain agents: LiveKit's chat context holds the
call's conversation, and Sarjy's agent (graph.py) answers each turn from it.

The call starts from the conversation's summary and saved messages, and every message is saved as
it is committed, so typed chat and later calls pick up where the call ended.
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import UUID

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ChatContext,
    ConversationItemAddedEvent,
    ErrorEvent,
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
from sarjy.agent.graph import graph, stream_events, to_messages
from sarjy.agent.speech import make_stt
from sarjy.agent.summary import SUMMARIZE_AFTER, summarize_old_messages
from sarjy.config import settings
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.google_connections import GoogleConnectionRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory
from sarjy.errors import Failure, failure_of, is_rate_limited
from sarjy.voice import AGENT_NAME

logger = logging.getLogger("sarjy.voice")

conversation_repository = ConversationRepository()
google_connection_repository = GoogleConnectionRepository()
message_repository = MessageRepository()
profile_repository = ProfileRepository()

ARABIC = re.compile(r"[؀-ۿ]")

# What Sarjy says when no model can answer.
SORRY = {
    Failure.RATE_LIMITED: "I'm getting a lot of requests right now. Give me a minute, then ask me again.",
    Failure.FAILED: "Sorry, something went wrong on my side. Could you say that again?",
}


class SarjyAgent(Agent):
    def __init__(
        self,
        context: SarjyContext,
        summary: str,
        chat_ctx: ChatContext,
        steps: dict[str, list[dict]],
        show_tool: Callable[[str], Awaitable[None]],
    ) -> None:
        # The adapter is the session's LLM; llm_node runs the same graph and picks what is spoken.
        super().__init__(
            instructions="",  # the agent's middleware writes the prompt
            chat_ctx=chat_ctx,
            llm=langchain.LLMAdapter(graph=graph, context=context),
        )
        self.context = context
        self.summary = summary
        # How many of the call's first messages the summary covers, so they are not sent again.
        self.summarized = 0
        # Each reply's tool calls and answers, by its chat item id: LiveKit keeps only the words.
        self.steps = steps
        # The latest answer's, until its reply is added to the chat.
        self.last_steps: list[dict] = []
        self.show_tool = show_tool

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list, model_settings: Any
    ) -> AsyncIterator[str]:
        items = [
            item
            for item in chat_ctx.messages()
            if item.role in ("user", "assistant") and item.text_content
        ][self.summarized :]
        messages = [
            message
            for item in items
            for message in to_messages(item.role, item.text_content, self.steps.get(item.id, []))
        ]
        self.last_steps = []
        spoke = False
        try:
            async for event in stream_events(messages, self.summary, self.context):
                if event["type"] == "text":
                    spoke = True
                    yield event["text"]
                elif event["type"] == "tool_start":
                    await self.show_tool(event["name"])
                elif event["type"] == "tool_end":
                    await self.show_tool("")
                elif event["type"] == "steps":
                    self.last_steps = event["steps"]
        except Exception as error:
            # Said out loud: silence on a call sounds like a dead line.
            failure = failure_of(error)
            if failure is Failure.RATE_LIMITED:
                logger.warning("[voice] every model is rate limited: %s", error)
            else:
                logger.exception("[voice] answer failed")
            if not spoke:
                yield SORRY[failure]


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
    steps = {}
    for row in rows:
        steps[chat_ctx.add_message(role=row.role, content=row.content).id] = row.steps

    async def calendar_changed() -> None:
        # The page reloads its calendar when this arrives.
        await ctx.room.local_participant.publish_data(b"changed", topic="calendar")

    async def show_tool(name: str) -> None:
        """Tells the page which tool runs, or that none does, for its status line."""
        try:
            await ctx.room.local_participant.publish_data(name.encode(), topic="tool")
        except Exception:
            # Only the status line misses it; the answer goes on.
            logger.exception("[voice] tool status message failed")

    agent = SarjyAgent(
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
        steps,
        show_tool,
    )

    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=make_stt(),
        tts=inference.TTS(
            model=settings.tts_model,
            voice=settings.tts_voice,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
            **(
                {"extra_kwargs": {"style": settings.tts_style}}
                if "gemini" in settings.tts_model
                else {}
            ),
        ),
        turn_handling=TurnHandlingOptions(turn_detection=MultilingualModel()),
    )

    @session.on("error")
    def _on_error(event: ErrorEvent) -> None:
        # Speech to text, the voice and the model each report their failures here.
        kind = "rate limited" if is_rate_limited(event.error) else "failed"
        logger.error("[voice] %s %s: %s", type(event.source).__name__, kind, event.error)

    if settings.tts_arabic_language:

        @session.on("user_input_transcribed")
        def _on_transcript(event: UserInputTranscribedEvent) -> None:
            # The voice speaks the language the user just spoke.
            if event.is_final:
                session.tts.update_options(
                    language=settings.tts_arabic_language
                    if ARABIC.search(event.transcript)
                    else "en"
                )

    # One save at a time keeps the saved order the same as the spoken order.
    save_lock = asyncio.Lock()
    saves: set[asyncio.Task] = set()

    async def save(role: str, content: str, steps: list[dict]) -> None:
        async with save_lock, SessionFactory() as db:
            await message_repository.create(db, conversation_id, user_id, role, content, steps)

    # Messages after the summary, and the fold that runs while the call goes on, as typed chat
    # does after each message, so a long call's turns don't grow slower.
    unsummarized = len(rows)
    folding: asyncio.Task | None = None

    async def fold() -> None:
        nonlocal unsummarized
        await asyncio.gather(*saves, return_exceptions=True)
        folded = await summarize_old_messages(conversation_id)
        if folded:
            agent.summary, count = folded
            agent.summarized += count
            unsummarized -= count

    @session.on("conversation_item_added")
    def _on_item(event: ConversationItemAddedEvent) -> None:
        nonlocal unsummarized, folding
        item = event.item
        if item.type == "message" and item.role in ("user", "assistant") and item.text_content:
            steps = []
            if item.role == "assistant":
                steps, agent.last_steps = agent.last_steps, []
                agent.steps[item.id] = steps
            task = asyncio.create_task(save(item.role, item.text_content, steps))
            saves.add(task)
            task.add_done_callback(saves.discard)
            unsummarized += 1
            running = folding is not None and not folding.done()
            if item.role == "assistant" and unsummarized > SUMMARIZE_AFTER and not running:
                folding = asyncio.create_task(fold())

    async def finish(_reason: str) -> None:
        if folding:
            await asyncio.gather(folding, return_exceptions=True)
        await asyncio.gather(*saves, return_exceptions=True)
        await summarize_old_messages(conversation_id)

    ctx.add_shutdown_callback(finish)

    await session.start(
        agent=agent,
        room=ctx.room,
        room_options=room_io.RoomOptions(delete_room_on_close=True),
    )
    await ctx.connect()


if __name__ == "__main__":
    cli.run_app(server)
