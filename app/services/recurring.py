"""Регулярные платежи и напоминания."""

import calendar
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.models.finance import Period, RecurringPayment, Transaction
from app.models.user import User
from app.schemas.finance import RecurringCreate, RecurringUpdate, Reminder
from app.services.finance import get_category


def next_date(current: date, period: Period) -> date:
    """Следующая дата платежа; для месяца и года день сохраняется по возможности."""
    if period == Period.weekly:
        return current + timedelta(days=7)
    months = 1 if period == Period.monthly else 12
    month_index = current.month - 1 + months
    year = current.year + month_index // 12
    month = month_index % 12 + 1
    day = min(current.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


async def create(
    session: AsyncSession, user: User, data: RecurringCreate
) -> RecurringPayment:
    await get_category(session, user, data.category_id)
    payment = RecurringPayment(user_id=user.id, **data.model_dump())
    session.add(payment)
    await session.commit()
    return payment


async def get(session: AsyncSession, user: User, payment_id: int) -> RecurringPayment:
    payment = await session.get(RecurringPayment, payment_id)
    if payment is None or payment.user_id != user.id:
        raise NotFoundError("Регулярный платёж не найден")
    return payment


async def list_all(session: AsyncSession, user: User) -> list[RecurringPayment]:
    rows = await session.scalars(
        select(RecurringPayment)
        .where(RecurringPayment.user_id == user.id)
        .order_by(RecurringPayment.next_due, RecurringPayment.id)
    )
    return list(rows)


async def update(
    session: AsyncSession, user: User, payment_id: int, data: RecurringUpdate
) -> RecurringPayment:
    payment = await get(session, user, payment_id)
    values = {
        k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None
    }
    if "category_id" in values:
        await get_category(session, user, values["category_id"])
    for key, value in values.items():
        setattr(payment, key, value)
    await session.commit()
    return payment


async def delete(session: AsyncSession, user: User, payment_id: int) -> None:
    payment = await get(session, user, payment_id)
    await session.delete(payment)
    await session.commit()


async def reminders(
    session: AsyncSession, user: User, days: int, today: date | None = None
) -> list[Reminder]:
    """Просроченные платежи и те, что наступят в ближайшие days дней."""
    today = today or date.today()
    limit = today + timedelta(days=days)
    rows = await session.scalars(
        select(RecurringPayment)
        .where(
            RecurringPayment.user_id == user.id,
            RecurringPayment.is_active.is_(True),
            RecurringPayment.next_due <= limit,
        )
        .order_by(RecurringPayment.next_due)
    )
    return [
        Reminder(
            payment=p,
            days_left=(p.next_due - today).days,
            overdue=p.next_due < today,
        )
        for p in rows
    ]


async def pay(session: AsyncSession, user: User, payment_id: int) -> Transaction:
    """Проводит платёж: создаёт транзакцию на дату платежа и сдвигает срок."""
    payment = await get(session, user, payment_id)
    if not payment.is_active:
        raise ConflictError("Платёж отключён")
    tx = Transaction(
        title=payment.title,
        type=payment.type,
        amount=payment.amount,
        date=payment.next_due,
        category_id=payment.category_id,
        user_id=user.id,
    )
    try:
        following = next_date(payment.next_due, payment.period)
    except (ValueError, OverflowError):
        raise ConflictError("Невозможно вычислить следующую дату платежа")
    # Атомарно сдвигаем срок: параллельная вторая оплата не пройдёт
    moved = await session.execute(
        sql_update(RecurringPayment)
        .where(
            RecurringPayment.id == payment.id,
            RecurringPayment.next_due == payment.next_due,
        )
        .values(next_due=following)
    )
    if moved.rowcount != 1:
        await session.rollback()
        raise ConflictError("Платёж уже проведён")
    session.add(tx)
    await session.commit()
    return tx
