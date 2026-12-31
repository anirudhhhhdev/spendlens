"""A9: password length rules. bcrypt only looks at the first 72 bytes and bcrypt 5 raises on longer
input, which used to surface as a 500 on sign-up."""
import uuid


def _email():
    return f"pw{uuid.uuid4().hex[:8]}@example.com"


def test_register_rejects_long_password_with_422_not_500(client):
    r = client.post("/api/auth/register", json={"name": "A", "email": _email(), "password": "a" * 100})
    assert r.status_code == 422, r.text
    assert "72 bytes" in r.text


def test_register_counts_bytes_not_characters(client):
    # 19 emoji = 76 bytes in UTF-8 but only 19 characters
    r = client.post("/api/auth/register", json={"name": "A", "email": _email(), "password": "😀" * 19})
    assert r.status_code == 422, r.text
    # 18 emoji = 72 bytes: allowed
    r = client.post("/api/auth/register", json={"name": "A", "email": _email(), "password": "😀" * 18})
    assert r.status_code == 201, r.text


def test_register_minimum_eight_characters(client):
    r = client.post("/api/auth/register", json={"name": "A", "email": _email(), "password": "1234567"})
    assert r.status_code == 422 and "8 characters" in r.text
    r = client.post("/api/auth/register", json={"name": "A", "email": _email(), "password": "12345678"})
    assert r.status_code == 201


def test_login_with_73_byte_password_is_401_not_500(client):
    email = _email()
    assert client.post("/api/auth/register", json={"name": "A", "email": email, "password": "goodpass1"}).status_code == 201
    for pw in ("b" * 73, "😀" * 19):
        r = client.post("/api/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 401, r.text


def test_verify_password_never_raises():
    from app.security import hash_password, verify_password
    h = hash_password("goodpass1")
    assert verify_password("goodpass1", h)
    assert verify_password("x" * 200, h) is False
    assert verify_password("goodpass1", "not-a-bcrypt-hash") is False
