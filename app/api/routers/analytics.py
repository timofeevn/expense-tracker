"""Личная аналитика, диаграмма, рекомендации."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.finance import PeriodTotal, Recommendation, Summary
from app.services import analytics, charts, recommendations

router = APIRouter(tags=["analytics"])


@router.get("/analytics/summary", response_model=Summary)
async def summary(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Итоги и разбивка по категориям за период."""
    return await analytics.summary(session, user, date_from=date_from, date_to=date_to)


@router.get("/analytics/by-period", response_model=list[PeriodTotal])
async def by_period(
    group_by: Literal["day", "week", "month", "year"] = "month",
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await analytics.by_period(
        session, user, group_by=group_by, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/expenses-pie.svg")
async def expenses_pie(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Круговая диаграмма расходов по категориям (SVG)."""
    data = await analytics.summary(session, user, date_from=date_from, date_to=date_to)
    svg = charts.pie_svg(data.expenses_by_category)
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/recommendations", response_model=list[Recommendation])
async def get_recommendations(
    months: int = Query(3, ge=1, le=24),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Персональные советы по доходам и расходам за последние месяцы."""
    return await recommendations.build(session, user, months)
