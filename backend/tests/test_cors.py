"""B10: CORS does not allow credentials (the app uses bearer tokens, not cookies)."""


# ---------- B10 ----------

def test_cors_does_not_allow_credentials(client):
    r = client.options("/api/expenses", headers={"Origin": "http://localhost:5174",
                                                 "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-credentials") is None
