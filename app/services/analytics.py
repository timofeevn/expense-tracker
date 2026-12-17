"""Аналитика: итоги, разбивка по категориям, по периодам, по группам."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Category, Transaction, TxType
from app.models.user import User
from app.schemas.finance import (
    CategoryTotal,
    GroupAnalytics,
    GroupMemberTotal,
    PeriodTotal,
    Summary,
)
from app.services.finance import transactions_query
from app.services.groups import get_group

ZERO = Decimal("0.00")


def _share(value: Decimal, total: Decimal) -> float:
    """Доля в процентах, округление до 0,1."""
    return round(float(value / total * 100), 1) if total else 0.0


def _by_category(rows: list[tuple[str, Decimal]]) -> list[CategoryTotal]:
    total = sum((v for _, v in rows), ZERO)
    items = [
        CategoryTotal(category=name, total=value, share_percent=_share(value, total))
        for name, value in rows
    ]
    return sorted(items, key=lambda i: i.total, reverse=True)


async def summary(
    session: AsyncSession,
    user: User,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: int | None = None,
) -> Summary:
    """Доходы, расходы, баланс и разбивка по категориям."""
    conditions = await transactions_query(
        session, user, date_from=date_from, date_to=date_to, group_id=group_id
    )
    if group_id is None:
        # личная аналитика: только собственные операции пользователя
        conditions = await transactions_query(
            session, user, date_from=date_from, date_to=date_to
        )
        conditions[0] = Transaction.user_id == user.id
    rows = await session.execute(
        select(Category.name, Transaction.type, func.sum(Transaction.amount))
        .join(Category, Category.id == Transaction.category_id)
        .where(*conditions)
        .group_by(Category.name, Transaction.type)
    )
    expenses: dict[str, Decimal] = defaultdict(Decimal)
    incomes: dict[str, Decimal] = defaultdict(Decimal)
    for name, tx_type, total in rows:
        (expenses if tx_type == TxType.expense else incomes)[name] += Decimal(total)
    income = sum(incomes.values(), ZERO)
    expense = sum(expenses.values(), ZERO)
    return Summary(
        date_from=date_from,
        date_to=date_to,
        income=income,
        expense=expense,
        balance=income - expense,
        expenses_by_category=_by_category(list(expenses.items())),
        incomes_by_category=_by_category(list(incomes.items())),
    )


def bucket(day: date, group_by: str) -> str:
    """Ключ периода для даты: день, неделя (понедельник), месяц или год."""
    if group_by == "day":
        return day.isoformat()
    if group_by == "week":
        return (day - timedelta(days=day.weekday())).isoformat()
    if group_by == "month":
        return f"{day.year:04d}-{day.month:02d}"
    return f"{day.year:04d}"


async def by_period(
    session: AsyncSession,
    user: User,
    *,
    group_by: str = "month",
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: int | None = None,
) -> list[PeriodTotal]:
    """Доходы и расходы по периодам. Суммирование по дням в SQL, остальное в Python."""
    conditions = await transactions_query(
        session, user, date_from=date_from, date_to=date_to, group_id=group_id
    )
    if group_id is None:
        conditions[0] = Transaction.user_id == user.id
    rows = await session.execute(
        select(Transaction.date, Transaction.type, func.sum(Transaction.amount))
        .where(*conditions)
        .group_by(Transaction.date, Transaction.type)
    )
    result: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"income": ZERO, "expense": ZERO}
    )
    for day, tx_type, total in rows:
        result[bucket(day, group_by)][tx_type.value] += Decimal(total)
    return [
        PeriodTotal(period=key, income=v["income"], expense=v["expense"])
        for key, v in sorted(result.items())
    ]


async def group_analytics(
    session: AsyncSession,
    user: User,
    group_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
) -> GroupAnalytics:
    """Итоги по группе и вклад каждого участника."""
    group = await get_group(session, group_id, user)
    total = await summary(
        session, user, date_from=date_from, date_to=date_to, group_id=group_id
    )
    conditions = await transactions_query(
        session, user, date_from=date_from, date_to=date_to, group_id=group_id
    )
    rows = await session.execute(
        select(Transaction.user_id, Transaction.type, func.sum(Transaction.amount))
        .where(*conditions)
        .group_by(Transaction.user_id, Transaction.type)
    )
    totals: dict[int, dict[str, Decimal]] = {
        m.user_id: {"income": ZERO, "expense": ZERO} for m in group.members
    }
    for uid, tx_type, value in rows:
        totals.setdefault(uid, {"income": ZERO, "expense": ZERO})
        totals[uid][tx_type.value] += Decimal(value)
    logins = {u.id: u.login for u in await _users(session, list(totals))}
    by_member = [
        GroupMemberTotal(
            user_id=uid,
            login=logins.get(uid, "?"),
            income=v["income"],
            expense=v["expense"],
        )
        for uid, v in sorted(totals.items())
    ]
    return GroupAnalytics(group_id=group.id, summary=total, by_member=by_member)


async def _users(session: AsyncSession, ids: list[int]) -> list[User]:
    rows = await session.scalars(select(User).where(User.id.in_(ids)))
    return list(rows)
