"""B8: impossible expense dates are refused."""
from datetime import datetime, timedelta, timezone

import pytest

IST = timezone(timedelta(hours=5, minutes=30))


def _expense(client, headers, **kw):
    body = {"merchant": "Chai Point", "amount": 40, "date": "2026-11-02"} | kw
    return client.post("/api/expenses", json=body, headers=headers)


# ---------- B8 ----------

@pytest.mark.parametrize("bad", ["2099-01-01", "0001-01-01", "1999-12-31"])
def test_impossible_dates_rejected(client, new_user, bad):
    r = _expense(client, new_user, date=bad)
    assert r.status_code == 422, r.text
    assert "2000-01-01" in r.text


def test_today_and_tomorrow_in_india_are_allowed(client, new_user):
    today = datetime.now(IST).date()
    assert _expense(client, new_user, date=today.isoformat()).status_code == 201
    assert _expense(client, new_user, date=(today + timedelta(days=1)).isoformat()).status_code == 201
    assert _expense(client, new_user, date=(today + timedelta(days=2)).isoformat()).status_code == 422
    assert _expense(client, new_user, date="2000-01-01").status_code == 201


def test_patch_also_checks_dates(client, new_user):
    eid = _expense(client, new_user).json()["id"]
    assert client.patch(f"/api/expenses/{eid}", json={"date": "2099-01-01"}, headers=new_user).status_code == 422


