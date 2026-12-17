"""Категории и транзакции: CRUD, пагинация, фильтры, сортировка, права."""

from tests.conftest import API, days_ago, make_category, make_tx


async def test_category_crud(client, alice, bob):
    h = alice["h"]
    cid = await make_category(client, h, "Food")
    assert (
        await client.post(f"{API}/categories", json={"name": "Food"}, headers=h)
    ).status_code == 409
    assert (
        await client.post(f"{API}/categories", json={"name": ""}, headers=h)
    ).status_code == 422
    # у другого пользователя может быть такая же категория
    await make_category(client, bob["h"], "Food")
    assert [
        c["name"] for c in (await client.get(f"{API}/categories", headers=h)).json()
    ] == ["Food"]
    assert (await client.get(f"{API}/categories/{cid}", headers=h)).json()[
        "name"
    ] == "Food"
    assert (
        await client.get(f"{API}/categories/{cid}", headers=bob["h"])
    ).status_code == 404
    r = await client.put(
        f"{API}/categories/{cid}", json={"name": "Groceries"}, headers=h
    )
    assert r.json()["name"] == "Groceries"
    other = await make_category(client, h, "Taxi")
    assert (
        await client.put(
            f"{API}/categories/{other}", json={"name": "Groceries"}, headers=h
        )
    ).status_code == 409
    assert (
        await client.delete(f"{API}/categories/{other}", headers=h)
    ).status_code == 204
    assert (
        await client.delete(f"{API}/categories/{other}", headers=h)
    ).status_code == 404


async def test_category_with_transactions_cannot_be_deleted(client, alice):
    cid = await make_category(client, alice["h"], "Food")
    await make_tx(client, alice["h"], cid)
    assert (
        await client.delete(f"{API}/categories/{cid}", headers=alice["h"])
    ).status_code == 409


async def test_transaction_crud(client, alice, bob):
    h = alice["h"]
    cid = await make_category(client, h, "Food")
    tx = await make_tx(client, h, cid, title="Lunch", amount="12.50")
    assert tx["amount"] == "12.50" and tx["user_id"] == alice["id"]
    url = f"{API}/transactions/{tx['id']}"
    assert (await client.get(url, headers=h)).json()["title"] == "Lunch"
    r = await client.patch(
        url, json={"title": "Dinner", "amount": "20.00", "type": "income"}, headers=h
    )
    assert r.json()["title"] == "Dinner" and r.json()["type"] == "income"
    # чужую транзакцию нельзя ни читать, ни менять, ни удалять
    assert (await client.get(url, headers=bob["h"])).status_code == 404
    assert (
        await client.patch(url, json={"title": "x"}, headers=bob["h"])
    ).status_code == 404
    assert (await client.delete(url, headers=bob["h"])).status_code == 404
    assert (await client.delete(url, headers=h)).status_code == 204
    assert (await client.get(url, headers=h)).status_code == 404


async def test_transaction_validation(client, alice, bob):
    h = alice["h"]
    cid = await make_category(client, h, "Food")
    base = {
        "title": "T",
        "type": "expense",
        "amount": "1.00",
        "date": days_ago(0),
        "category_id": cid,
    }
    bad = [
        {"amount": "0"},
        {"amount": "-5"},
        {"amount": "1.234"},
        {"amount": "abc"},
        {"type": "gift"},
        {"date": "2020-13-40"},
        {"title": ""},
        {"title": "x" * 151},
    ]
    for patch in bad:
        r = await client.post(f"{API}/transactions", json={**base, **patch}, headers=h)
        assert r.status_code == 422, patch
    assert (
        await client.post(
            f"{API}/transactions", json={**base, "category_id": 999}, headers=h
        )
    ).status_code == 404
    # категория другого пользователя
    other = await make_category(client, bob["h"], "Bob")
    assert (
        await client.post(
            f"{API}/transactions", json={**base, "category_id": other}, headers=h
        )
    ).status_code == 404
    assert (
        await client.post(
            f"{API}/transactions", json={**base, "group_id": 99}, headers=h
        )
    ).status_code == 403
    assert (await client.post(f"{API}/transactions", json=base)).status_code == 401
    tx = await make_tx(client, h, cid)
    url = f"{API}/transactions/{tx['id']}"
    assert (await client.patch(url, json={"amount": "0"}, headers=h)).status_code == 422
    assert (
        await client.patch(url, json={"category_id": 999}, headers=h)
    ).status_code == 404
    assert (
        await client.patch(url, json={"group_id": 99}, headers=h)
    ).status_code == 403
    # null в обязательных полях игнорируется
    assert (await client.patch(url, json={"title": None}, headers=h)).json()[
        "title"
    ] == "Test"


async def test_pagination_filters_and_sorting(client, alice):
    h = alice["h"]
    food = await make_category(client, h, "Food")
    taxi = await make_category(client, h, "Taxi")
    await make_tx(client, h, food, title="a", amount="10", date=days_ago(10))
    await make_tx(client, h, food, title="b", amount="30", date=days_ago(5))
    await make_tx(client, h, taxi, title="c", amount="20", date=days_ago(1))
    await make_tx(
        client, h, taxi, title="d", amount="500", type="income", date=days_ago(2)
    )

    r = await client.get(f"{API}/transactions", headers=h)
    page = r.json()
    assert page["total"] == 4 and len(page["items"]) == 4 and page["limit"] == 20
    assert [t["title"] for t in page["items"]] == ["c", "d", "b", "a"]  # дата убывает

    r = await client.get(f"{API}/transactions?limit=2&offset=1", headers=h)
    assert [t["title"] for t in r.json()["items"]] == ["d", "b"] and r.json()[
        "total"
    ] == 4
    assert (await client.get(f"{API}/transactions?offset=10", headers=h)).json()[
        "items"
    ] == []

    r = await client.get(f"{API}/transactions?category_id={taxi}", headers=h)
    assert r.json()["total"] == 2
    r = await client.get(f"{API}/transactions?type=income", headers=h)
    assert [t["title"] for t in r.json()["items"]] == ["d"]
    r = await client.get(
        f"{API}/transactions?date_from={days_ago(5)}&date_to={days_ago(2)}", headers=h
    )
    assert sorted(t["title"] for t in r.json()["items"]) == ["b", "d"]

    r = await client.get(f"{API}/transactions?sort_by=date&order=asc", headers=h)
    assert [t["title"] for t in r.json()["items"]] == ["a", "b", "d", "c"]
    r = await client.get(f"{API}/transactions?sort_by=amount&order=desc", headers=h)
    assert [t["title"] for t in r.json()["items"]][0] == "d"
    r = await client.get(f"{API}/transactions?sort_by=category&order=asc", headers=h)
    assert [t["category_id"] for t in r.json()["items"]] == [food, food, taxi, taxi]

    for query in (
        "limit=0",
        "limit=101",
        "offset=-1",
        "sort_by=bogus",
        "order=up",
        "type=x",
        "date_from=bad",
    ):
        assert (
            await client.get(f"{API}/transactions?{query}", headers=h)
        ).status_code == 422, query


async def test_users_see_only_own_transactions(client, alice, bob):
    cid = await make_category(client, alice["h"], "Food")
    await make_tx(client, alice["h"], cid)
    assert (await client.get(f"{API}/transactions", headers=bob["h"])).json()[
        "total"
    ] == 0


async def test_category_used_by_recurring_payment_cannot_be_deleted(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Bills")
    body = {"title": "Net", "amount": "10", "next_due": days_ago(0), "category_id": cid}
    assert (
        await client.post(f"{API}/recurring-payments", json=body, headers=h)
    ).status_code == 201
    assert (
        await client.delete(f"{API}/categories/{cid}", headers=h)
    ).status_code == 409


async def test_sql_injection_attempts_are_inert(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Food")
    await make_tx(client, h, cid, title="'; DROP TABLE transactions; --")
    for query in (
        "sort_by=date;DROP TABLE users",
        "category_id=1 OR 1=1",
        "type=' OR '1'='1",
    ):
        assert (
            await client.get(f"{API}/transactions?{query}", headers=h)
        ).status_code == 422
    r = await client.get(f"{API}/transactions", headers=h)
    assert r.json()["total"] == 1 and r.json()["items"][0]["title"].startswith("';")
