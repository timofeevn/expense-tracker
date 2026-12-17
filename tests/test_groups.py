"""Группы, участники, общие транзакции и аналитика по группе."""

from tests.conftest import API, days_ago, make_category, make_tx, make_user


async def make_group(client, headers, name="Family") -> dict:
    r = await client.post(f"{API}/groups", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def test_group_crud(client, alice, bob):
    g = await make_group(client, alice["h"])
    assert g["owner_id"] == alice["id"] and len(g["members"]) == 1
    gid = g["id"]
    assert (
        await client.post(f"{API}/groups", json={"name": ""}, headers=alice["h"])
    ).status_code == 422
    assert len((await client.get(f"{API}/groups", headers=alice["h"])).json()) == 1
    assert (await client.get(f"{API}/groups", headers=bob["h"])).json() == []
    assert (
        await client.get(f"{API}/groups/{gid}", headers=bob["h"])
    ).status_code == 403
    assert (await client.get(f"{API}/groups/999", headers=bob["h"])).status_code == 404
    r = await client.put(
        f"{API}/groups/{gid}", json={"name": "Home"}, headers=alice["h"]
    )
    assert r.json()["name"] == "Home"
    assert (
        await client.put(f"{API}/groups/{gid}", json={"name": "X"}, headers=bob["h"])
    ).status_code == 403
    assert (
        await client.delete(f"{API}/groups/{gid}", headers=bob["h"])
    ).status_code == 403
    assert (
        await client.delete(f"{API}/groups/{gid}", headers=alice["h"])
    ).status_code == 204
    assert (
        await client.get(f"{API}/groups/{gid}", headers=alice["h"])
    ).status_code == 404


async def test_members(client, alice, bob):
    gid = (await make_group(client, alice["h"]))["id"]
    url = f"{API}/groups/{gid}/members"
    assert (
        await client.post(url, json={"login": "nobody"}, headers=alice["h"])
    ).status_code == 404
    assert (
        await client.post(url, json={"login": "bob"}, headers=bob["h"])
    ).status_code == 403
    r = await client.post(url, json={"login": "BOB"}, headers=alice["h"])
    assert r.status_code == 200 and len(r.json()["members"]) == 2
    assert (
        await client.post(url, json={"login": "bob"}, headers=alice["h"])
    ).status_code == 409
    # участник видит группу, но не управляет ею
    assert (
        await client.get(f"{API}/groups/{gid}", headers=bob["h"])
    ).status_code == 200
    assert (
        await client.put(f"{API}/groups/{gid}", json={"name": "X"}, headers=bob["h"])
    ).status_code == 403
    # владельца убрать нельзя, участник может выйти сам
    assert (
        await client.delete(f"{url}/{alice['id']}", headers=alice["h"])
    ).status_code == 409
    assert (await client.delete(f"{url}/999", headers=alice["h"])).status_code == 404
    carol = await make_user(client, "carol")
    assert (
        await client.delete(f"{url}/{bob['id']}", headers=carol["h"])
    ).status_code == 403
    r = await client.delete(f"{url}/{bob['id']}", headers=bob["h"])
    assert r.status_code == 200 and len(r.json()["members"]) == 1
    # владелец может убрать участника
    await client.post(url, json={"login": "bob"}, headers=alice["h"])
    r = await client.delete(f"{url}/{bob['id']}", headers=alice["h"])
    assert len(r.json()["members"]) == 1


async def test_group_transactions_visibility(client, alice, bob):
    gid = (await make_group(client, alice["h"]))["id"]
    await client.post(
        f"{API}/groups/{gid}/members", json={"login": "bob"}, headers=alice["h"]
    )
    a_cat = await make_category(client, alice["h"], "Food")
    b_cat = await make_category(client, bob["h"], "Food")
    shared = await make_tx(client, alice["h"], a_cat, title="shared", group_id=gid)
    await make_tx(client, alice["h"], a_cat, title="private")
    await make_tx(client, bob["h"], b_cat, title="bobs", group_id=gid)

    def titles(r):
        return sorted(t["title"] for t in r.json()["items"])

    r = await client.get(f"{API}/transactions", headers=bob["h"])
    assert titles(r) == ["bobs", "shared"]  # чужое приватное не видно
    r = await client.get(f"{API}/transactions?group_id={gid}", headers=alice["h"])
    assert titles(r) == ["bobs", "shared"]
    # участник читает групповую транзакцию, но не меняет её
    url = f"{API}/transactions/{shared['id']}"
    assert (await client.get(url, headers=bob["h"])).status_code == 200
    assert (
        await client.patch(url, json={"title": "x"}, headers=bob["h"])
    ).status_code == 404
    # посторонний не видит группу
    carol = await make_user(client, "carol")
    assert (
        await client.get(f"{API}/transactions?group_id={gid}", headers=carol["h"])
    ).status_code == 403
    assert (await client.get(url, headers=carol["h"])).status_code == 404


async def test_group_analytics(client, alice, bob):
    gid = (await make_group(client, alice["h"]))["id"]
    await client.post(
        f"{API}/groups/{gid}/members", json={"login": "bob"}, headers=alice["h"]
    )
    a_food = await make_category(client, alice["h"], "Food")
    b_food = await make_category(client, bob["h"], "Food")
    b_job = await make_category(client, bob["h"], "Salary")
    await make_tx(client, alice["h"], a_food, amount="300", group_id=gid)
    await make_tx(client, bob["h"], b_food, amount="100", group_id=gid)
    await make_tx(client, bob["h"], b_job, amount="1000", type="income", group_id=gid)
    await make_tx(client, alice["h"], a_food, amount="999")  # вне группы

    r = await client.get(f"{API}/groups/{gid}/analytics", headers=bob["h"])
    assert r.status_code == 200
    body = r.json()
    s = body["summary"]
    assert (s["income"], s["expense"], s["balance"]) == ("1000.00", "400.00", "600.00")
    food = s["expenses_by_category"][0]
    assert (
        food["category"] == "Food"
        and food["total"] == "400.00"
        and food["share_percent"] == 100.0
    )
    members = {m["login"]: m for m in body["by_member"]}
    assert (
        members["alice"]["expense"] == "300.00"
        and members["bob"]["income"] == "1000.00"
    )

    carol = await make_user(client, "carol")
    assert (
        await client.get(f"{API}/groups/{gid}/analytics", headers=carol["h"])
    ).status_code == 403
    assert (
        await client.get(f"{API}/groups/999/analytics", headers=alice["h"])
    ).status_code == 404
    r = await client.get(
        f"{API}/groups/{gid}/analytics?date_from={days_ago(0)}&date_to={days_ago(0)}",
        headers=alice["h"],
    )
    assert r.json()["summary"]["expense"] == "400.00"
    r = await client.get(
        f"{API}/groups/{gid}/analytics?date_to=2000-01-01", headers=alice["h"]
    )
    assert (
        r.json()["summary"]["balance"] == "0.00"
        and r.json()["by_member"][0]["income"] == "0.00"
    )


async def test_leaving_member_takes_transactions_out_of_group(client, alice, bob):
    gid = (await make_group(client, alice["h"]))["id"]
    url = f"{API}/groups/{gid}/members"
    await client.post(url, json={"login": "bob"}, headers=alice["h"])
    cat = await make_category(client, bob["h"], "Food")
    tx = await make_tx(client, bob["h"], cat, group_id=gid)
    await client.delete(f"{url}/{bob['id']}", headers=bob["h"])
    # транзакция осталась у Боба, но из группы ушла
    assert (
        await client.get(f"{API}/transactions/{tx['id']}", headers=bob["h"])
    ).json()["group_id"] is None
    r = await client.get(f"{API}/groups/{gid}/analytics", headers=alice["h"])
    assert r.json()["summary"]["expense"] == "0.00"


async def test_deleting_group_detaches_transactions(client, alice):
    """Внешние ключи работают и в SQLite: SET NULL при удалении группы."""
    gid = (await make_group(client, alice["h"]))["id"]
    cat = await make_category(client, alice["h"], "Food")
    tx = await make_tx(client, alice["h"], cat, group_id=gid)
    await client.delete(f"{API}/groups/{gid}", headers=alice["h"])
    got = await client.get(f"{API}/transactions/{tx['id']}", headers=alice["h"])
    assert got.status_code == 200 and got.json()["group_id"] is None
