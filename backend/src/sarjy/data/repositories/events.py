from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy.data.models import Event


class EventRepository:
    async def list_between(
        self, session: AsyncSession, user_id: UUID, start: datetime, end: datetime
    ) -> list[Event]:
        """The events that overlap the range from `start` to `end`."""
        result = await session.scalars(
            select(Event)
            .where(Event.user_id == user_id, Event.starts_at < end, Event.ends_at > start)
            .order_by(Event.starts_at.asc())
        )
        return list(result)

    async def get_owned(self, session: AsyncSession, event_id: UUID, user_id: UUID) -> Event | None:
        return await session.scalar(
            select(Event).where(Event.id == event_id, Event.user_id == user_id)
        )

    async def create(self, session: AsyncSession, user_id: UUID, **fields) -> Event:
        event = Event(user_id=user_id, **fields)
        session.add(event)
        await session.commit()
        await session.refresh(event)
        return event

    async def update(
        self, session: AsyncSession, event_id: UUID, user_id: UUID, **fields
    ) -> Event | None:
        event = await self.get_owned(session, event_id, user_id)
        if event is None:
            return None
        for name, value in fields.items():
            setattr(event, name, value)
        await session.commit()
        await session.refresh(event)
        return event

    async def delete(self, session: AsyncSession, event_id: UUID, user_id: UUID) -> Event | None:
        """Deletes the event and returns it, so a synced copy can be removed too."""
        event = await self.get_owned(session, event_id, user_id)
        if event is None:
            return None
        await session.delete(event)
        await session.commit()
        return event
