"""A1/A2: the demo account always has data around today, resets itself, and cannot be abused."""
import io
from datetime import UTC, datetime, timedelta

import pymongo
import pytest
from app import ratelimit
from app.config import get_settings
from app.services import demo
from PIL import Image


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri, tz_aware=True)[get_settings().mongo_db]


def _enter(client):
    r = client.post("/api/auth/demo")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["is_demo"] is True
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _png(shade=255):
    buf = io.BytesIO()
    Image.new("RGB", (700, 900), (shade, shade, shade)).save(buf, "PNG")
    return buf.getvalue()


def _age(hours):
    _db().users.update_one({"email": demo.EMAIL},
                           {"$set": {"demo_seeded_at": datetime.now(UTC) - timedelta(hours=hours)}})


@pytest.fixture
def h(client):
    _age(1000)  # every test starts from a fresh demo
    return _enter(client)


def test_every_screen_has_something_to_show(client, h):
    o = client.get("/api/insights/overview", headers=h).json()
    assert o["total"] > 0 and o["previous_total"] > 0
    assert len(o["by_category"]) >= 3 and len(o["budgets"]) >= 5 and o["top_merchants"]
    assert o["anomalies"], "at least one unusual expense this month"
    today = demo.today().isoformat()
    rows = client.get("/api/expenses?limit=100", headers=h).json()["items"]
    assert any(r["date"] == today for r in rows) and all(r["date"] <= today and r["demo"] for r in rows)
    assert len(client.get("/api/categories/overrides", headers=h).json()) >= 2


@pytest.mark.parametrize("day", ["2027-01-01", "2027-02-28", "2028-02-29", "2027-07-31"])
def test_data_is_good_on_any_calendar_day(day):
    from datetime import date
    today = date.fromisoformat(day)
    rows = demo.build_expenses("uid", today, datetime.now(UTC))
    dates = [r["date"].date() for r in rows]
    assert max(dates) == today and min(dates) >= today - timedelta(days=215)
    assert sum(d.strftime("%Y-%m") == day[:7] for d in dates) >= 5  # even on the 1st
    assert all(isinstance(r["amount_paise"], int) and r["amount_paise"] > 0 for r in rows)


def test_old_data_is_replaced_on_login(client, h):
    client.post("/api/expenses", json={"merchant": "VANDAL", "amount": 1, "date": demo.today().isoformat()}, headers=h)
    before = client.get("/api/expenses?q=VANDAL", headers=h).json()["total"]
    assert before == 1
    _enter(client)  # fresh data: nothing happens
    assert client.get("/api/expenses?q=VANDAL", headers=h).json()["total"] == 1
    _age(72)  # "seeded 3 days ago"
    r = client.post("/api/auth/login", json={"email": demo.EMAIL, "password": demo.PASSWORD})
    assert r.status_code == 200
    assert client.get("/api/expenses?q=VANDAL", headers=h).json()["total"] == 0
    u = _db().users.find_one({"email": demo.EMAIL})
    assert datetime.now(UTC) - u["demo_seeded_at"] < timedelta(minutes=1)


def test_two_logins_at_once_seed_only_once(client, h):
    _age(72)
    db = _db()
    assert client.portal.call(demo.claim_reset, _motor(client), db.users.find_one({"email": demo.EMAIL})) is True
    assert client.portal.call(demo.claim_reset, _motor(client), db.users.find_one({"email": demo.EMAIL})) is False


def _motor(client):
    from app.db import get_db
    return get_db()


def test_seeded_receipt_photos_exist(client, h):
    rows = client.get("/api/expenses?limit=100", headers=h).json()["items"]
    with_photo = [r for r in rows if r["receipt_id"]]
    assert len(with_photo) == 2
    assert client.get(f"/api/receipts/{with_photo[0]['receipt_id']}/image", headers=h).status_code == 200


def test_demo_writes_are_capped(client, h, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_writes_per_hour", 2)
    ratelimit.reset_all()
    body = {"merchant": "X", "amount": 1, "date": demo.today().isoformat()}
    codes = [client.post("/api/expenses", json=body, headers=h).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    assert client.post("/api/receipts/scan", files={"file": ("a.png", _png(), "image/png")}, headers=h).status_code == 429


def test_normal_accounts_are_not_capped_like_the_demo(client, new_user, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_writes_per_hour", 1)
    body = {"merchant": "X", "amount": 1, "date": "2026-11-02"}
    assert [client.post("/api/expenses", json=body, headers=new_user).status_code for _ in range(3)] == [201] * 3


def test_demo_scans_cannot_fill_the_storage(client, h, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_max_photos", 2)
    uid = _db().users.find_one({"email": demo.EMAIL})["_id"]
    ids = [client.post("/api/receipts/scan", files={"file": ("a.png", _png(200 + i), "image/png")},
                       headers=h).json()["receipt_id"]
           for i in range(4)]
    assert _db()["receipts.files"].count_documents({"metadata.user_id": uid, "metadata.synthetic": {"$ne": True}}) == 2
    assert client.get(f"/api/receipts/{ids[-1]}/image", headers=h).status_code == 200  # newest kept


def test_demo_corrections_never_reach_the_training_data(client, h):
    uid = _db().users.find_one({"email": demo.EMAIL})["_id"]
    client.post("/api/expenses", json={"merchant": "Poison Shop", "amount": 5, "date": demo.today().isoformat(),
                                       "category": "Travel", "suggested_category": "Groceries"}, headers=h)
    assert _db().category_feedback.count_documents({"user_id": uid}) == 0
    assert any(o["merchant"] == "Poison Shop" for o in client.get("/api/categories/overrides", headers=h).json())


def test_demo_bills_are_recurring_expenses(client):
    """Each monthly bill has a rule, and no bill is in the ledger twice for one month."""
    h = {"Authorization": f"Bearer {client.post('/api/auth/demo').json()['token']}"}
    rules = client.get("/api/recurring", headers=h).json()
    assert {r["merchant"] for r in rules} >= {m[0] for m in demo.MONTHLY}
    bills = [e for p in (1, 2, 3, 4) for e in client.get(f"/api/expenses?limit=100&page={p}", headers=h).json()["items"]
             if e["source"] == "recurring"]
    months = [(e["merchant"], e["date"][:7]) for e in bills]
    assert months and len(months) == len(set(months))
