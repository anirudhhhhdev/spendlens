"""A5-A8: where the client IP comes from, who a failed login can lock out, memory use of the limiter,
and limits on sign-up and the heavy endpoints."""
import uuid

import pytest

from app import ratelimit
from app.config import get_settings


@pytest.fixture
def clock(monkeypatch):
    """Controllable time for the limiter (seconds)."""
    t = {"now": 1_000.0}
    monkeypatch.setattr(ratelimit, "now", lambda: t["now"])
    return t


@pytest.fixture
def behind_render(monkeypatch):
    """Production setting: one trusted proxy (Render) appends the real client IP on the right."""
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)


@pytest.fixture(autouse=True)
def fresh_limiters():
    ratelimit.reset_all()
    yield
    ratelimit.reset_all()


def _user(client, password="goodpass1"):
    email = f"rl{uuid.uuid4().hex[:8]}@example.com"
    assert client.post("/api/auth/register", json={"name": "R", "email": email, "password": password}).status_code == 201
    ratelimit.reset_all()  # registration counts against the sign-up limit; tests below start clean
    return email


def _login(client, email, password, xff=None):
    headers = {"X-Forwarded-For": xff} if xff else {}
    return client.post("/api/auth/login", json={"email": email, "password": password}, headers=headers)


# ---------- A5: spoofed X-Forwarded-For ----------

def test_spoofed_forwarded_for_cannot_reset_the_counter(client, behind_render, clock):
    email = _user(client)
    for i in range(get_settings().login_max_attempts):
        assert _login(client, email, "wrong", xff=f"10.0.0.{i}, 9.9.9.9").status_code == 401
        clock["now"] += 20  # longer than any back-off delay here (max 16 s), well inside the 300 s window
    # attacker changes the left-hand (client-controlled) entry; Render's entry on the right is unchanged
    r = _login(client, email, "wrong", xff="10.0.0.250, 9.9.9.9")
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_client_ip_takes_the_rightmost_trusted_entry(behind_render):
    from starlette.requests import Request
    req = Request({"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 1.2.3.4")], "client": ("10.1.1.1", 5)})
    assert ratelimit.client_ip(req) == "1.2.3.4"


def test_forwarded_headers_ignored_in_development(monkeypatch):
    from starlette.requests import Request
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 0)
    req = Request({"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6")], "client": ("127.0.0.1", 5)})
    assert ratelimit.client_ip(req) == "127.0.0.1"


def test_production_default_trusts_one_hop():
    from app.config import Settings
    assert Settings(env="production", jwt_secret="x" * 40).proxy_hops == 1
    assert Settings(env="development").proxy_hops == 0


# ---------- A6: an attacker can't lock the real owner out ----------

def test_attacker_ip_blocked_but_owner_can_still_sign_in(client, behind_render, clock):
    email = _user(client)
    for _ in range(get_settings().login_max_attempts):
        assert _login(client, email, "wrong", xff="6.6.6.6").status_code == 401
        clock["now"] += 20
    assert _login(client, email, "wrong", xff="6.6.6.6").status_code == 429
    # the owner from another IP: at most the (short, capped) per-email delay, then in
    clock["now"] += get_settings().login_backoff_cap_seconds + 1
    assert _login(client, email, "goodpass1", xff="7.7.7.7").status_code == 200


def test_per_email_delay_grows_and_is_capped(client, behind_render, clock):
    email = _user(client)
    s = get_settings()
    waits = []
    for i in range(s.login_backoff_free + 6):
        r = _login(client, email, "wrong", xff=f"8.8.{i}.1")  # a new IP every time
        if r.status_code == 429:
            waits.append(int(r.headers["Retry-After"]))
            clock["now"] += int(r.headers["Retry-After"])
            r = _login(client, email, "wrong", xff=f"8.8.{i}.1")
        assert r.status_code == 401
    assert waits == sorted(waits) and len(waits) >= 4
    assert max(waits) <= s.login_backoff_cap_seconds


def test_successful_login_clears_the_email_delay(client, behind_render, clock):
    email = _user(client)
    for i in range(get_settings().login_backoff_free):
        _login(client, email, "wrong", xff=f"5.5.5.{i}")
    clock["now"] += get_settings().login_backoff_cap_seconds + 1
    assert _login(client, email, "goodpass1", xff="5.5.5.200").status_code == 200
    assert _login(client, email, "wrong", xff="5.5.5.201").status_code == 401  # no delay left over


# ---------- A7: bounded memory ----------

def test_successful_logins_leave_no_entries(client):
    email = _user(client)
    for _ in range(5):
        assert _login(client, email, "goodpass1").status_code == 200
    assert ratelimit.size() == 0


def test_window_store_is_bounded_and_expires(clock):
    w = ratelimit.SlidingWindow(limit=3, window=60, maxsize=100)
    for i in range(1000):
        w.hit(f"k{i}")
    assert len(w) <= 100
    clock["now"] += 61
    assert len(w) == 0
    assert w.retry_after("k999") == 0


def test_checking_a_key_does_not_create_it(clock):
    w = ratelimit.SlidingWindow(limit=3, window=60)
    assert w.retry_after("never-seen") == 0
    assert len(w) == 0


# ---------- A8: sign-up and heavy endpoints ----------

def test_register_limited_per_ip(client, behind_render, monkeypatch):
    monkeypatch.setattr(get_settings(), "register_per_ip_per_hour", 5)  # the production default
    s = get_settings()
    codes = [client.post("/api/auth/register", json={"name": "S", "email": f"s{uuid.uuid4().hex[:8]}@example.com",
                                                     "password": "goodpass1"},
                         headers={"X-Forwarded-For": "4.4.4.4"}).status_code for _ in range(s.register_per_ip_per_hour + 1)]
    assert codes[:-1] == [201] * s.register_per_ip_per_hour
    assert codes[-1] == 429
    # another IP is unaffected
    assert client.post("/api/auth/register", json={"name": "S", "email": f"s{uuid.uuid4().hex[:8]}@example.com",
                                                   "password": "goodpass1"},
                       headers={"X-Forwarded-For": "4.4.4.5"}).status_code == 201


def test_suggest_limited_per_user(client, new_user, monkeypatch):
    monkeypatch.setattr(get_settings(), "suggest_per_user_per_hour", 3)
    codes = [client.post("/api/categories/suggest", json={"merchant": "DMart"}, headers=new_user).status_code
             for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_scan_limited_per_user(client, new_user, monkeypatch):
    monkeypatch.setattr(get_settings(), "scan_per_user_per_hour", 1)
    files = {"file": ("r.png", b"not an image", "image/png")}
    first = client.post("/api/receipts/scan", files=files, headers=new_user)
    assert first.status_code != 429
    r = client.post("/api/receipts/scan", files=files, headers=new_user)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
