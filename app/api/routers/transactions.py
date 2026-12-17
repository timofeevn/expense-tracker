"""Транзакции: CRUD, пагинация, фильтры, сортировка."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.types import MAX_ID, Id  # noqa: F401
from app.api.deps import get_current_user, get_session
from app.models.finance import TxType
from app.models.user import User
from app.schemas.finance import (
    Page,
    TransactionCreate,
    TransactionRead,
    TransactionUpdate,
)
from app.services import finance as service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
async def create(
    data: TransactionCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.create_transaction(session, user, data)


@router.get("", response_model=Page[TransactionRead])
async def list_all(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_ID),
    category_id: Id | None = None,
    type: TxType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: Id | None = None,
    sort_by: Literal["date", "category", "amount"] = "date",
    order: Literal["asc", "desc"] = "desc",
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    items, total = await service.list_transactions(
        session,
        user,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        order=order,
        category_id=category_id,
        tx_type=type,
        date_from=date_from,
        date_to=date_to,
        group_id=group_id,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{tx_id}", response_model=TransactionRead)
async def read(
    tx_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.get_transaction(session, user, tx_id)


@router.patch("/{tx_id}", response_model=TransactionRead)
async def update(
    tx_id: Id,
    data: TransactionUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.update_transaction(session, user, tx_id, data)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(
    tx_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await service.delete_transaction(session, user, tx_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
