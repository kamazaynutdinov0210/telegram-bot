from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Data-access layer for User records."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: UUID) -> User | None:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.db.execute(select(User).where(User.telegram_id == telegram_id))
        return result.scalar_one_or_none()

    async def upsert_from_telegram(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> User:
        user = await self.get_by_telegram_id(telegram_id)
        if user is None:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )
            self.db.add(user)
        else:
            user.username = username
            user.first_name = first_name
            user.last_name = last_name
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_timezone(self, user: User, tz_name: str) -> User:
        user.timezone = tz_name
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_ui_preferences(self, user: User, preferences: dict) -> User:
        user.ui_preferences = preferences
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_language(self, user: User, language: str) -> User:
        user.language = language
        await self.db.commit()
        await self.db.refresh(user)
        return user
