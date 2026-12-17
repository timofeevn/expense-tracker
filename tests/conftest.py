"""Общие фикстуры: приложение с SQLite в памяти."""

from collections.abc import AsyncIterator
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.session import enable_sqlite_foreign_keys
from app.main import create_app

API = "/api/v1"
PASSWORD = "password123"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        run_migrations=False,
        secret_key="test-secret-key-with-at-least-32-bytes!",
    )


@pytest.fixture
async def app(settings) -> AsyncIterator:
    engine = create_async_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enable_sqlite_foreign_keys(engine)
    application = create_app(settings, engine=engine)
    async with application.router.lifespan_context(application):
        yield application
    await engine.dispose()


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def make_user(client, login: str) -> dict:
    """Регистрирует пользователя и возвращает заголовки и токены."""
    r = await client.post(
        f"{API}/auth/register",
        json={
            "first_name": "Ivan",
            "last_name": login.title(),
            "login": login,
            "password": PASSWORD,
        },
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        f"{API}/auth/login", data={"username": login, "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    tokens = r.json()
    return {
        "id": (await client.get(f"{API}/auth/me", headers=_h(tokens))).json()["id"],
        "h": _h(tokens),
        "tokens": tokens,
    }


def _h(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
async def alice(client) -> dict:
    return await make_user(client, "alice")


@pytest.fixture
async def bob(client) -> dict:
    return await make_user(client, "bob")


async def make_category(client, headers, name: str) -> int:
    r = await client.post(f"{API}/categories", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def make_tx(client, headers, category_id: int, **kw) -> dict:
    body = {
        "title": "Test",
        "type": "expense",
        "amount": "100.00",
        "date": date.today().isoformat(),
        "category_id": category_id,
        **kw,
    }
    r = await client.post(f"{API}/transactions", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()
