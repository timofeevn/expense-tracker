"""Схемы категорий, транзакций, регулярных платежей и аналитики."""

import datetime as dt
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from app.models.finance import Period, TxType
from app.schemas.types import Date, Id, Text

T = TypeVar("T")
Money = Decimal


class CategoryCreate(BaseModel):
    name: Text = Field(min_length=1, max_length=60)


class CategoryRead(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


class TransactionCreate(BaseModel):
    title: Text = Field(min_length=1, max_length=150)
    type: TxType
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    date: Date
    category_id: Id
    group_id: Id | None = None


class TransactionUpdate(BaseModel):
    title: Text | None = Field(default=None, min_length=1, max_length=150)
    type: TxType | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    date: Date | None = None
    category_id: Id | None = None
    group_id: Id | None = None


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    type: TxType
    amount: Decimal
    date: dt.date
    category_id: int
    user_id: int
    group_id: int | None


class Page(BaseModel, Generic[T]):
    """Страница результатов с общим количеством."""

    items: list[T]
    total: int
    limit: int
    offset: int


class RecurringCreate(BaseModel):
    title: Text = Field(min_length=1, max_length=150)
    type: TxType = TxType.expense
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    period: Period = Period.monthly
    next_due: Date
    category_id: Id


class RecurringUpdate(BaseModel):
    title: Text | None = Field(default=None, min_length=1, max_length=150)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    period: Period | None = None
    next_due: Date | None = None
    is_active: bool | None = None
    category_id: Id | None = None


class RecurringRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    type: TxType
    amount: Decimal
    period: Period
    next_due: Date
    is_active: bool
    category_id: int


class Reminder(BaseModel):
    payment: RecurringRead
    days_left: int
    overdue: bool


class CategoryTotal(BaseModel):
    category: str
    total: Decimal
    share_percent: float


class PeriodTotal(BaseModel):
    period: str
    income: Decimal
    expense: Decimal


class Summary(BaseModel):
    date_from: dt.date | None
    date_to: dt.date | None
    income: Decimal
    expense: Decimal
    balance: Decimal
    expenses_by_category: list[CategoryTotal]
    incomes_by_category: list[CategoryTotal]


class GroupMemberTotal(BaseModel):
    user_id: int
    login: str
    income: Decimal
    expense: Decimal


class GroupAnalytics(BaseModel):
    group_id: int
    summary: Summary
    by_member: list[GroupMemberTotal]


class Recommendation(BaseModel):
    code: str
    severity: str
    message: str


class GroupCreate(BaseModel):
    name: Text = Field(min_length=1, max_length=100)


class MemberAdd(BaseModel):
    login: Text = Field(min_length=1, max_length=50)


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    role: str


class GroupRead(BaseModel):
    id: int
    name: str
    owner_id: int
    members: list[MemberRead]
