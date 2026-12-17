"""Общие ограниченные типы для схем и параметров запросов."""

import datetime as dt
from typing import Annotated

from pydantic import Field, StringConstraints

MAX_ID = 2_147_483_647  # предел 32-битного целого в PostgreSQL

Id = Annotated[int, Field(ge=1, le=MAX_ID)]
# Текст без пробелов по краям и без управляющих символов
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[^\x00-\x1f\x7f]+$")
]
# Разумные границы дат: защита от переполнения при расчётах
Date = Annotated[dt.date, Field(ge=dt.date(1900, 1, 1), le=dt.date(2100, 12, 31))]
