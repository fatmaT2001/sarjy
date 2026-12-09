from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sarjy.data.models import User


class ProfileRepository:
    async def get_by_id(self, session: AsyncSession, user_id: UUID) -> User | None:
        return await session.get(User, user_id)

    async def update_memory(self, session: AsyncSession, user_id: UUID, memory: str) -> User | None:
        user = await session.scalar(select(User).where(User.id == user_id))
        if user is None:
            return None
        user.long_term_memory = memory
        await session.commit()
        await session.refresh(user)
        return user

    async def update_timezone(self, session: AsyncSession, user_id: UUID, timezone: str) -> None:
        user = await session.get(User, user_id)
        if user is not None and user.timezone != timezone:
            user.timezone = timezone
            await session.commit()
