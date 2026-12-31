"""A10: change password, log out everywhere, delete the account and everything in it, JSON export."""
import io
import uuid

import jwt
import pymongo
import pytest
from app.config import get_settings
from bson import ObjectId
from PIL import Image


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri)[get_settings().mongo_db]


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _signup(client, password="firstpass1"):
    email = f"acc{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"name": "Acc", "email": email, "password": password})
    assert r.status_code == 201
    return email, _bearer(r.json()["token"])


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(buf, "PNG")
    return buf.getvalue()


def test_change_password_needs_current_and_ends_other_sessions(client):
    email, h = _signup(client)
    other_device = _bearer(_login(client, email, "firstpass1").json()["token"])
    url = "/api/auth/change-password"
    assert client.post(url, json={"current_password": "wrong", "new_password": "secondpass2"}, headers=h).status_code == 403
    assert client.post(url, json={"current_password": "firstpass1", "new_password": "short"}, headers=h).status_code == 422
    r = client.post(url, json={"current_password": "firstpass1", "new_password": "secondpass2"}, headers=h)
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=_bearer(r.json()["token"])).status_code == 200  # this device stays in
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.get("/api/auth/me", headers=other_device).status_code == 401
    assert _login(client, email, "secondpass2").status_code == 200
    assert _login(client, email, "firstpass1").status_code == 401


def test_logout_everywhere(client):
    email, h = _signup(client)
    h2 = _bearer(_login(client, email, "firstpass1").json()["token"])
    assert client.post("/api/auth/logout-all", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.get("/api/auth/me", headers=h2).status_code == 401
    assert _login(client, email, "firstpass1").status_code == 200


def test_tokens_from_before_versions_still_work(client):
    """Tokens issued before this change have no "ver"; the deploy must not sign everybody out."""
    _, h = _signup(client)
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    _db().users.update_one({"_id": ObjectId(uid)}, {"$unset": {"token_version": ""}})
    legacy = jwt.encode({"sub": uid, "exp": 9999999999}, get_settings().jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers=_bearer(legacy)).status_code == 200


def test_delete_account_removes_everything(client):
    email, h = _signup(client)
    uid = ObjectId(client.get("/api/auth/me", headers=h).json()["id"])
    scan = client.post("/api/receipts/scan", files={"file": ("r.png", _png(), "image/png")}, headers=h).json()
    client.post("/api/expenses", json={"merchant": "Chai Point", "amount": 40, "date": "2026-11-02",
                                       "category": "Food & Dining", "suggested_category": "Other",
                                       "receipt_id": scan["receipt_id"]}, headers=h)
    client.put("/api/budgets", json={"category": "Groceries", "amount": 5000}, headers=h)
    db = _db()
    owned = [("expenses", {"user_id": uid}), ("budgets", {"user_id": uid}), ("merchant_overrides", {"user_id": uid}),
             ("category_feedback", {"user_id": uid}), ("receipts.files", {"metadata.user_id": uid})]
    file_ids = [f["_id"] for f in db["receipts.files"].find({"metadata.user_id": uid}, {"_id": 1})]
    for coll, f in owned:
        assert db[coll].count_documents(f) == 1, coll
    assert db["receipts.chunks"].count_documents({"files_id": {"$in": file_ids}}) > 0

    def delete(password, confirm):
        return client.request("DELETE", "/api/auth/me", json={"password": password, "confirm": confirm}, headers=h)

    assert delete("firstpass1", "nope").status_code == 422
    assert delete("wrongpass1", "DELETE").status_code == 403
    assert db.users.count_documents({"_id": uid}) == 1
    assert delete("firstpass1", "DELETE").status_code == 200

    for coll, f in [*owned, ("users", {"_id": uid}), ("receipts.chunks", {"files_id": {"$in": file_ids}})]:
        assert db[coll].count_documents(f) == 0, coll
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert _login(client, email, "firstpass1").status_code == 401


def test_json_export_has_all_my_data_and_nobody_elses(client):
    _, h = _signup(client)
    _, other = _signup(client)
    client.post("/api/expenses", json={"merchant": "Mine", "amount": 12.5, "date": "2026-11-02",
                                         "details": {"cgst": 0.3, "bill_no": "A-7"}}, headers=h)
    client.post("/api/expenses", json={"merchant": "Theirs", "amount": 99, "date": "2026-11-02"}, headers=other)
    client.put("/api/budgets", json={"category": "Groceries", "amount": 5000}, headers=h)
    r = client.get("/api/auth/export", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert set(data) >= {"exported_at", "user", "expenses", "budgets", "merchant_overrides", "category_corrections",
                         "receipts"}
    assert [e["merchant"] for e in data["expenses"]] == ["Mine"] and len(data["budgets"]) == 1
    assert data["expenses"][0]["details"] == {"cgst": 0.3, "bill_no": "A-7"} and "paise" not in r.text
    assert "password_hash" not in r.text and "user_id" not in r.text


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/api/auth/change-password", {"current_password": "firstpass1", "new_password": "hacked123"}),
    ("POST", "/api/auth/logout-all", None),
    ("DELETE", "/api/auth/me", {"password": "firstpass1", "confirm": "DELETE"}),
])
def test_demo_account_is_protected(client, method, path, body):
    email, h = _signup(client)
    _db().users.update_one({"email": email}, {"$set": {"is_demo": True}})
    r = client.request(method, path, json=body, headers=h)
    assert r.status_code == 403 and "demo" in r.text.lower()
    assert _login(client, email, "firstpass1").status_code == 200
