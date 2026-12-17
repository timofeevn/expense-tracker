"""Точка входа: фабрика приложения и жизненный цикл (миграции)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncEngine

from app import models  # noqa: F401  (регистрация таблиц)
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.base import Base
from app.db.init_db import run_migrations
from app.db.session import make_engine, make_session_factory

logger = logging.getLogger("expense")
DEFAULT_SECRET = "change-me-to-a-long-random-string-32b"


def create_app(
    settings: Settings | None = None, *, engine: AsyncEngine | None = None
) -> FastAPI:
    """Создаёт приложение. engine можно подменить (в тестах)."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.secret_key == DEFAULT_SECRET:
            logger.warning(
                "SECRET_KEY по умолчанию: задайте свой в переменных окружения"
            )
        db_engine = engine or make_engine(settings.database_url)
        app.state.settings = settings
        app.state.session_factory = make_session_factory(db_engine)
        # База разворачивается сама: миграции Alembic (в тестах create_all).
        if settings.run_migrations:
            await run_migrations(settings)
        else:
            async with db_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        try:
            yield
        finally:
            if engine is None:
                await db_engine.dispose()

    app = FastAPI(title="Expense Tracker API", version="1.0.0", lifespan=lifespan)
    app.include_router(api_router)

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        """Единый формат ошибок бизнес-логики."""
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/health", tags=["service"])
    async def health() -> dict:
        """Проверка живости для Docker."""
        return {"status": "ok"}

    return app


app = create_app()
