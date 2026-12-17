"""Экспорт транзакций в CSV и XLSX."""

from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.types import MAX_ID, Id  # noqa: F401
from app.api.deps import get_current_user, get_session
from app.models.finance import TxType
from app.models.user import User
from app.services import export as service

router = APIRouter(prefix="/export", tags=["export"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/transactions.csv")
async def csv_export(
    category_id: Id | None = None,
    type: TxType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: Id | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    content = await service.export_csv(
        session,
        user,
        category_id=category_id,
        tx_type=type,
        date_from=date_from,
        date_to=date_to,
        group_id=group_id,
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="transactions.csv"'},
    )


@router.get("/transactions.xlsx")
async def xlsx_export(
    category_id: Id | None = None,
    type: TxType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: Id | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    content = await service.export_xlsx(
        session,
        user,
        category_id=category_id,
        tx_type=type,
        date_from=date_from,
        date_to=date_to,
        group_id=group_id,
    )
    return Response(
        content=content,
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="transactions.xlsx"'},
    )
