from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
import httpx
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy import assistant
from sarjy.config import settings
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import engine, get_db_session
from sarjy.voice import create_voice_token


app = FastAPI(title="Sarjy API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

conversation_repository = ConversationRepository()
message_repository = MessageRepository()
profile_repository = ProfileRepository()


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=160)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=160)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


class MemoryUpdate(BaseModel):
    long_term_memory: str = Field(max_length=12000)


async def get_current_user(authorization: Annotated[str | None, Header()] = None) -> UUID:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required")
    access_token = authorization[7:].strip()
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                f"{settings.supabase_url}/auth/v1/user",
                headers={"apikey": settings.supabase_anon_key, "Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            user_id = response.json()["id"]
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session") from exc
    return UUID(user_id)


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


@app.get("/api/health")
async def health() -> dict[str, str]:
    try:
        async with engine.connect() as connection:
            await connection.exec_driver_sql("select 1")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "ok"}


@app.get("/api/conversations")
async def list_conversations(user_id: CurrentUser, session: DatabaseSession) -> list[dict]:
    conversations = await conversation_repository.list_for_user(session, user_id)
    return [serialize_conversation(item) for item in conversations]


@app.post("/api/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(payload: ConversationCreate, user_id: CurrentUser, session: DatabaseSession) -> dict:
    conversation = await conversation_repository.create(session, user_id, payload.title)
    return serialize_conversation(conversation)


@app.patch("/api/conversations/{conversation_id}")
async def update_conversation(conversation_id: UUID, payload: ConversationUpdate, user_id: CurrentUser, session: DatabaseSession) -> dict:
    conversation = await conversation_repository.update_title(session, conversation_id, user_id, payload.title)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return serialize_conversation(conversation)


@app.delete("/api/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> None:
    deleted = await conversation_repository.delete(session, conversation_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")


@app.get("/api/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> list[dict]:
    messages = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if messages is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return [serialize_message(item) for item in messages]


@app.post("/api/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(conversation_id: UUID, payload: MessageCreate, user_id: CurrentUser, session: DatabaseSession) -> list[dict]:
    """Typed message outside a voice call: save it, answer with the text model, save the answer."""
    user_message = await message_repository.create(session, conversation_id, user_id, "user", payload.content)
    if user_message is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    profile = await profile_repository.get_by_id(session, user_id)
    history = await message_repository.list_recent(session, conversation_id, assistant.HISTORY_LIMIT)

    async def save_memory(memory: str) -> None:
        await profile_repository.update_memory(session, user_id, memory)

    answer = await assistant.reply(history, profile.long_term_memory if profile else "", save_memory)
    assistant_message = await message_repository.create(
        session, conversation_id, user_id, "assistant", answer or "Sorry, I couldn't answer that."
    )
    return [serialize_message(user_message), serialize_message(assistant_message)]


@app.post("/api/conversations/{conversation_id}/title")
async def generate_title(conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> dict:
    history = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if history is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not history:
        raise HTTPException(status_code=409, detail="Conversation has no messages yet")
    title = await assistant.generate_title(history[: assistant.HISTORY_LIMIT])
    conversation = await conversation_repository.update_title(session, conversation_id, user_id, title)
    return serialize_conversation(conversation)


@app.post("/api/conversations/{conversation_id}/voice")
async def start_voice(conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> dict[str, str]:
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
async def update_memory(payload: MemoryUpdate, user_id: CurrentUser, session: DatabaseSession) -> dict[str, str]:
    profile = await profile_repository.update_memory(session, user_id, payload.long_term_memory)
    if profile is None:
        raise HTTPException(status_code=404, detail="User profile not found")
    return {"long_term_memory": profile.long_term_memory}
