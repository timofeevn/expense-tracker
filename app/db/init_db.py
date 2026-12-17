"""Автоматическое создание схемы базы при первом запуске сервиса."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def _upgrade_sync(database_url: str) -> None:
    """Применяет все миграции Alembic до head."""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


async def run_migrations(settings: Settings) -> None:
    """Запускает миграции в потоке (у env.py свой event loop)."""
    await asyncio.to_thread(_upgrade_sync, settings.database_url)
