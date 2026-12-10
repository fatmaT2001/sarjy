from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy.data.models import Conversation, Message


class MessageRepository:
    async def list_for_conversation(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> list[Message] | None:
        owner = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if owner is None:
            return None
        result = await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        return list(result)

    async def list_after(
        self, session: AsyncSession, conversation_id: UUID, after: datetime | None
    ) -> list[Message]:
        """The messages newer than `after`, or all of them when it is None."""
        query = select(Message).where(Message.conversation_id == conversation_id)
        if after is not None:
            query = query.where(Message.created_at > after)
        result = await session.scalars(query.order_by(Message.created_at.asc()))
        return list(result)

    async def create(
        self,
        session: AsyncSession,
        conversation_id: UUID,
        user_id: UUID,
        role: str,
        content: str,
        steps: list[dict] | None = None,
    ) -> Message | None:
        conversation = await session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if conversation is None:
            return None
        message = Message(
            conversation_id=conversation_id, role=role, content=content, steps=steps or []
        )
        session.add(message)
        conversation.updated_at = func.now()
        # One commit per message: created_at is the transaction time, so this keeps the order.
        await session.commit()
        await session.refresh(message)
        return message
