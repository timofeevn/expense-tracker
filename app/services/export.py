"""Экспорт транзакций в CSV и XLSX."""

import asyncio
import csv
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Category, Transaction
from app.models.user import User
from app.services.finance import transactions_query

HEADERS = ["id", "date", "type", "category", "title", "amount", "group_id"]


async def _rows(session: AsyncSession, user: User, **filters) -> list[list]:
    conditions = await transactions_query(session, user, **filters)
    result = await session.execute(
        select(Transaction, Category.name)
        .join(Category, Category.id == Transaction.category_id)
        .where(*conditions)
        .order_by(Transaction.date, Transaction.id)
    )
    return [
        [
            t.id,
            t.date.isoformat(),
            t.type.value,
            name,
            t.title,
            str(t.amount),
            t.group_id,
        ]
        for t, name in result
    ]


def _csv_cell(value):
    """Защита от формул CSV-инъекций: опасные значения получают префикс."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


async def export_csv(session: AsyncSession, user: User, **filters) -> str:
    rows = await _rows(session, user, **filters)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    for row in rows:
        writer.writerow([_csv_cell(v) for v in row])
    return buffer.getvalue()


def _build_xlsx(rows: list[list]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Transactions"
    sheet.append(HEADERS)
    for row in rows:
        row = list(row)
        row[5] = float(row[5])
        # openpyxl не принимает управляющие символы: вырезаем их
        row = [
            ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in row
        ]
        sheet.append([_csv_cell(v) for v in row])
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


async def export_xlsx(session: AsyncSession, user: User, **filters) -> bytes:
    rows = await _rows(session, user, **filters)
    return await asyncio.to_thread(_build_xlsx, rows)
