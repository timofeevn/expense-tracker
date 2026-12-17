"""Категории пользователя."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.types import MAX_ID, Id  # noqa: F401
from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.finance import CategoryCreate, CategoryRead
from app.services import finance as service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.post("", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
async def create(
    data: CategoryCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.create_category(session, user, data)


@router.get("", response_model=list[CategoryRead])
async def list_all(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.list_categories(session, user)


@router.get("/{category_id}", response_model=CategoryRead)
async def read(
    category_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.get_category(session, user, category_id)


@router.put("/{category_id}", response_model=CategoryRead)
async def rename(
    category_id: Id,
    data: CategoryCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.rename_category(session, user, category_id, data)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(
    category_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await service.delete_category(session, user, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
