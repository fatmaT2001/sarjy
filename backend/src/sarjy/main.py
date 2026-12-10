import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy import calendar_sync
from sarjy.agent import graph as agent
from sarjy.agent.context import SarjyContext
from sarjy.agent.summary import SUMMARIZE_AFTER, summarize_old_messages
from sarjy.config import settings
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.events import EventRepository
from sarjy.data.repositories.google_connections import GoogleConnectionRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory, get_db_session
from sarjy.errors import Failure, failure_of, is_rate_limited
from sarjy.voice import create_voice_token

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sarjy")

app = FastAPI(title="Sarjy API", version="0.1.0")

BUSY = "Sarjy is getting too many requests right now. Please try again in a minute."


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Every error no route expected: logged with its request, answered with a plain message."""
    if is_rate_limited(error):
        logger.warning("%s %s: rate limited: %s", request.method, request.url.path, error)
        return JSONResponse(status_code=429, content={"detail": BUSY})
    logger.exception("%s %s failed", request.method, request.url.path)
    return JSONResponse(
        status_code=500, content={"detail": "Something went wrong on our side. Please try again."}
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

conversation_repository = ConversationRepository()
event_repository = EventRepository()
google_connection_repository = GoogleConnectionRepository()
message_repository = MessageRepository()
profile_repository = ProfileRepository()

# Seconds of quiet before a heartbeat. The browser gives up after several missed ones.
HEARTBEAT_EVERY = 5


async def with_heartbeats(events: AsyncIterator[dict]) -> AsyncIterator[dict]:
    """The events, plus a heartbeat whenever the run is quiet, so the browser can tell a long
    tool call from a dead connection."""
    queue: asyncio.Queue = asyncio.Queue()

    # The run stays in one task: cancelling a wait on the queue never touches it.
    async def pump():
        try:
            async for event in events:
                await queue.put(event)
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), HEARTBEAT_EVERY)
            except TimeoutError:
                yield {"type": "heartbeat"}
                continue
            if item is None:
                # Raises the run's own error, if it failed.
                await task
                return
            yield item
    finally:
        task.cancel()


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=160)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


class MemoryUpdate(BaseModel):
    long_term_memory: str = Field(max_length=12000)


class TimezoneUpdate(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)


# Supabase signs each session token. Checking the signature here, with Supabase's public keys
# (fetched once and cached), saves a call to Supabase on every request. A token signed with a new
# key makes the client fetch the keys again.
supabase_keys = jwt.PyJWKClient(
    f"{settings.supabase_url}/auth/v1/.well-known/jwks.json", lifespan=24 * 60 * 60
)


async def get_current_user(authorization: Annotated[str | None, Header()] = None) -> UUID:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required")
    access_token = authorization[7:].strip()
    try:
        key = await asyncio.to_thread(supabase_keys.get_signing_key_from_jwt, access_token)
        claims = jwt.decode(access_token, key.key, algorithms=["ES256"], audience="authenticated")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session"
        ) from exc
    return UUID(claims["sub"])


CurrentUser = Annotated[UUID, Depends(get_current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


def serialize_conversation(conversation) -> dict:
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
    }


def serialize_message(message) -> dict:
    return {
        "id": str(message.id),
        "conversation_id": str(message.conversation_id),
        "role": message.role,
        "content": message.content,
        "created_at": message.created_at,
    }


def serialize_event(event) -> dict:
    return {
        "id": str(event.id),
        "title": event.title,
        "start": event.starts_at,
        "end": event.ends_at,
        "all_day": event.all_day,
        "notes": event.notes,
        "kind": event.kind,
        "done": event.done,
        "synced": event.google_event_id is not None,
        "updated_at": event.updated_at,
    }


@app.get("/api/conversations")
async def list_conversations(user_id: CurrentUser, session: DatabaseSession) -> list[dict]:
    conversations = await conversation_repository.list_for_user(session, user_id)
    return [serialize_conversation(item) for item in conversations]


@app.post("/api/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate, user_id: CurrentUser, session: DatabaseSession
) -> dict:
    conversation = await conversation_repository.create(session, user_id, payload.title)
    return serialize_conversation(conversation)


@app.delete("/api/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> None:
    deleted = await conversation_repository.delete(session, conversation_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")


@app.get("/api/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> list[dict]:
    messages = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if messages is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return [serialize_message(item) for item in messages]


@app.post("/api/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: UUID, payload: MessageCreate, user_id: CurrentUser, session: DatabaseSession
) -> StreamingResponse:
    """Typed message outside a voice call: save it, stream the agent's answer, save the answer."""
    # The reads come before the save: its commit closes the session's one connection.
    conversation = await conversation_repository.get_owned(session, conversation_id, user_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    rows = await message_repository.list_after(
        session, conversation_id, conversation.summarized_until
    )
    profile = await profile_repository.get_by_id(session, user_id)
    google = await google_connection_repository.get(session, user_id)
    await message_repository.create(session, conversation_id, user_id, "user", payload.content)
    messages = [
        message for row in rows for message in agent.to_messages(row.role, row.content, row.steps)
    ]
    messages.append(agent.to_message("user", payload.content))

    async def run():
        started = time.perf_counter()
        first_word = None
        parts, steps = [], []
        async for event in agent.stream_events(
            messages,
            conversation.summary,
            SarjyContext(
                str(user_id),
                str(conversation_id),
                timezone=profile.timezone if profile else "UTC",
                google_connected=google is not None,
            ),
            memory=profile.long_term_memory if profile else "",
        ):
            if event["type"] == "steps":
                steps = event["steps"]
                continue
            if event["type"] == "text":
                first_word = first_word or time.perf_counter() - started
                parts.append(event["text"])
            yield event
        logger.warning(
            "typed reply: first word %.2fs, full answer %.2fs",
            first_word or 0,
            time.perf_counter() - started,
        )
        # The request's own session may already be closed once the response streams.
        async with SessionFactory() as db:
            await message_repository.create(
                db, conversation_id, user_id, "assistant", "".join(parts), steps
            )
        # The saved messages, with the user's new one and this answer.
        if len(rows) + 2 > SUMMARIZE_AFTER:
            await summarize_old_messages(conversation_id)

    async def answer():
        try:
            async for event in with_heartbeats(run()):
                yield json.dumps(event) + "\n"
        except Exception as error:
            failure = failure_of(error)
            if failure is Failure.RATE_LIMITED:
                logger.warning("typed reply: every model is rate limited: %s", error)
            else:
                logger.exception("typed reply failed")
            yield json.dumps({"type": "error", "reason": failure}) + "\n"
            return
        yield json.dumps({"type": "done"}) + "\n"

    return StreamingResponse(answer(), media_type="application/x-ndjson")


@app.post("/api/conversations/{conversation_id}/title")
async def generate_title(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> dict:
    history = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if history is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not history:
        raise HTTPException(status_code=409, detail="Conversation has no messages yet")
    title = await agent.generate_title([(m.role, m.content) for m in history])
    conversation = await conversation_repository.update_title(
        session, conversation_id, user_id, title
    )
    return serialize_conversation(conversation)


@app.post("/api/conversations/{conversation_id}/voice")
async def start_voice(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> dict[str, str]:
    if await conversation_repository.get_owned(session, conversation_id, user_id) is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return create_voice_token(user_id, conversation_id)


@app.get("/api/memory")
async def get_memory(user_id: CurrentUser, session: DatabaseSession) -> dict[str, str]:
    profile = await profile_repository.get_by_id(session, user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="User profile not found")
    return {"long_term_memory": profile.long_term_memory}


@app.put("/api/memory")
async def update_memory(
    payload: MemoryUpdate, user_id: CurrentUser, session: DatabaseSession
) -> dict[str, str]:
    profile = await profile_repository.update_memory(session, user_id, payload.long_term_memory)
    if profile is None:
        raise HTTPException(status_code=404, detail="User profile not found")
    return {"long_term_memory": profile.long_term_memory}


@app.put("/api/profile/timezone", status_code=status.HTTP_204_NO_CONTENT)
async def update_timezone(
    payload: TimezoneUpdate, user_id: CurrentUser, session: DatabaseSession
) -> None:
    try:
        ZoneInfo(payload.timezone)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Unknown timezone") from exc
    await profile_repository.update_timezone(session, user_id, payload.timezone)


@app.get("/api/events")
async def list_events(
    start: datetime, end: datetime, user_id: CurrentUser, session: DatabaseSession
) -> list[dict]:
    """The events that overlap the range the calendar shows. Both ends carry a UTC offset."""
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(status_code=422, detail="start and end need a UTC offset")
    events = await event_repository.list_between(session, user_id, start, end)
    return [serialize_event(item) for item in events]


@app.get("/api/google")
async def google_status(user_id: CurrentUser, session: DatabaseSession) -> dict[str, bool]:
    return {"connected": await google_connection_repository.get(session, user_id) is not None}


@app.post("/api/google/connect")
async def connect_google(user_id: CurrentUser) -> dict[str, str]:
    """The Google consent page the browser goes to. Google sends the user back to the callback."""
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google Calendar is not set up")
    return {"url": calendar_sync.consent_url(user_id)}


@app.get("/api/google/callback")
async def google_callback(
    session: DatabaseSession, state: str = "", code: str = ""
) -> RedirectResponse:
    # Google's redirect carries no session token; the signed state says whose calendar it is.
    user_id = calendar_sync.read_state(state)
    if user_id is None or not code:
        return RedirectResponse(f"{settings.frontend_url}/?google=failed")
    try:
        refresh_token = await calendar_sync.exchange_code(code)
    except Exception:
        logger.exception("Google sign-in for the calendar failed")
        return RedirectResponse(f"{settings.frontend_url}/?google=failed")
    profile = await profile_repository.get_by_id(session, user_id)
    await google_connection_repository.save(session, user_id, refresh_token)
    await calendar_sync.copy_upcoming(user_id, profile.timezone if profile else "UTC")
    return RedirectResponse(f"{settings.frontend_url}/?google=connected")


@app.delete("/api/google", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_google(user_id: CurrentUser, session: DatabaseSession) -> None:
    connection = await google_connection_repository.delete(session, user_id)
    if connection is not None:
        await calendar_sync.revoke(connection.refresh_token)
