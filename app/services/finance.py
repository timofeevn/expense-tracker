"""Категории и транзакции: CRUD, фильтры, пагинация, сортировка."""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.models.finance import Category, RecurringPayment, Transaction, TxType
from app.models.user import User
from app.schemas.finance import (
    CategoryCreate,
    TransactionCreate,
    TransactionUpdate,
)
from app.services.groups import user_group_ids


# ---- категории ----
async def create_category(
    session: AsyncSession, user: User, data: CategoryCreate
) -> Category:
    category = Category(name=data.name.strip(), user_id=user.id)
    session.add(category)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ConflictError("Такая категория уже есть")
    return category


async def list_categories(session: AsyncSession, user: User) -> list[Category]:
    rows = await session.scalars(
        select(Category).where(Category.user_id == user.id).order_by(Category.name)
    )
    return list(rows)


async def get_category(session: AsyncSession, user: User, category_id: int) -> Category:
    category = await session.get(Category, category_id)
    if category is None or category.user_id != user.id:
        raise NotFoundError("Категория не найдена")
    return category


async def rename_category(
    session: AsyncSession, user: User, category_id: int, data: CategoryCreate
) -> Category:
    category = await get_category(session, user, category_id)
    category.name = data.name.strip()
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ConflictError("Такая категория уже есть")
    return category


async def delete_category(session: AsyncSession, user: User, category_id: int) -> None:
    """Категорию с транзакциями удалить нельзя."""
    category = await get_category(session, user, category_id)
    used = await session.scalar(
        select(Transaction.id).where(Transaction.category_id == category_id).limit(1)
    )
    recurring = await session.scalar(
        select(RecurringPayment.id)
        .where(RecurringPayment.category_id == category_id)
        .limit(1)
    )
    if used or recurring:
        raise ConflictError("Категория используется в транзакциях или платежах")
    await session.delete(category)
    await session.commit()


# ---- транзакции ----
async def _check_group(session: AsyncSession, user: User, group_id: int | None) -> None:
    """Прикреплять транзакцию можно только к своей группе."""
    if group_id is not None and group_id not in await user_group_ids(session, user.id):
        raise ForbiddenError("Вы не участник этой группы")


async def create_transaction(
    session: AsyncSession, user: User, data: TransactionCreate
) -> Transaction:
    await get_category(session, user, data.category_id)
    await _check_group(session, user, data.group_id)
    tx = Transaction(user_id=user.id, **data.model_dump())
    session.add(tx)
    await session.commit()
    return tx


async def get_transaction(
    session: AsyncSession, user: User, tx_id: int, own_only: bool = False
) -> Transaction:
    """Чтение: своё или групповое. Изменение (own_only): только своё."""
    tx = await session.get(Transaction, tx_id)
    if tx is None:
        raise NotFoundError("Транзакция не найдена")
    if tx.user_id == user.id:
        return tx
    if own_only or tx.group_id not in await user_group_ids(session, user.id):
        raise NotFoundError("Транзакция не найдена")
    return tx


async def update_transaction(
    session: AsyncSession, user: User, tx_id: int, data: TransactionUpdate
) -> Transaction:
    tx = await get_transaction(session, user, tx_id, own_only=True)
    values = data.model_dump(exclude_unset=True)
    for required in ("title", "type", "amount", "date", "category_id"):
        if required in values and values[required] is None:
            values.pop(required)
    if "category_id" in values:
        await get_category(session, user, values["category_id"])
    if "group_id" in values:
        await _check_group(session, user, values["group_id"])
    for key, value in values.items():
        setattr(tx, key, value)
    await session.commit()
    return tx


async def delete_transaction(session: AsyncSession, user: User, tx_id: int) -> None:
    tx = await get_transaction(session, user, tx_id, own_only=True)
    await session.delete(tx)
    await session.commit()


SORT_FIELDS = {
    "date": Transaction.date,
    "amount": Transaction.amount,
    "category": Category.name,
}


async def transactions_query(
    session: AsyncSession,
    user: User,
    *,
    category_id: int | None = None,
    tx_type: TxType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: int | None = None,
):
    """Условия отбора: свои транзакции и транзакции своих групп."""
    if group_id is not None:
        await _check_group(session, user, group_id)
        scope = Transaction.group_id == group_id
    else:
        ids = await user_group_ids(session, user.id)
        scope = or_(Transaction.user_id == user.id, Transaction.group_id.in_(ids))
    conditions = [scope]
    if category_id is not None:
        conditions.append(Transaction.category_id == category_id)
    if tx_type is not None:
        conditions.append(Transaction.type == tx_type)
    if date_from is not None:
        conditions.append(Transaction.date >= date_from)
    if date_to is not None:
        conditions.append(Transaction.date <= date_to)
    return conditions


async def list_transactions(
    session: AsyncSession,
    user: User,
    *,
    limit: int,
    offset: int,
    sort_by: str = "date",
    order: str = "desc",
    **filters,
) -> tuple[list[Transaction], int]:
    """Страница транзакций и общее число подходящих."""
    conditions = await transactions_query(session, user, **filters)
    total = await session.scalar(select(func.count(Transaction.id)).where(*conditions))
    column = SORT_FIELDS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    query = (
        select(Transaction)
        .join(Category, Category.id == Transaction.category_id)
        .where(*conditions)
        .order_by(ordering, Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = await session.scalars(query)
    return list(rows.unique()), total or 0
