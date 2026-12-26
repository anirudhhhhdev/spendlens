"""B7: amounts are stored as whole paise. The API still speaks rupees with two decimals, and documents
written before the change (float rupees) are read correctly before and after the migration."""
import csv
import io
from datetime import datetime, timezone

import pymongo
import pytest
from bson import ObjectId

from app.config import get_settings
from app.money import to_paise, to_rupees


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri, tz_aware=True)[get_settings().mongo_db]


def _add(client, h, amount, **kw):
    r = client.post("/api/expenses", json={"merchant": "Kirana", "amount": amount, "date": "2026-11-02",
                                           "category": "Groceries"} | kw, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _uid(client, h):
    return ObjectId(client.get("/api/auth/me", headers=h).json()["id"])


@pytest.mark.parametrize("rupees,paise", [(0.1, 10), (19.99, 1999), (1.005, 101), (2.675, 268), (1234567.89, 123456789),
                                          (0, 0), (None, 0)])
def test_to_paise_rounds_half_up_on_the_written_value(rupees, paise):
    # 1.005 and 2.675 are the classic floats that round() gets wrong
    assert to_paise(rupees) == paise


def test_round_trip_is_exact():
    assert all(to_paise(to_rupees(p)) == p for p in range(0, 100_000, 7))


def test_stored_as_integers(client, new_user):
    _add(client, new_user, 19.99, tax=0.95, items=[{"name": "Atta", "qty": 1, "price": 19.04}])
    doc = _db().expenses.find_one({"user_id": _uid(client, new_user)})
    assert doc["amount_paise"] == 1999 and doc["tax_paise"] == 95 and doc["items"][0]["price_paise"] == 1904
    assert isinstance(doc["amount_paise"], int) and "amount" not in doc and "price" not in doc["items"][0]


def test_sums_are_exact_everywhere(client, new_user):
    for a in (0.1, 0.2, 0.7):
        _add(client, new_user, a)
    page = client.get("/api/expenses?month=2026-11", headers=new_user)
    assert page.json()["sum"] == 1.0 and '"amount":0.1' in page.text.replace(" ", "")
    o = client.get("/api/insights/overview?month=2026-11", headers=new_user).json()
    assert o["total"] == 1.0 and o["by_category"][0]["total"] == 1.0 and o["daily"][-1]["cumulative"] == 1.0
    assert o["top_merchants"][0]["total"] == 1.0
    # 0.1 + 0.2 + 0.7 as floats is 0.9999999999999999: a budget of exactly 1.00 must be 100 % used, not over
    client.put("/api/budgets", json={"category": "Groceries", "amount": 1.0}, headers=new_user)
    b = client.get("/api/budgets?month=2026-11", headers=new_user).json()["budgets"][0]
    assert (b["spent"], b["remaining"], b["pct"], b["status"]) == (1.0, 0.0, 100.0, "ok")


def test_csv_amounts(client, new_user):
    _add(client, new_user, 1234.5, tax=0.05)
    text = client.get("/api/expenses/export?month=2026-11", headers=new_user).text.lstrip("\ufeff")
    row = list(csv.reader(io.StringIO(text)))[1]
    assert (row[3], row[4]) == ("1234.50", "0.05")


def test_patch_and_get_use_rupees(client, new_user):
    e = _add(client, new_user, 10)
    r = client.patch(f"/api/expenses/{e['id']}", json={"amount": 10.01}, headers=new_user).json()
    assert r["amount"] == 10.01
    assert _db().expenses.find_one({"_id": ObjectId(e["id"])})["amount_paise"] == 1001


def _legacy(uid, amount, **kw):
    now = datetime.now(timezone.utc)
    return {"user_id": uid, "merchant": "Old Shop", "merchant_key": "old shop", "amount": amount, "tax": 1.25,
            "date": datetime(2026, 11, 5, tzinfo=timezone.utc), "category": "Groceries", "payment_mode": "UPI",
            "items": [{"name": "Rice", "qty": 1.0, "price": 45.5}], "created_at": now, "updated_at": now} | kw


def test_old_documents_work_before_and_after_migration(client, new_user):
    from scripts.migrate_money import migrate
    db, uid = _db(), _uid(client, new_user)
    db.expenses.insert_many([_legacy(uid, 0.1), _legacy(uid, 99.99)])
    db.budgets.insert_one({"user_id": uid, "category": "Groceries", "amount": 200.5})
    _add(client, new_user, 0.2)

    def view():
        page = client.get("/api/expenses?month=2026-11", headers=new_user).json()
        o = client.get("/api/insights/overview?month=2026-11", headers=new_user).json()
        b = client.get("/api/budgets?month=2026-11", headers=new_user).json()["budgets"][0]
        return (page["sum"], sorted((i["amount"], i["tax"], tuple(x["price"] for x in i["items"])) for i in page["items"]),
                o["total"], o["tax"], b["budget"], b["spent"])

    before = view()
    assert before[0] == 100.29 and before[2] == 100.29 and before[4] == 200.5

    dry = migrate(db, apply=False)
    assert dry["expenses"]["to_change"] >= 2 and db.expenses.count_documents({"user_id": uid, "amount": {"$exists": True}}) == 2
    done = migrate(db, apply=True)
    assert done["expenses"]["rupees_before"] == done["expenses"]["rupees_after"]
    assert db.expenses.count_documents({"amount": {"$exists": True}}) == 0
    assert db.budgets.count_documents({"amount": {"$exists": True}}) == 0
    assert view() == before                                      # nothing the user sees has changed
    assert migrate(db, apply=True)["expenses"]["to_change"] == 0  # safe to run twice
