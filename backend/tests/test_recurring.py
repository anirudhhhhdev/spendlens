"""Recurring expenses: dates, adding what is due exactly once, pausing, and the budget forecast."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from itertools import islice

import pymongo
import pytest
from app.config import get_settings
from app.services.recurring import dates_from, next_from, occurrence
from app.utils import to_utc_midnight, today
from bson import ObjectId

URL = "/api/recurring"


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri)[get_settings().mongo_db]


def _body(**over):
    return {"merchant": "Rent", "amount": 18000, "category": "Bills & Utilities", "every": "month",
            "next_date": (today() + timedelta(days=3)).isoformat(), "payment_mode": "UPI"} | over


def _add(client, h, **over):
    r = client.post(URL, json=_body(**over), headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _ledger(client, h):
    return client.get("/api/expenses?limit=100", headers=h).json()["items"]


def _uid(client, h):
    return ObjectId(client.get("/api/auth/me", headers=h).json()["id"])


def _due_since(client, h, rule, first: date):
    """As if the user had not opened the app since `first`."""
    uid, at = _uid(client, h), to_utc_midnight(first)
    _db().recurring.update_one({"_id": ObjectId(rule["id"])}, {"$set": {"start": at, "next_date": at}})
    _db().users.update_one({"_id": uid}, {"$set": {"recurring_next": at}})


# ---------- dates ----------

def test_the_31st_stays_the_31st():
    got = list(islice(dates_from(date(2027, 1, 31), "month", date(2027, 1, 31)), 4))
    assert got == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)]


def test_years_and_weeks():
    assert [occurrence(date(2028, 2, 29), "year", n) for n in (1, 4)] == [date(2029, 2, 28), date(2032, 2, 29)]
    assert next_from(date(2027, 1, 1), "week", date(2027, 3, 1)) == date(2027, 3, 5)


@pytest.mark.parametrize("every", ["week", "month", "year"])
def test_next_from_never_skips_a_date(every):
    start = date(2024, 1, 31)
    dates = [occurrence(start, every, n) for n in range(300)]
    for k in range(0, 1200, 7):
        first = start + timedelta(days=k)
        assert next_from(start, every, first) == next(d for d in dates if d >= first)


# ---------- adding ----------

def test_future_rule_adds_nothing_yet_and_today_adds_at_once(client, new_user):
    _add(client, new_user)
    assert _ledger(client, new_user) == []
    rule = _add(client, new_user, merchant="  Netflix ", amount=499, category="Entertainment", next_date=today().isoformat())
    (e,) = _ledger(client, new_user)
    assert (e["merchant"], e["amount"], e["date"], e["source"], e["category"]) == (
        "Netflix", 499, today().isoformat(), "recurring", "Entertainment")
    assert rule["next_date"] == next_from(today(), "month", today() + timedelta(days=1)).isoformat()


def test_catches_up_with_the_real_dates(client, new_user):
    rule = _add(client, new_user, every="week", amount=300)
    first = today() - timedelta(days=21)
    _due_since(client, new_user, rule, first)
    assert [e["date"] for e in _ledger(client, new_user)] == [(today() - timedelta(days=7 * n)).isoformat() for n in range(4)]
    assert client.get(URL, headers=new_user).json()[0]["next_date"] == (today() + timedelta(days=7)).isoformat()


def test_requests_at_the_same_moment_add_it_once(client, new_user):
    rule = _add(client, new_user, every="week", amount=300)
    _due_since(client, new_user, rule, today() - timedelta(days=14))
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda p: client.get(p, headers=new_user).status_code,
                              ["/api/expenses", "/api/insights/overview", "/api/budgets", URL] * 3))
    assert set(codes) == {200}
    assert len(_ledger(client, new_user)) == 3


def test_deleted_expense_does_not_come_back(client, new_user):
    _add(client, new_user, next_date=today().isoformat())
    (e,) = _ledger(client, new_user)
    client.delete(f"/api/expenses/{e['id']}", headers=new_user)
    assert _ledger(client, new_user) == []


# ---------- changing ----------

def test_change_affects_only_what_comes_next(client, new_user):
    rule = _add(client, new_user, next_date=today().isoformat())
    r = client.patch(f"{URL}/{rule['id']}", json={"amount": 19500.5}, headers=new_user).json()
    assert r["amount"] == 19500.5 and r["next_date"] == rule["next_date"]
    assert [e["amount"] for e in _ledger(client, new_user)] == [18000]
    day = (today() + timedelta(days=9)).isoformat()
    r = client.patch(f"{URL}/{rule['id']}", json={"next_date": day, "every": "week"}, headers=new_user).json()
    assert (r["next_date"], r["every"]) == (day, "week")


def test_pause_skips_what_falls_into_it(client, new_user):
    rule = _add(client, new_user, every="week", amount=300)
    one = f"{URL}/{rule['id']}"
    assert client.patch(one, json={"active": False}, headers=new_user).json()["active"] is False
    _db().recurring.update_one({"_id": ObjectId(rule["id"])}, {"$set": {
        k: to_utc_midnight(today() - timedelta(days=17)) for k in ("start", "next_date")}})
    assert _ledger(client, new_user) == []
    r = client.patch(one, json={"active": True}, headers=new_user).json()
    assert r["next_date"] == (today() + timedelta(days=4)).isoformat() and _ledger(client, new_user) == []


def test_delete_keeps_the_ledger(client, new_user):
    rule = _add(client, new_user, next_date=today().isoformat())
    assert client.delete(f"{URL}/{rule['id']}", headers=new_user).status_code == 204
    assert client.get(URL, headers=new_user).json() == [] and len(_ledger(client, new_user)) == 1
    assert "recurring_next" not in _db().users.find_one({"_id": _uid(client, new_user)})


def test_other_users_cannot_touch_it(client, new_user, auth_headers):
    one = f"{URL}/{_add(client, new_user)['id']}"
    assert client.patch(one, json={"amount": 1}, headers=auth_headers).status_code == 404
    assert client.delete(one, headers=auth_headers).status_code == 404
    assert client.get(URL).status_code == 401


@pytest.mark.parametrize("bad", [
    {"amount": 0}, {"amount": 0.001}, {"merchant": "  "}, {"category": "Rent"}, {"every": "day"}, {"payment_mode": "Gold"},
    {"next_date": (today() - timedelta(days=5)).isoformat()}, {"next_date": (today() + timedelta(days=500)).isoformat()}])
def test_bad_input_is_refused(client, new_user, bad):
    assert client.post(URL, json=_body(**bad), headers=new_user).status_code == 422


def test_export_and_account_deletion_include_them(client, new_user):
    _add(client, new_user)
    r = client.get("/api/auth/export", headers=new_user)
    assert r.json()["recurring_expenses"][0]["amount"] == 18000 and "paise" not in r.text
    uid = _uid(client, new_user)
    client.request("DELETE", "/api/auth/me", json={"password": "secret123", "confirm": "DELETE"}, headers=new_user)
    assert _db().recurring.count_documents({"user_id": uid}) == 0


def test_budget_forecast_knows_the_rent(client, new_user):
    client.put("/api/budgets", json={"category": "Bills & Utilities", "amount": 20000}, headers=new_user)
    _add(client, new_user, next_date=today().isoformat())
    (b,) = client.get("/api/budgets", headers=new_user).json()["budgets"]
    assert (b["spent"], b["projected"], b["status"]) == (18000, 18000, "ok")  # on any day of the month
