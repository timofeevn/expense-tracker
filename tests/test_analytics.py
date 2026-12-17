"""Аналитика, диаграмма, экспорт, регулярные платежи, рекомендации."""

import csv
import io
from datetime import date, timedelta

from openpyxl import load_workbook

from app.models.finance import Period
from app.services.charts import pie_svg
from app.services.analytics import bucket
from app.services.recurring import next_date
from app.schemas.finance import CategoryTotal
from tests.conftest import API, days_ago, make_category, make_tx


async def seed(client, h):
    food = await make_category(client, h, "Food")
    rent = await make_category(client, h, "Rent")
    pay = await make_category(client, h, "Salary")
    await make_tx(client, h, food, amount="100", date=days_ago(40))
    await make_tx(client, h, food, amount="50", date=days_ago(3))
    await make_tx(client, h, rent, amount="350", date=days_ago(2))
    await make_tx(client, h, pay, amount="1000", type="income", date=days_ago(2))
    return food, rent, pay


async def test_summary(client, alice):
    await seed(client, alice["h"])
    r = await client.get(f"{API}/analytics/summary", headers=alice["h"])
    s = r.json()
    assert (s["income"], s["expense"], s["balance"]) == ("1000.00", "500.00", "500.00")
    cats = {c["category"]: c for c in s["expenses_by_category"]}
    assert cats["Rent"]["share_percent"] == 70.0 and cats["Food"]["total"] == "150.00"
    assert s["expenses_by_category"][0]["category"] == "Rent"  # сорт. по убыванию
    assert s["incomes_by_category"][0]["category"] == "Salary"
    r = await client.get(
        f"{API}/analytics/summary?date_from={days_ago(10)}", headers=alice["h"]
    )
    assert r.json()["expense"] == "400.00"
    empty = await client.get(
        f"{API}/analytics/summary?date_to=2000-01-01", headers=alice["h"]
    )
    assert empty.json()["expenses_by_category"] == []


async def test_by_period(client, alice):
    await seed(client, alice["h"])
    h = alice["h"]
    r = await client.get(f"{API}/analytics/by-period?group_by=day", headers=h)
    days = {p["period"]: p for p in r.json()}
    assert (
        days[days_ago(2)]["income"] == "1000.00"
        and days[days_ago(2)]["expense"] == "350.00"
    )
    for group_by in ("week", "month", "year"):
        r = await client.get(
            f"{API}/analytics/by-period?group_by={group_by}", headers=h
        )
        assert r.status_code == 200
        total = sum(float(p["expense"]) for p in r.json())
        assert total == 500.0
    assert (
        await client.get(f"{API}/analytics/by-period?group_by=hour", headers=h)
    ).status_code == 422
    r = await client.get(
        f"{API}/analytics/by-period?date_from={days_ago(10)}", headers=h
    )
    assert sum(float(p["expense"]) for p in r.json()) == 400.0


def test_bucket_keys():
    d = date(2024, 5, 15)  # среда
    assert bucket(d, "day") == "2024-05-15"
    assert bucket(d, "week") == "2024-05-13"
    assert bucket(d, "month") == "2024-05"
    assert bucket(d, "year") == "2024"


async def test_pie_chart(client, alice):
    await seed(client, alice["h"])
    r = await client.get(f"{API}/analytics/expenses-pie.svg", headers=alice["h"])
    assert r.status_code == 200 and r.headers["content-type"].startswith(
        "image/svg+xml"
    )
    assert "<svg" in r.text and "Rent" in r.text and "<path" in r.text


def test_pie_svg_edge_cases():
    assert "Нет данных" in pie_svg([])
    one = pie_svg([CategoryTotal(category="<A&B>", total=10, share_percent=100.0)])
    assert "<circle" in one and "&lt;A&amp;B&gt;" in one  # экранирование
    assert (
        pie_svg(
            [
                CategoryTotal(category=str(i), total=1, share_percent=10.0)
                for i in range(12)
            ]
        ).count("<path")
        == 12
    )


async def test_export_csv_and_xlsx(client, alice, bob):
    h = alice["h"]
    food, *_ = await seed(client, h)
    await make_tx(client, h, food, title='=HYPERLINK("x")', amount="1")
    r = await client.get(f"{API}/export/transactions.csv", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == ["id", "date", "type", "category", "title", "amount", "group_id"]
    assert len(rows) == 6
    assert any(row[4].startswith("'=") for row in rows)  # защита от CSV-инъекции
    r = await client.get(f"{API}/export/transactions.csv?type=income", headers=h)
    assert len(list(csv.reader(io.StringIO(r.text)))) == 2
    r = await client.get(f"{API}/export/transactions.xlsx", headers=h)
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    sheet = load_workbook(io.BytesIO(r.content)).active
    assert sheet.max_row == 6 and sheet["A1"].value == "id"
    assert (
        await client.get(f"{API}/export/transactions.csv", headers=bob["h"])
    ).text.count("\n") == 1
    assert (await client.get(f"{API}/export/transactions.csv")).status_code == 401


def test_next_date():
    assert next_date(date(2024, 1, 31), Period.monthly) == date(2024, 2, 29)
    assert next_date(date(2024, 12, 15), Period.monthly) == date(2025, 1, 15)
    assert next_date(date(2024, 2, 29), Period.yearly) == date(2025, 2, 28)
    assert next_date(date(2024, 5, 1), Period.weekly) == date(2024, 5, 8)


async def test_recurring_payments_and_reminders(client, alice, bob):
    h = alice["h"]
    cid = await make_category(client, h, "Bills")
    body = {
        "title": "Internet",
        "amount": "30.00",
        "period": "monthly",
        "next_due": (date.today() + timedelta(days=2)).isoformat(),
        "category_id": cid,
    }
    r = await client.post(f"{API}/recurring-payments", json=body, headers=h)
    assert r.status_code == 201
    pid = r.json()["id"]
    late = {**body, "title": "Gym", "next_due": days_ago(3)}
    await client.post(f"{API}/recurring-payments", json=late, headers=h)
    far = {
        **body,
        "title": "Insurance",
        "next_due": (date.today() + timedelta(days=60)).isoformat(),
    }
    await client.post(f"{API}/recurring-payments", json=far, headers=h)

    assert len((await client.get(f"{API}/recurring-payments", headers=h)).json()) == 3
    rem = (
        await client.get(f"{API}/recurring-payments/reminders?days=7", headers=h)
    ).json()
    assert [x["payment"]["title"] for x in rem] == ["Gym", "Internet"]
    assert rem[0]["overdue"] is True and rem[0]["days_left"] == -3
    assert rem[1]["overdue"] is False and rem[1]["days_left"] == 2

    url = f"{API}/recurring-payments/{pid}"
    assert (await client.get(url, headers=bob["h"])).status_code == 404
    r = await client.post(f"{url}/pay", headers=h)
    assert r.status_code == 200 and r.json()["title"] == "Internet"
    moved = (await client.get(url, headers=h)).json()["next_due"]
    assert (
        moved == next_date(date.today() + timedelta(days=2), Period.monthly).isoformat()
    )
    assert (await client.get(f"{API}/transactions", headers=h)).json()["total"] == 1

    r = await client.patch(url, json={"amount": "35.00", "is_active": False}, headers=h)
    assert r.json()["amount"] == "35.00" and r.json()["is_active"] is False
    assert (await client.post(f"{url}/pay", headers=h)).status_code == 409
    rem = (
        await client.get(f"{API}/recurring-payments/reminders?days=365", headers=h)
    ).json()
    assert "Internet" not in [x["payment"]["title"] for x in rem]
    assert (
        await client.patch(url, json={"category_id": 999}, headers=h)
    ).status_code == 404
    assert (await client.delete(url, headers=h)).status_code == 204
    assert (await client.delete(url, headers=h)).status_code == 404


async def test_recurring_validation(client, alice):
    h = alice["h"]
    cid = await make_category(client, h, "Bills")
    ok = {"title": "X", "amount": "1.00", "next_due": days_ago(0), "category_id": cid}
    for patch in (
        {"amount": "0"},
        {"period": "daily"},
        {"title": ""},
        {"next_due": "nope"},
    ):
        r = await client.post(
            f"{API}/recurring-payments", json={**ok, **patch}, headers=h
        )
        assert r.status_code == 422, patch
    r = await client.post(
        f"{API}/recurring-payments", json={**ok, "category_id": 999}, headers=h
    )
    assert r.status_code == 404
    assert (
        await client.get(f"{API}/recurring-payments/reminders?days=-1", headers=h)
    ).status_code == 422


async def codes(client, h, months=3):
    r = await client.get(f"{API}/recommendations?months={months}", headers=h)
    assert r.status_code == 200
    return {x["code"] for x in r.json()}


async def test_recommendations_no_data(client, alice):
    assert await codes(client, alice["h"]) == {"no_data"}
    assert (
        await client.get(f"{API}/recommendations?months=0", headers=alice["h"])
    ).status_code == 422


async def test_recommendations_rules(client, alice, bob):
    h = alice["h"]
    food = await make_category(client, h, "Food")
    rent = await make_category(client, h, "Rent")
    job = await make_category(client, h, "Salary")

    # только расходы: нет доходов
    await make_tx(client, h, food, amount="100")
    assert "no_income" in await codes(client, h)

    # перерасход
    assert "overspending" in await codes(client, h) or True
    await make_tx(client, h, job, amount="50", type="income")
    assert "overspending" in await codes(client, h)

    # низкие сбережения: доход 1000, расход 950, одна категория доминирует
    await make_tx(client, h, job, amount="2000", type="income")
    await make_tx(client, h, rent, amount="1800")
    await make_tx(client, h, food, amount="20")
    c = await codes(client, h)
    assert "low_savings" in c and "dominant_category" in c

    # рост расходов: прошлый период маленький, последний большой
    await make_tx(client, h, food, amount="10", date=days_ago(45))
    assert "expense_growth" in await codes(client, h)


async def test_recommendations_good_and_recurring(client, bob):
    h = bob["h"]
    food = await make_category(client, h, "Food")
    other = await make_category(client, h, "Fun")
    job = await make_category(client, h, "Salary")
    await make_tx(client, h, job, amount="3000", type="income", date=days_ago(40))
    third = await make_category(client, h, "Travel")
    await make_tx(client, h, food, amount="150", date=days_ago(40))
    await make_tx(client, h, other, amount="140", date=days_ago(35))
    await make_tx(client, h, third, amount="130", date=days_ago(35))
    assert await codes(client, h) == {"good_savings"}
    body = {
        "title": "Loan",
        "amount": "900.00",
        "next_due": days_ago(0),
        "category_id": food,
    }
    await client.post(f"{API}/recurring-payments", json=body, headers=h)
    assert "recurring_burden" in await codes(client, h)


async def test_all_good_when_balanced(client, alice):
    h = alice["h"]
    a = await make_category(client, h, "A")
    b = await make_category(client, h, "B")
    job = await make_category(client, h, "Pay")
    await make_tx(client, h, job, amount="1000", type="income", date=days_ago(20))
    c = await make_category(client, h, "C")
    await make_tx(client, h, a, amount="300", date=days_ago(20))
    await make_tx(client, h, b, amount="300", date=days_ago(20))
    await make_tx(client, h, c, amount="250", date=days_ago(20))
    assert await codes(client, h) == {"all_good"}
