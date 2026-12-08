from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy.data.models import Conversation, Message


class MessageRepository:
    async def list_for_conversation(self, session: AsyncSession, conversation_id: UUID, user_id: UUID) -> list[Message] | None:
        owner = await session.scalar(
            select(Conversation.id).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        if owner is None:
            return None
        result = await session.scalars(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.asc())
        )
        return list(result)

    async def create(self, session: AsyncSession, conversation_id: UUID, user_id: UUID, role: str, content: str) -> Message | None:
        conversation = await session.scalar(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        if conversation is None:
            return None
        message = Message(conversation_id=conversation_id, role=role, content=content)
        session.add(message)
        await session.commit()
        await session.refresh(message)
        return message
