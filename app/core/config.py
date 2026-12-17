"""Настройки приложения из переменных окружения и файла .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Все параметры сервиса в одном месте."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # По умолчанию локальная SQLite, файл создаётся автоматически.
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    secret_key: str = "change-me-to-a-long-random-string-32b"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    # Накатывать ли миграции Alembic при старте сервиса.
    run_migrations: bool = True


@lru_cache
def get_settings() -> Settings:
    """Единый экземпляр настроек."""
    return Settings()
