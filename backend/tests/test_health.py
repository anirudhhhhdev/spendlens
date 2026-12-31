"""A11: the public health check says only ok/degraded, survives a database outage, the app starts
without the database, and a database outage is a 503, not a sign-out."""
import pytest
from app import main
from app.config import get_settings
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError


class _DeadDB:
    """Stands in for an unreachable MongoDB."""
    def __getattr__(self, name):
        return self

    def __getitem__(self, name):
        return self

    def __call__(self, *a, **k):
        raise ServerSelectionTimeoutError("no servers")

    async def command(self, *a, **k):
        raise ServerSelectionTimeoutError("no servers")

    async def find_one(self, *a, **k):
        raise ServerSelectionTimeoutError("no servers")


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(get_settings(), "env", "production")


def test_public_health_says_only_status(client, production):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert "tesseract" not in r.text and "dev_secret" not in r.text


def test_health_details_in_development(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["db"] == "connected" and "ocr" in body


def test_health_degraded_not_500_when_database_down(client, production, monkeypatch):
    monkeypatch.setattr(main, "get_db", lambda: _DeadDB())
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "degraded"}


def test_database_outage_is_503_not_401(client, auth_headers, monkeypatch):
    from app import security
    monkeypatch.setattr(security, "get_db", lambda: _DeadDB())
    r = client.get("/api/auth/me", headers=auth_headers)
    assert r.status_code == 503, r.text


@pytest.mark.parametrize("error,status,logged", [
    (OperationFailure("bad auth : authentication failed", 8000), 503, "refused the user name or password"),
    (ServerSelectionTimeoutError("no servers"), 503, "cannot be reached"),
    (ServerSelectionTimeoutError("error=OperationFailure('bad auth')"), 503, "refused the user name or password"),
    (OperationFailure("some other mistake", 2), 500, "unhandled error"),
])
def test_sign_in_says_when_the_database_is_away(monkeypatch, caplog, error, status, logged):
    """Seen live on 2026-12-31: after a password change in Atlas, sign-in answered with a plain 500."""
    from app import auth

    def broken():
        raise error
    with TestClient(main.app, raise_server_exceptions=False) as c:
        monkeypatch.setattr(auth, "get_db", broken)
        r = c.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"})
    assert r.status_code == status and logged in caplog.text
    if status == 503:
        assert "database is not reachable" in r.json()["detail"] and r.headers["retry-after"]


def test_bad_token_is_still_401(client):
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401


def test_app_starts_while_database_is_down_and_recovers(monkeypatch):
    calls = {"n": 0}

    async def flaky_indexes():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ServerSelectionTimeoutError("no servers")

    monkeypatch.setattr(main, "ensure_indexes", flaky_indexes)
    monkeypatch.setattr(main, "INDEX_RETRY_SECONDS", 0.05)
    with TestClient(main.app) as c:
        assert c.get("/api/health").status_code == 200  # booted despite the failure
        import time
        for _ in range(100):
            if main.STATE["indexes_ready"]:
                break
            time.sleep(0.05)
    assert calls["n"] >= 2 and main.STATE["indexes_ready"]


def test_status_endpoint_tells_the_scan_page_about_ocr(client, auth_headers):
    body = client.get("/api/status", headers=auth_headers).json()
    assert set(body) == {"ocr_available"}


def test_model_page_does_not_expose_tesseract_path(client):
    assert "/usr/bin" not in client.get("/api/model").text and '"cmd"' not in client.get("/api/model").text
