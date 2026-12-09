from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy.data.models import Event, GoogleConnection


class GoogleConnectionRepository:
    async def get(self, session: AsyncSession, user_id: UUID) -> GoogleConnection | None:
        return await session.get(GoogleConnection, user_id)

    async def save(self, session: AsyncSession, user_id: UUID, refresh_token: str) -> None:
        await session.merge(GoogleConnection(user_id=user_id, refresh_token=refresh_token))
        await session.commit()

    async def delete(self, session: AsyncSession, user_id: UUID) -> GoogleConnection | None:
        """Removes the connection and forgets which Google events Sarjy's events are copied to."""
        connection = await session.get(GoogleConnection, user_id)
        if connection is not None:
            await session.delete(connection)
        await session.execute(
            update(Event)
            .where(Event.user_id == user_id)
            .values(google_event_id=None, updated_at=Event.updated_at)
        )
        await session.commit()
        return connection
