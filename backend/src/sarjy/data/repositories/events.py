from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update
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

    async def get_owned(
        self, session: AsyncSession, event_ids: list[UUID], user_id: UUID
    ) -> dict[UUID, Event]:
        result = await session.scalars(
            select(Event).where(Event.id.in_(event_ids), Event.user_id == user_id)
        )
        return {event.id: event for event in result}

    async def create(self, session: AsyncSession, user_id: UUID, items: list[dict]) -> list[Event]:
        events = [Event(id=uuid4(), user_id=user_id, **item) for item in items]
        session.add_all(events)
        await session.commit()
        return events

    async def update(self, session: AsyncSession, changes: list[tuple[Event, dict]]) -> None:
        for event, fields in changes:
            for name, value in fields.items():
                setattr(event, name, value)
        await session.commit()

    async def set_google_ids(self, session: AsyncSession, ids: dict[UUID, str]) -> None:
        # Keeps updated_at: a copy to Google is not a change the calendar should show.
        for event_id, google_id in ids.items():
            await session.execute(
                update(Event)
                .where(Event.id == event_id)
                .values(google_event_id=google_id, updated_at=Event.updated_at)
            )
        await session.commit()

    async def delete(self, session: AsyncSession, events: list[Event]) -> None:
        for event in events:
            await session.delete(event)
        await session.commit()
