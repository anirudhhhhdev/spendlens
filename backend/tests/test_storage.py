"""B4: receipt photos must not fill the free database."""
import io

import numpy as np
import pymongo
import pytest
from app.config import get_settings
from app.services.images import MAX_BYTES, shrink_jpeg
from bson import ObjectId
from PIL import Image


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri)[get_settings().mongo_db]


def _photo(noise=60, size=(1500, 2000)):
    """Noisy, so it compresses badly - a worst case for the size limit."""
    a = np.random.default_rng(1).integers(200 - noise, 255, (size[1], size[0], 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _white():
    buf = io.BytesIO()
    Image.new("RGB", (800, 1000), "white").save(buf, "PNG")
    return buf.getvalue()


def _scan(client, h, data):
    return client.post("/api/receipts/scan", files={"file": ("r.jpg", data, "image/jpeg")}, headers=h)


@pytest.mark.parametrize("noise", [1, 60, 199])
def test_stored_photo_is_small(noise):
    out = shrink_jpeg(_photo(noise))
    assert len(out) <= MAX_BYTES == 250_000
    assert max(Image.open(io.BytesIO(out)).size) <= 1200


def test_usage_and_quota(client, new_user, monkeypatch):
    first = _scan(client, new_user, _white()).json()
    u = client.get("/api/receipts/usage", headers=new_user).json()
    assert u["photos"] == 1 and u["bytes"] == first["stored_bytes"] and u["quota_bytes"] == 50 * 1024 * 1024
    monkeypatch.setattr(get_settings(), "photo_quota_mb", 0)
    full = _scan(client, new_user, _white())  # the receipt is still read, only the photo is not kept
    assert full.status_code == 201 and full.json()["receipt_id"] is None
    assert any(c["id"] == "storage_full" for c in full.json()["checks"])
    assert client.get("/api/receipts/usage", headers=new_user).json()["photos"] == 1


def test_photo_can_be_dropped_after_saving(client, new_user):
    assert client.get("/api/auth/me", headers=new_user).json()["keep_photos"] is True
    r = client.patch("/api/auth/me", json={"keep_photos": False}, headers=new_user)
    assert r.status_code == 200 and r.json()["keep_photos"] is False
    scan = _scan(client, new_user, _white()).json()
    e = client.post("/api/expenses", json={"merchant": "A", "amount": 5, "date": "2026-11-02",
                                           "receipt_id": scan["receipt_id"]}, headers=new_user).json()
    assert e["receipt_id"] is None and e["source"] == "scan"
    assert _db()["receipts.files"].count_documents({"_id": ObjectId(scan["receipt_id"])}) == 0


def test_photo_is_deleted_with_its_expense(client, new_user):
    scan = _scan(client, new_user, _white()).json()
    e = client.post("/api/expenses", json={"merchant": "A", "amount": 5, "date": "2026-11-02",
                                           "receipt_id": scan["receipt_id"]}, headers=new_user).json()
    assert client.delete(f"/api/expenses/{e['id']}", headers=new_user).status_code == 204
    fid = ObjectId(scan["receipt_id"])
    assert _db()["receipts.files"].count_documents({"_id": fid}) == 0
    assert _db()["receipts.chunks"].count_documents({"files_id": fid}) == 0


def test_admin_report(client, new_user):
    from scripts.storage_report import report
    _scan(client, new_user, _white())
    r = report(_db())
    assert r["photos"] >= 1 and r["photo_mb"] > 0 and r["top_users"][0]["photos"] >= 1
