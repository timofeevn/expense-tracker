"""Регистрация, вход, обновление токена и смена пароля."""

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ConflictError, UnauthorizedError, ValidationFailed
from app.core.security import (
    ACCESS,
    REFRESH,
    create_token,
    decode_token,
    hash_password,
    jti_hash,
    verify_password,
)
from app.models.user import RefreshToken, User
from app.schemas.auth import PasswordChange, TokenPair, UserCreate


async def register(session: AsyncSession, data: UserCreate) -> User:
    """Создаёт пользователя; логин уникален."""
    user = User(
        first_name=data.first_name,
        last_name=data.last_name,
        login=data.login,
        hashed_password=hash_password(data.password),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ConflictError("Пользователь с таким логином уже существует")
    return user


async def issue_tokens(
    session: AsyncSession, user: User, settings: Settings
) -> TokenPair:
    """Выдаёт пару токенов и запоминает refresh в базе."""
    access, _ = create_token(user.id, ACCESS, settings)
    refresh, data = create_token(user.id, REFRESH, settings)
    session.add(
        RefreshToken(
            user_id=user.id, jti_hash=jti_hash(data.jti), expires_at=data.expires_at
        )
    )
    await session.commit()
    return TokenPair(access_token=access, refresh_token=refresh)


async def login(
    session: AsyncSession, login_name: str, password: str, settings: Settings
) -> TokenPair:
    """Проверяет логин и пароль, выдаёт токены."""
    user = await session.scalar(select(User).where(User.login == login_name.lower()))
    if user is None or not verify_password(password, user.hashed_password):
        raise UnauthorizedError("Неверный логин или пароль")
    return await issue_tokens(session, user, settings)


async def refresh(
    session: AsyncSession, refresh_token: str, settings: Settings
) -> TokenPair:
    """Ротация: старый refresh отзывается, выдаётся новая пара."""
    data = decode_token(refresh_token, REFRESH, settings)
    if data is None:
        raise UnauthorizedError("Недействительный refresh-токен")
    stored = await session.scalar(
        select(RefreshToken).where(RefreshToken.jti_hash == jti_hash(data.jti))
    )
    if stored is None:
        raise UnauthorizedError("Refresh-токен отозван")
    if stored.revoked:
        # повторное использование: считаем токен украденным, закрываем сессии
        await revoke_all(session, stored.user_id)
        await session.commit()
        raise UnauthorizedError("Refresh-токен отозван")
    user = await session.get(User, data.user_id)
    if user is None:
        raise UnauthorizedError("Пользователь не найден")
    # Атомарно: токен можно обменять только один раз, даже при гонке запросов
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.id == stored.id, RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    if result.rowcount != 1:
        await session.rollback()
        raise UnauthorizedError("Refresh-токен отозван")
    return await issue_tokens(session, user, settings)


async def revoke_all(session: AsyncSession, user_id: int) -> None:
    """Отзывает все refresh-токены пользователя."""
    await session.execute(
        update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True)
    )


async def logout(session: AsyncSession, refresh_token: str, settings: Settings) -> None:
    """Отзывает один refresh-токен."""
    data = decode_token(refresh_token, REFRESH, settings)
    if data is None:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.jti_hash == jti_hash(data.jti))
        .values(revoked=True)
    )
    await session.commit()


async def change_password(
    session: AsyncSession, user: User, data: PasswordChange, settings: Settings
) -> TokenPair:
    """Смена пароля: проверка старого, отзыв всех refresh, новая пара токенов."""
    if not verify_password(data.old_password, user.hashed_password):
        raise ValidationFailed("Старый пароль указан неверно")
    if data.old_password == data.new_password:
        raise ValidationFailed("Новый пароль должен отличаться от старого")
    user.hashed_password = hash_password(data.new_password)
    await revoke_all(session, user.id)
    await session.commit()
    return await issue_tokens(session, user, settings)
