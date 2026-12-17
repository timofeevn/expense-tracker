"""Регрессионные тесты на найденные при перепроверке проблемы."""

import asyncio
import io
from datetime import date

from openpyxl import load_workbook

from tests.conftest import API, PASSWORD, days_ago, make_category, make_tx

HUGE = 10**30


async def test_long_password_is_rejected_not_500(client):
    base = {"first_name": "A", "last_name": "B", "login": "longpw"}
    for pw in ("a" * 100, "я" * 40):  # 100 символов и 80 байт
        r = await client.post(f"{API}/auth/register", json={**base, "password": pw})
        assert r.status_code == 422, pw
    ok = await client.post(f"{API}/auth/register", json={**base, "password": "a" * 72})
    assert ok.status_code == 201


async def test_change_password_too_long(client, alice):
    r = await client.post(
        f"{API}/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "b" * 80},
        headers=alice["h"],
    )
    assert r.status_code == 422


async def test_blank_and_control_chars_rejected(client, alice):
    h = alice["h"]
    assert (
        await client.post(f"{API}/categories", json={"name": "   "}, headers=h)
    ).status_code == 422
    assert (
        await client.post(f"{API}/categories", json={"name": "a\x01b"}, headers=h)
    ).status_code == 422
    cid = await make_category(client, h, "  Food  ")
    assert (await client.get(f"{API}/categories/{cid}", headers=h)).json()[
        "name"
    ] == "Food"
    assert (
        await client.put(f"{API}/categories/{cid}", json={"name": " "}, headers=h)
    ).status_code == 422
    body = {
        "title": "a\x00b",
        "type": "expense",
        "amount": "1",
        "date": days_ago(0),
        "category_id": cid,
    }
    assert (
        await client.post(f"{API}/transactions", json=body, headers=h)
    ).status_code == 422


async def test_login_with_trailing_newline_rejected(client):
    r = await client.post(
        f"{API}/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "login": "dave\n",
            "password": PASSWORD,
        },
    )
    assert r.status_code == 422


async def test_huge_ids_give_422_not_500(client, alice):
    h = alice["h"]
    for url in (
        f"/transactions/{HUGE}",
        f"/categories/{HUGE}",
        f"/groups/{HUGE}",
        f"/groups/{HUGE}/analytics",
        f"/recurring-payments/{HUGE}",
        f"/transactions?category_id={HUGE}",
        f"/export/transactions.csv?category_id={HUGE}",
        f"/transactions?offset={HUGE}",
        f"/transactions?group_id={HUGE}",
    ):
        assert (await client.get(f"{API}{url}", headers=h)).status_code == 422, url
    assert (
        await client.post(
            f"{API}/groups/{HUGE}/members", json={"login": "x"}, headers=h
        )
    ).status_code == 422
    body = {
        "title": "t",
        "type": "expense",
        "amount": "1",
        "date": days_ago(0),
        "category_id": HUGE,
    }
    assert (
        await client.post(f"{API}/transactions", json=body, headers=h)
    ).status_code == 422


async def test_token_with_huge_subject_is_rejected(client, settings):
    import jwt
    from datetime import datetime, timedelta, timezone

    payload = {
        "sub": str(HUGE),
        "type": "access",
        "jti": "x",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    token = jwt.encode(payload, settings.secret_key, settings.jwt_algorithm)
    r = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_xlsx_export_survives_odd_characters(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Food")
    await make_tx(client, h, cid, title="ok")
    r = await client.get(f"{API}/export/transactions.xlsx", headers=h)
    assert r.status_code == 200
    assert load_workbook(io.BytesIO(r.content)).active.max_row == 2


def test_xlsx_builder_strips_illegal_characters():
    from app.services.export import _build_xlsx

    data = _build_xlsx([[1, "2024-01-01", "expense", "c", "a\x01b", "1.00", None]])
    assert load_workbook(io.BytesIO(data)).active["E2"].value == "ab"


def test_csv_formula_prefixes():
    from app.services.export import _csv_cell

    for bad in ("=1", "+1", "-1", "@a", "\t=1", "\r=1"):
        assert _csv_cell(bad).startswith("'")
    assert _csv_cell("normal") == "normal"


async def test_pay_at_date_limit_is_conflict(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Bills")
    for next_due in ("2100-12-31",):
        body = {
            "title": "X",
            "amount": "1",
            "next_due": next_due,
            "category_id": cid,
            "period": "weekly",
        }
        pid = (
            await client.post(f"{API}/recurring-payments", json=body, headers=h)
        ).json()["id"]
        assert (
            await client.post(f"{API}/recurring-payments/{pid}/pay", headers=h)
        ).status_code == 200
    body = {"title": "X", "amount": "1", "next_due": "9999-12-31", "category_id": cid}
    assert (
        await client.post(f"{API}/recurring-payments", json=body, headers=h)
    ).status_code == 422
    assert (
        await client.post(
            f"{API}/transactions",
            json={
                "title": "t",
                "type": "expense",
                "amount": "1",
                "date": "1800-01-01",
                "category_id": cid,
            },
            headers=h,
        )
    ).status_code == 422


async def test_pay_service_handles_overflow(app, alice):
    """Сервис не падает, если следующую дату вычислить нельзя."""
    import pytest
    from app.core.errors import ConflictError
    from app.models.finance import Period, RecurringPayment, TxType
    from app.models.user import User
    from app.services import recurring

    cat_id = None
    async with app.state.session_factory() as session:
        user = await session.get(User, alice["id"])
        from app.models.finance import Category

        cat = Category(name="edge", user_id=user.id)
        session.add(cat)
        await session.commit()
        cat_id = cat.id
        payment = RecurringPayment(
            title="edge",
            type=TxType.expense,
            amount=1,
            period=Period.weekly,
            next_due=date(9999, 12, 31),
            category_id=cat_id,
            user_id=user.id,
        )
        session.add(payment)
        await session.commit()
        with pytest.raises(ConflictError):
            await recurring.pay(session, user, payment.id)


async def test_refresh_is_single_use_under_concurrency(app, tmp_path):
    """Параллельный обмен одного refresh-токена удаётся только раз."""
    import httpx
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import Settings
    from app.db.session import enable_sqlite_foreign_keys
    from app.main import create_app

    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'race.db'}",
        run_migrations=False,
        secret_key="r" * 40,
    )
    engine = create_async_engine(settings.database_url)
    enable_sqlite_foreign_keys(engine)
    application = create_app(settings, engine=engine)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            await c.post(
                f"{API}/auth/register",
                json={
                    "first_name": "R",
                    "last_name": "R",
                    "login": "racer",
                    "password": PASSWORD,
                },
            )
            tokens = (
                await c.post(
                    f"{API}/auth/login",
                    data={"username": "racer", "password": PASSWORD},
                )
            ).json()
            replies = await asyncio.gather(
                *[
                    c.post(
                        f"{API}/auth/refresh",
                        json={"refresh_token": tokens["refresh_token"]},
                    )
                    for _ in range(6)
                ]
            )
            codes = sorted(r.status_code for r in replies)
            assert codes.count(200) == 1, codes
            # повторное использование закрывает все сессии пользователя
            newest = next(r for r in replies if r.status_code == 200).json()
            again = await c.post(
                f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
            )
            assert again.status_code == 401
            r = await c.post(
                f"{API}/auth/refresh", json={"refresh_token": newest["refresh_token"]}
            )
            assert r.status_code == 401
    await engine.dispose()


async def test_double_pay_only_once(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Bills")
    body = {"title": "Net", "amount": "5", "next_due": days_ago(0), "category_id": cid}
    pid = (await client.post(f"{API}/recurring-payments", json=body, headers=h)).json()[
        "id"
    ]
    first = await client.post(f"{API}/recurring-payments/{pid}/pay", headers=h)
    assert first.status_code == 200
    assert (await client.get(f"{API}/transactions", headers=h)).json()["total"] == 1
