"""Группы, участники и аналитика по группе."""

from datetime import date

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.types import MAX_ID, Id  # noqa: F401
from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.finance import (
    GroupAnalytics,
    GroupCreate,
    GroupRead,
    MemberAdd,
)
from app.services import analytics
from app.services import groups as service

router = APIRouter(prefix="/groups", tags=["groups"])


@router.post("", response_model=GroupRead, status_code=status.HTTP_201_CREATED)
async def create(
    data: GroupCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.create_group(session, user, data.name)


@router.get("", response_model=list[GroupRead])
async def list_all(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.list_groups(session, user)


@router.get("/{group_id}", response_model=GroupRead)
async def read(
    group_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.get_group(session, group_id, user)


@router.put("/{group_id}", response_model=GroupRead)
async def rename(
    group_id: Id,
    data: GroupCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.rename_group(session, group_id, user, data.name)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(
    group_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await service.delete_group(session, group_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{group_id}/members", response_model=GroupRead)
async def add_member(
    group_id: Id,
    data: MemberAdd,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.add_member(session, group_id, user, data.login)


@router.delete("/{group_id}/members/{member_id}", response_model=GroupRead)
async def remove_member(
    group_id: Id,
    member_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.remove_member(session, group_id, user, member_id)


@router.get("/{group_id}/analytics", response_model=GroupAnalytics)
async def group_analytics(
    group_id: Id,
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await analytics.group_analytics(session, user, group_id, date_from, date_to)
