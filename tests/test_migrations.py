"""Автоматическое создание базы через Alembic при первом запуске."""

import httpx
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.security import create_token, decode_token, ACCESS, REFRESH
from app.main import create_app


def test_token_roundtrip_and_kind_checks():
    s = Settings(secret_key="k" * 40)
    token, data = create_token(7, ACCESS, s)
    assert decode_token(token, ACCESS, s).user_id == 7
    assert decode_token(token, REFRESH, s) is None
    assert decode_token(token + "x", ACCESS, s) is None
    assert decode_token(token, ACCESS, Settings(secret_key="o" * 40)) is None
    expired = Settings(secret_key="k" * 40, access_token_minutes=-1)
    assert decode_token(create_token(7, ACCESS, expired)[0], ACCESS, s) is None


async def test_first_start_creates_database(tmp_path):
    db = tmp_path / "nested" / "fresh.db"
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{db}",
        run_migrations=True,
        secret_key="s" * 40,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "A",
                    "last_name": "B",
                    "login": "first",
                    "password": "password123",
                },
            )
            assert r.status_code == 201
    assert db.exists()
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    await engine.dispose()
    assert {
        "users",
        "refresh_tokens",
        "groups",
        "group_members",
        "categories",
        "transactions",
        "recurring_payments",
        "alembic_version",
    } <= tables
    # повторный старт на существующей базе не падает
    app2 = create_app(settings)
    async with app2.router.lifespan_context(app2):
        pass


def test_password_hash_and_bad_hash():
    from app.core.security import hash_password, verify_password

    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed) and not verify_password("x", hashed)
    assert not verify_password("x", "not-a-hash")


def test_utc_datetime_type_roundtrip():
    from datetime import datetime, timedelta, timezone

    from app.db.base import UTCDateTime

    column = UTCDateTime()
    plus3 = timezone(timedelta(hours=3))
    stored = column.process_bind_param(datetime(2024, 1, 1, 12, tzinfo=plus3), None)
    assert stored == datetime(2024, 1, 1, 9) and stored.tzinfo is None
    assert column.process_bind_param(datetime(2024, 1, 1, 9), None) == stored
    assert column.process_result_value(stored, None).tzinfo is timezone.utc
    assert column.process_bind_param(None, None) is None
    assert column.process_result_value(None, None) is None
