"""Регулярные платежи и напоминания."""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.types import MAX_ID, Id  # noqa: F401
from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.finance import (
    RecurringCreate,
    RecurringRead,
    RecurringUpdate,
    Reminder,
    TransactionRead,
)
from app.services import recurring as service

router = APIRouter(prefix="/recurring-payments", tags=["recurring"])


@router.post("", response_model=RecurringRead, status_code=status.HTTP_201_CREATED)
async def create(
    data: RecurringCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.create(session, user, data)


@router.get("", response_model=list[RecurringRead])
async def list_all(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.list_all(session, user)


@router.get("/reminders", response_model=list[Reminder])
async def reminders(
    days: int = Query(7, ge=0, le=365),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Просроченные и ближайшие платежи."""
    return await service.reminders(session, user, days)


@router.get("/{payment_id}", response_model=RecurringRead)
async def read(
    payment_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.get(session, user, payment_id)


@router.patch("/{payment_id}", response_model=RecurringRead)
async def update(
    payment_id: Id,
    data: RecurringUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await service.update(session, user, payment_id, data)


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(
    payment_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await service.delete(session, user, payment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{payment_id}/pay", response_model=TransactionRead)
async def pay(
    payment_id: Id,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Провести платёж: создаёт транзакцию и переносит срок на следующий период."""
    return await service.pay(session, user, payment_id)
