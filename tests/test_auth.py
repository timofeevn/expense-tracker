"""Регистрация, вход, refresh, смена пароля."""

from tests.conftest import API, PASSWORD, make_user


async def test_register_and_me(client, alice):
    r = await client.get(f"{API}/auth/me", headers=alice["h"])
    assert r.status_code == 200
    body = r.json()
    assert body["login"] == "alice" and body["first_name"] == "Ivan"
    assert "password" not in r.text and "hashed" not in r.text


async def test_register_login_is_case_insensitive_and_unique(client, alice):
    r = await client.post(
        f"{API}/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "login": "ALICE",
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409


async def test_register_validation(client):
    good = {"first_name": "A", "last_name": "B", "login": "user1", "password": PASSWORD}
    bad_values = [
        {"login": "ab"},
        {"login": "bad login!"},
        {"login": "x" * 51},
        {"password": "short"},
        {"first_name": ""},
        {"last_name": ""},
    ]
    for patch in bad_values:
        r = await client.post(f"{API}/auth/register", json={**good, **patch})
        assert r.status_code == 422, patch
    for missing in good:
        body = {k: v for k, v in good.items() if k != missing}
        assert (await client.post(f"{API}/auth/register", json=body)).status_code == 422


async def test_login_errors(client, alice):
    for creds in (
        {"username": "alice", "password": "wrongpass123"},
        {"username": "nobody", "password": PASSWORD},
        {"username": "' OR '1'='1", "password": "x"},
    ):
        assert (await client.post(f"{API}/auth/login", data=creds)).status_code == 401


async def test_protected_routes_need_valid_access_token(client, alice):
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    bad = {"Authorization": "Bearer junk"}
    assert (await client.get(f"{API}/auth/me", headers=bad)).status_code == 401
    # refresh-токен нельзя использовать как access
    as_access = {"Authorization": f"Bearer {alice['tokens']['refresh_token']}"}
    assert (await client.get(f"{API}/auth/me", headers=as_access)).status_code == 401


async def test_refresh_rotates_tokens(client, alice):
    old = alice["tokens"]["refresh_token"]
    r = await client.post(f"{API}/auth/refresh", json={"refresh_token": old})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != old
    # повторное использование старого токена запрещено
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": old})
    ).status_code == 401
    # новый access работает
    h = {"Authorization": f"Bearer {new['access_token']}"}
    assert (await client.get(f"{API}/auth/me", headers=h)).status_code == 200


async def test_refresh_rejects_garbage_and_access_token(client, alice):
    for token in ("garbage", alice["tokens"]["access_token"]):
        r = await client.post(f"{API}/auth/refresh", json={"refresh_token": token})
        assert r.status_code == 401


async def test_logout_revokes_refresh(client, alice):
    token = alice["tokens"]["refresh_token"]
    assert (
        await client.post(f"{API}/auth/logout", json={"refresh_token": token})
    ).status_code == 204
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": token})
    ).status_code == 401
    # выход с мусорным токеном не падает
    assert (
        await client.post(f"{API}/auth/logout", json={"refresh_token": "junk"})
    ).status_code == 204


async def test_change_password(client, alice):
    url = f"{API}/auth/change-password"
    new = "brandnewpass1"
    assert (
        await client.post(
            url, json={"old_password": "wrong", "new_password": new}, headers=alice["h"]
        )
    ).status_code == 422
    assert (
        await client.post(
            url,
            json={"old_password": PASSWORD, "new_password": PASSWORD},
            headers=alice["h"],
        )
    ).status_code == 422
    assert (
        await client.post(
            url,
            json={"old_password": PASSWORD, "new_password": "short"},
            headers=alice["h"],
        )
    ).status_code == 422
    r = await client.post(
        url, json={"old_password": PASSWORD, "new_password": new}, headers=alice["h"]
    )
    assert r.status_code == 200 and "refresh_token" in r.json()
    # старый refresh отозван, старый пароль не подходит, новый подходит
    old_refresh = alice["tokens"]["refresh_token"]
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": old_refresh})
    ).status_code == 401
    assert (
        await client.post(
            f"{API}/auth/login", data={"username": "alice", "password": PASSWORD}
        )
    ).status_code == 401
    assert (
        await client.post(
            f"{API}/auth/login", data={"username": "alice", "password": new}
        )
    ).status_code == 200


async def test_health(client):
    assert (await client.get("/health")).json() == {"status": "ok"}


async def test_deleted_user_token_is_rejected(client, app):
    from sqlalchemy import delete
    from app.models.user import User

    u = await make_user(client, "ghost")
    async with app.state.session_factory() as session:
        await session.execute(delete(User).where(User.id == u["id"]))
        await session.commit()
    assert (await client.get(f"{API}/auth/me", headers=u["h"])).status_code == 401
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": u["tokens"]["refresh_token"]}
    )
    assert r.status_code == 401
