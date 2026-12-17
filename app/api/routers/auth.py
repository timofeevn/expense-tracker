"""Регистрация, вход, обновление токена, смена пароля."""

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, get_settings_dep
from app.core.config import Settings
from app.models.user import User
from app.schemas.auth import (
    PasswordChange,
    RefreshRequest,
    TokenPair,
    UserCreate,
    UserRead,
)
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: AsyncSession = Depends(get_session)):
    return await service.register(session, data)


@router.post("/login", response_model=TokenPair)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings_dep),
):
    """Вход по логину (поле username) и паролю."""
    return await service.login(session, form.username, form.password, settings)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    data: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings_dep),
):
    return await service.refresh(session, data.refresh_token, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings_dep),
):
    await service.logout(session, data.refresh_token, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/change-password", response_model=TokenPair)
async def change_password(
    data: PasswordChange,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings_dep),
):
    """Меняет пароль, отзывает старые refresh-токены, возвращает новую пару."""
    return await service.change_password(session, user, data, settings)


@router.get("/me", response_model=UserRead)
async def me(user: User = Depends(get_current_user)):
    return user
