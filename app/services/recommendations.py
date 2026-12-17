"""Персональные рекомендации: экспертная система на правилах."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Period, RecurringPayment, Transaction, TxType
from app.models.user import User
from app.schemas.finance import Recommendation
from app.services import analytics

# Пороги правил
LOW_SAVINGS = Decimal("0.10")
GOOD_SAVINGS = Decimal("0.20")
DOMINANT_SHARE = 40.0
GROWTH_LIMIT = Decimal("0.20")
RECURRING_LIMIT = Decimal("0.50")


async def _expense_between(
    session: AsyncSession, user: User, start: date, end: date
) -> Decimal:
    value = await session.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user.id,
            Transaction.type == TxType.expense,
            Transaction.date >= start,
            Transaction.date <= end,
        )
    )
    return Decimal(value)


async def _monthly_recurring(session: AsyncSession, user: User) -> Decimal:
    """Сумма активных регулярных расходов в пересчёте на месяц."""
    rows = await session.scalars(
        select(RecurringPayment).where(
            RecurringPayment.user_id == user.id,
            RecurringPayment.is_active.is_(True),
            RecurringPayment.type == TxType.expense,
        )
    )
    factor = {
        Period.weekly: Decimal("4.33"),
        Period.monthly: 1,
        Period.yearly: Decimal(1) / 12,
    }
    return sum((p.amount * factor[p.period] for p in rows), Decimal(0))


async def build(
    session: AsyncSession, user: User, months: int = 3, today: date | None = None
) -> list[Recommendation]:
    """Анализирует последние months месяцев и возвращает советы."""
    today = today or date.today()
    start = today - timedelta(days=30 * months)
    data = await analytics.summary(session, user, date_from=start, date_to=today)
    advice: list[Recommendation] = []

    if data.income == 0 and data.expense == 0:
        return [
            Recommendation(
                code="no_data",
                severity="info",
                message="Пока нет операций за выбранный период. Добавьте доходы и "
                "расходы, и мы подскажем, как оптимизировать бюджет.",
            )
        ]
    if data.income == 0:
        advice.append(
            Recommendation(
                code="no_income",
                severity="warning",
                message="Не учтены доходы. Добавьте их, чтобы рассчитать норму "
                "сбережений и баланс.",
            )
        )
    else:
        saving_rate = data.balance / data.income
        if data.expense > data.income:
            advice.append(
                Recommendation(
                    code="overspending",
                    severity="critical",
                    message=f"Расходы ({data.expense}) превышают доходы "
                    f"({data.income}). "
                    "Сократите необязательные траты или найдите дополнительный доход.",
                )
            )
        elif saving_rate < LOW_SAVINGS:
            advice.append(
                Recommendation(
                    code="low_savings",
                    severity="warning",
                    message=f"Вы откладываете {round(saving_rate * 100, 1)}% дохода. "
                    "Ориентир: не менее 10-20%.",
                )
            )
        elif saving_rate >= GOOD_SAVINGS:
            advice.append(
                Recommendation(
                    code="good_savings",
                    severity="positive",
                    message="Отличная норма сбережений: "
                    f"{round(saving_rate * 100, 1)}%. "
                    "Подумайте о резервном фонде на 3-6 месяцев расходов.",
                )
            )

    top = data.expenses_by_category[0] if data.expenses_by_category else None
    if (
        top
        and top.share_percent >= DOMINANT_SHARE
        and len(data.expenses_by_category) > 1
    ):
        advice.append(
            Recommendation(
                code="dominant_category",
                severity="warning",
                message=f"Категория «{top.category}» занимает "
                f"{top.share_percent}% расходов. "
                "Проверьте, можно ли сократить эти траты.",
            )
        )

    recent = await _expense_between(session, user, today - timedelta(days=29), today)
    before = await _expense_between(
        session, user, today - timedelta(days=59), today - timedelta(days=30)
    )
    if before > 0 and (recent - before) / before > GROWTH_LIMIT:
        advice.append(
            Recommendation(
                code="expense_growth",
                severity="warning",
                message="Расходы за последние 30 дней выросли более чем на 20% "
                "по сравнению с предыдущими 30 днями.",
            )
        )

    recurring = await _monthly_recurring(session, user)
    monthly_income = data.income / months if months else Decimal(0)
    if monthly_income > 0 and recurring / monthly_income > RECURRING_LIMIT:
        advice.append(
            Recommendation(
                code="recurring_burden",
                severity="warning",
                message="Регулярные платежи занимают больше половины месячного дохода. "
                "Пересмотрите подписки и обязательства.",
            )
        )

    if not advice:
        advice.append(
            Recommendation(
                code="all_good",
                severity="positive",
                message="Бюджет выглядит сбалансированным. Продолжайте вести учёт.",
            )
        )
    return advice
