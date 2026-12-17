"""Зависимости FastAPI: сессия, настройки, текущий пользователь."""

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.core.security import ACCESS, decode_token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Сессия БД на время запроса."""
    async with request.app.state.session_factory() as session:
        yield session


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings_dep),
) -> User:
    """Пользователь по access-токену, иначе 401."""
    data = decode_token(token, ACCESS, settings)
    user = await session.get(User, data.user_id) if data else None
    if user is None:
        raise UnauthorizedError("Недействительный токен")
    return user
