"""Password reset by email. Nothing is really sent: the provider call is replaced by a list."""
import re
import urllib.error
import uuid
from datetime import UTC, datetime, timedelta

import pymongo
import pytest
from app import ratelimit
from app.config import get_settings
from app.services import mail

FORGOT, RESET = "/api/auth/forgot-password", "/api/auth/reset-password"


@pytest.fixture
def outbox(monkeypatch):
    s, sent = get_settings(), []
    monkeypatch.setattr(s, "brevo_api_key", "test-key")
    monkeypatch.setattr(s, "mail_from", "app@example.com")
    monkeypatch.setattr(s, "site_url", "https://site.example/")
    monkeypatch.setattr(mail, "_post", sent.append)
    return sent


def _db():
    return pymongo.MongoClient(get_settings().mongo_uri)[get_settings().mongo_db]


def _signup(client, password="firstpass1"):
    email = f"pr{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"name": "Asha", "email": email, "password": password})
    return email, {"Authorization": f"Bearer {r.json()['token']}"}


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password}).status_code


def _link(client, outbox, email):
    assert client.post(FORGOT, json={"email": email}).status_code == 200
    return re.search(r"https://site\.example/reset-password#token=(\S+)", outbox[-1]["textContent"])[1]


def test_reset_changes_the_password_once_and_signs_out(client, outbox):
    email, h = _signup(client)
    token = _link(client, outbox, email.upper())
    assert "Asha" not in str(outbox)  # a name typed by a stranger must not reach the mailbox
    assert outbox[0]["to"] == [{"email": email}] and outbox[0]["sender"]["email"] == "app@example.com"
    assert client.post(RESET, json={"token": token, "new_password": "short"}).status_code == 422  # and the link survives
    assert client.post(RESET, json={"token": token, "new_password": "secondpass2"}).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert (_login(client, email, "firstpass1"), _login(client, email, "secondpass2")) == (401, 200)
    assert "was changed" in outbox[1]["subject"] and len(outbox) == 2
    r = client.post(RESET, json={"token": token, "new_password": "thirdpass3"})
    assert r.status_code == 400 and "already used" in r.json()["detail"]


def test_unknown_email_and_demo_get_the_same_answer_and_no_mail(client, outbox):
    email, _ = _signup(client)
    demo, _ = _signup(client)
    _db().users.update_one({"email": demo}, {"$set": {"is_demo": True}})
    known, unknown, shared = (client.post(FORGOT, json={"email": e}) for e in (email, "nobody@example.com", demo))
    assert known.status_code == unknown.status_code == shared.status_code == 200
    assert known.json() == unknown.json() == shared.json()
    assert len(outbox) == 1


def test_database_holds_no_usable_token(client, outbox):
    token = _link(client, outbox, _signup(client)[0])
    assert token not in str(list(_db().password_resets.find()))


def test_expired_wrong_and_outdated_links(client, outbox):
    email, h = _signup(client)
    token = _link(client, outbox, email)
    uid = _db().users.find_one({"email": email})["_id"]
    _db().password_resets.update_many({"user_id": uid}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}})
    body = {"new_password": "secondpass2"}
    assert client.post(RESET, json=body | {"token": token}).status_code == 400
    assert client.post(RESET, json=body | {"token": "x" * 43}).status_code == 400
    token = _link(client, outbox, email)
    client.post("/api/auth/logout-all", headers=h)
    assert client.post(RESET, json=body | {"token": token}).status_code == 400
    assert _login(client, email, "firstpass1") == 200


def test_using_one_link_ends_the_others(client, outbox):
    email, _ = _signup(client)
    first, second = _link(client, outbox, email), _link(client, outbox, email)
    assert client.post(RESET, json={"token": first, "new_password": "secondpass2"}).status_code == 200
    assert client.post(RESET, json={"token": second, "new_password": "thirdpass3"}).status_code == 400


def test_limits(client, outbox, monkeypatch):
    email, _ = _signup(client)
    codes = [client.post(FORGOT, json={"email": e}).status_code for e in [email] * 4 + ["nobody@example.com"] * 4]
    assert codes == [200, 200, 200, 429] * 2  # the limit is no hint either
    ratelimit.reset_all()
    monkeypatch.setattr(get_settings(), "reset_emails_per_day", 1)
    other, _ = _signup(client)
    assert [client.post(FORGOT, json={"email": e}).status_code for e in (email, other)] == [200, 200]
    assert len(outbox) == 4


def test_off_until_configured(client):
    assert client.get("/api/auth/options").json() == {"password_reset": False}
    r = client.post(FORGOT, json={"email": "a@example.com"})
    assert r.status_code == 503 and "not set up" in r.json()["detail"]


def test_a_refused_email_is_logged_without_address_or_link(client, outbox, monkeypatch, caplog):
    def refuse(_):
        raise urllib.error.HTTPError(mail.URL, 401, "no", {}, None)
    monkeypatch.setattr(mail, "_post", refuse)
    email, _ = _signup(client)
    assert client.get("/api/auth/options").json() == {"password_reset": True}
    assert client.post(FORGOT, json={"email": email}).status_code == 200
    assert "provider answered 401" in caplog.text and email not in caplog.text and "token=" not in caplog.text


def test_deleting_the_account_removes_open_links(client, outbox):
    email, h = _signup(client)
    _link(client, outbox, email)
    uid = _db().users.find_one({"email": email})["_id"]
    client.request("DELETE", "/api/auth/me", json={"password": "firstpass1", "confirm": "DELETE"}, headers=h)
    assert _db().password_resets.count_documents({"user_id": uid}) == 0
