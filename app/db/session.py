"""Создание асинхронного движка и фабрики сессий."""

import os

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def enable_sqlite_foreign_keys(engine: AsyncEngine) -> None:
    """Включает внешние ключи в SQLite (по умолчанию они выключены).

    Без этого каскадное удаление и SET NULL работают только в PostgreSQL.
    """
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def make_engine(database_url: str) -> AsyncEngine:
    """Создаёт движок. Для файловой SQLite заранее создаёт каталог."""
    url = make_url(database_url)
    if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
        os.makedirs(os.path.dirname(os.path.abspath(url.database)), exist_ok=True)
    engine = create_async_engine(database_url)
    enable_sqlite_foreign_keys(engine)
    return engine


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий, объекты не истекают после commit."""
    return async_sessionmaker(engine, expire_on_commit=False)
