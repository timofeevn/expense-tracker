"""Сквозной сценарий: семья ведёт общий бюджет от регистрации до отчётов."""

from datetime import date

from tests.conftest import API, PASSWORD


async def test_family_budget_journey(client):
    # 1. два человека регистрируются и входят
    tokens = {}
    for login in ("mom", "dad"):
        r = await client.post(
            f"{API}/auth/register",
            json={
                "first_name": "Fam",
                "last_name": login,
                "login": login,
                "password": PASSWORD,
            },
        )
        assert r.status_code == 201
        r = await client.post(
            f"{API}/auth/login", data={"username": login, "password": PASSWORD}
        )
        tokens[login] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    mom, dad = tokens["mom"], tokens["dad"]

    # 2. мама создаёт семейную группу и приглашает папу
    group = (
        await client.post(f"{API}/groups", json={"name": "Family"}, headers=mom)
    ).json()
    r = await client.post(
        f"{API}/groups/{group['id']}/members", json={"login": "dad"}, headers=mom
    )
    assert len(r.json()["members"]) == 2

    # 3. у каждого свои категории, транзакции идут в общую группу
    async def cat(h, name):
        return (
            await client.post(f"{API}/categories", json={"name": name}, headers=h)
        ).json()["id"]

    today = date.today().isoformat()

    async def tx(h, category, amount, kind="expense"):
        r = await client.post(
            f"{API}/transactions",
            json={
                "title": "t",
                "type": kind,
                "amount": amount,
                "date": today,
                "category_id": category,
                "group_id": group["id"],
            },
            headers=h,
        )
        assert r.status_code == 201

    await tx(mom, await cat(mom, "Salary"), "5000", "income")
    await tx(mom, await cat(mom, "Food"), "800")
    await tx(dad, await cat(dad, "Food"), "700")
    await tx(dad, await cat(dad, "Car"), "1500")

    # 4. регулярный платёж папы и напоминание
    car = (await client.get(f"{API}/categories", headers=dad)).json()
    car_id = next(c["id"] for c in car if c["name"] == "Car")
    r = await client.post(
        f"{API}/recurring-payments",
        json={
            "title": "Insurance",
            "amount": "200",
            "next_due": today,
            "category_id": car_id,
        },
        headers=dad,
    )
    pid = r.json()["id"]
    rem = (await client.get(f"{API}/recurring-payments/reminders", headers=dad)).json()
    assert [x["payment"]["id"] for x in rem] == [pid]
    assert (
        await client.post(f"{API}/recurring-payments/{pid}/pay", headers=dad)
    ).status_code == 200

    # 5. аналитика группы: общий баланс и вклад каждого
    a = (await client.get(f"{API}/groups/{group['id']}/analytics", headers=mom)).json()
    assert a["summary"]["income"] == "5000.00"
    food = next(
        c for c in a["summary"]["expenses_by_category"] if c["category"] == "Food"
    )
    assert food["total"] == "1500.00"
    assert {m["login"]: m["expense"] for m in a["by_member"]} == {
        "mom": "800.00",
        "dad": "2200.00",
    }

    # 6. папа смотрит личную диаграмму, рекомендации и выгружает отчёт
    assert (
        "<svg"
        in (await client.get(f"{API}/analytics/expenses-pie.svg", headers=dad)).text
    )
    assert (await client.get(f"{API}/recommendations", headers=dad)).status_code == 200
    csv = (
        await client.get(
            f"{API}/export/transactions.csv?group_id={group['id']}", headers=dad
        )
    ).text
    assert csv.count("\n") == 5  # заголовок и 4 групповые транзакции

    # 7. выход: refresh-токен перестаёт работать
    r = await client.post(
        f"{API}/auth/login", data={"username": "dad", "password": PASSWORD}
    )
    refresh = r.json()["refresh_token"]
    assert (
        await client.post(f"{API}/auth/logout", json={"refresh_token": refresh})
    ).status_code == 204
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": refresh})
    ).status_code == 401
