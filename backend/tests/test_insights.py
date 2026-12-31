"""Alerts, recurring payments, written insights and the analytics endpoint."""
from datetime import date, timedelta

from app.services import alerts, insights
from app.services.anomaly import stats_of
from app.services.ledger import Row
from app.utils import shift_month

N = iter(range(10**9))


def row(day, merchant="Shop", rupees=100.0, category="Groceries"):
    return Row(str(next(N)), date.fromisoformat(day), merchant, merchant.lower(), category, round(rupees * 100))


def month_of(month, amount, category="Groceries", merchant="DMart", n=2):
    return [row(f"{month}-{5 + 3 * i:02d}", f"{merchant}", amount / n + i, category) for i in range(n)]


FOUR = [f"2026-0{m}" for m in range(5, 9)]


# ---------- alerts ----------

def test_normal_months_raise_no_alert():
    rows = [r for m in [*FOUR, "2026-09"] for r in month_of(m, 4000)]
    assert alerts.find(rows, "2026-09") == []


def test_category_increase_names_the_purchases():
    rows = [r for m in FOUR for r in month_of(m, 4000, n=6) + month_of(m, 20000, "Bills & Utilities", "Rent", 1)]
    rows += month_of("2026-09", 9000, n=7) + month_of("2026-09", 20000, "Bills & Utilities", "Rent", 1)
    (found,) = alerts.find(rows, "2026-09")
    assert found["type"] == "category_increase" and "Groceries spending is up in September" == found["title"]
    assert found["count"] == 7 and {t["merchant"] for t in found["transactions"]} == {"DMart"}
    assert found["total"] == round(sum(t["amount"] for t in found["transactions"]), 2)
    assert "4 months before" in found["detail"]


def test_rent_paid_early_is_not_an_increase():
    rows = [r for m in FOUR for r in month_of(m, 20000, "Bills & Utilities", "Rent", 1)] + \
           [row("2026-09-01", "Rent", 20000, "Bills & Utilities")]
    assert alerts.find(rows, "2026-09") == []


def test_total_increase():
    rows = [r for m in FOUR for r in month_of(m, 4000)] + month_of("2026-09", 12000, n=4)
    assert {a["type"] for a in alerts.find(rows, "2026-09")} == {"spending_increase", "category_increase"}


def test_too_little_history_says_so_instead_of_guessing():
    rows = month_of("2026-08", 1000) + month_of("2026-09", 30000)
    assert alerts.increases(rows, "2026-09") == [] and alerts.merchant_activity(rows, "2026-09") == []
    h = alerts.history(rows, "2026-09", stats_of([]))
    assert h["months"] == 1 and "2 more to go" in h["message"] and "6 expenses" in h["message"]
    full = alerts.history([r for m in FOUR for r in month_of(m, 1000)], "2026-09", stats_of([("Groceries", "x", 10.0)] * 6))
    assert full["message"] is None


def test_repeated_payment():
    rows = [row("2026-09-10", "Croma", 1999), row("2026-09-10", "Croma", 1999), row("2026-09-12", "DMart", 1999)]
    (a,) = alerts.repeated(rows, "2026-09")
    assert a["title"] == "Croma ₹1,999, 2 times on the same day" and a["count"] == 2
    next_day = [row("2026-09-10", "Croma", 500), row("2026-09-11", "Croma", 500)]
    assert "within a day" in alerts.repeated(next_day, "2026-09")[0]["title"]


def test_habits_and_small_amounts_are_not_repeats():
    tea = [row(f"2026-09-{d:02d}", "Tea", 20) for d in (1, 1, 2)]
    lunch = [row(f"2026-09-{d:02d}", "Canteen", 150) for d in range(1, 12)]
    assert alerts.repeated(tea + lunch, "2026-09") == []


def test_a_monthly_bill_charged_twice_is_found():
    rows = [row(f"{m}-07", "Airtel", 599, "Bills & Utilities") for m in [*FOUR, "2026-09", "2026-09"]]
    assert alerts.repeated(rows, "2026-09")[0]["count"] == 2


def test_one_large_purchase_is_not_a_spending_trend():
    """Categories with a few large purchases swing a lot by themselves."""
    rows = [row(f"{m}-10", "Croma", a, "Shopping") for m, a in zip(FOUR, (2000, 500, 3000, 900))]
    assert alerts.increases([*rows, row("2026-09-10", "Croma", 4000, "Shopping")], "2026-09") == []


def test_unusually_many_visits():
    rows = [row(f"{m}-{d}", "Swiggy", 300, "Food & Dining") for m in FOUR for d in ("03", "20")]
    rows += [row(f"2026-09-{d:02d}", "Swiggy", 90 + d, "Food & Dining") for d in range(2, 12)]
    (a,) = alerts.merchant_activity(rows, "2026-09")
    assert a["title"] == "10 purchases at Swiggy in September" and "usually 2 a month" in a["detail"]


# ---------- recurring ----------

def test_monthly_subscription_and_varying_bill():
    rows = [row(f"{m}-07", "Netflix", 199, "Entertainment") for m in FOUR]
    rows += [row(f"{m}-1{i}", "BESCOM", a, "Bills & Utilities") for i, (m, a) in enumerate(zip(FOUR, (1200, 1350, 1100, 1280)))]
    found = {r["merchant"]: r for r in insights.recurring(rows, date(2026, 8, 20))}
    assert found["Netflix"]["every"] == "monthly" and found["Netflix"]["same_amount"] and found["Netflix"]["amount"] == 199
    assert found["Netflix"]["next"] == "2026-09-07" and found["Netflix"]["count"] == 4
    assert not found["BESCOM"]["same_amount"]


def test_irregular_shopping_and_stopped_payments_are_not_recurring():
    shop = [row(f"2026-08-{d:02d}", "DMart", a) for d, a in ((1, 300), (4, 900), (5, 120), (19, 2000))]
    stopped = [row(f"2026-0{m}-05", "Gym", 1500, "Health") for m in (1, 2, 3)]
    assert insights.recurring(shop + stopped, date(2026, 8, 20)) == []


def test_a_fee_hidden_between_ordinary_orders():
    rows = [row(f"{m}-02", "Amazon", 299, "Shopping") for m in FOUR]
    rows += [row(d, "Amazon", a, "Shopping") for d, a in (("2026-05-20", 1450), ("2026-06-11", 320), ("2026-08-03", 5400))]
    (r,) = insights.recurring(rows, date(2026, 8, 10))
    assert r["amount"] == 299 and r["count"] == 4


def test_weekly_and_yearly():
    start = date(2026, 6, 1)
    weekly = [row((start + timedelta(days=7 * i)).isoformat(), "Milk", 420) for i in range(6)]
    yearly = [row(f"202{y}-06-10", "Domain", 899, "Bills & Utilities") for y in (4, 5, 6)]
    assert {r["every"] for r in insights.recurring(weekly + yearly, date(2026, 7, 8))} == {"weekly", "yearly"}


# ---------- summaries and written insights ----------

def test_series_include_empty_days_and_add_up():
    rows = [row("2026-08-30", rupees=10.10), row("2026-09-01", rupees=20.20), row("2026-09-01", rupees=0.70)]
    start, end = date(2026, 8, 30), date(2026, 9, 2)
    assert [(d["key"], d["total"]) for d in insights.daily(rows, start, end)] == \
        [("2026-08-30", 10.1), ("2026-08-31", 0.0), ("2026-09-01", 20.9), ("2026-09-02", 0.0)]
    assert [(w["key"], w["count"]) for w in insights.weekly(rows, start, end)] == [("2026-08-24", 1), ("2026-08-31", 2)]
    assert [(m["key"], m["by_category"]) for m in insights.monthly(rows, start, end)] == \
        [("2026-08", {"Groceries": 10.1}), ("2026-09", {"Groceries": 20.9})]


def test_insights_name_their_purchases_and_numbers():
    rows = month_of("2026-09", 6000, n=4) + [row("2026-09-20", "PVR", 700, "Entertainment")]
    before = month_of("2026-08", 3000, n=4) + [row("2026-08-20", "PVR", 700, "Entertainment")]
    found = {i["kind"]: i for i in insights.write(rows, before, [], "August")}
    assert found["top_category"]["text"].startswith("Groceries took 90% of your spending: ₹6,006 over 4 purchases")
    assert "₹3,000 more on Groceries than in August (₹6,006 against ₹3,006)" in found["category_up"]["text"]
    assert found["frequent_merchant"]["count"] == 4
    assert all(i["transactions"] for i in found.values())


def test_no_insights_from_a_handful_of_purchases():
    assert insights.write([row("2026-09-01")] * 4, [], [], "August") == []


# ---------- endpoint ----------

def add(client, headers, **kw):
    body = {"merchant": "DMart", "amount": 500, "date": "2026-09-05", "category": "Groceries"} | kw
    r = client.post("/api/expenses", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_analytics_endpoint_matches_the_ledger(client, new_user):
    for i, m in enumerate(("2026-06", "2026-07", "2026-08", "2026-09")):
        add(client, new_user, merchant="Netflix", amount=199, category="Entertainment", date=f"{m}-07")
        add(client, new_user, amount=1000.10 + i, date=f"{m}-10")
        add(client, new_user, merchant="Uber", amount=150.25, category="Transport & Fuel", date=f"{m}-11")
    r = client.get("/api/insights/analytics?start=2026-08-01&end=2026-09-30", headers=new_user).json()
    listed = client.get("/api/expenses?start=2026-08-01&end=2026-09-30", headers=new_user).json()
    assert r["summary"]["total"] == listed["sum"] and r["summary"]["count"] == listed["total"] == 6
    for series in ("daily", "weekly", "monthly", "by_category", "by_merchant"):
        assert round(sum(x["total"] for x in r[series]), 2) == listed["sum"], series
    assert r["summary"]["highest"]["amount"] == 1003.1 and r["summary"]["top_category"]["category"] == "Groceries"
    assert r["previous"] == {"start": "2026-06-01", "end": "2026-07-31", "comparable": True, "total": 2699.7, "count": 6}
    # recording began in the middle of the earlier period: no comparison instead of a false jump
    late = client.get("/api/insights/analytics?start=2026-07-15&end=2026-09-30", headers=new_user).json()
    assert late["previous"]["comparable"] is False and late["previous"]["count"] == 0
    assert not [i for i in late["insights"] if i["kind"] in ("category_up", "category_down")]
    netflix = next(x for x in r["recurring"] if x["merchant"] == "Netflix")
    assert netflix["every"] == "monthly" and netflix["next"] == "2026-10-07"


def test_analytics_is_private_and_validates_dates(client, new_user, auth_headers):
    add(client, auth_headers, merchant="Other Person")
    empty = client.get("/api/insights/analytics?start=2026-09-01&end=2026-09-30", headers=new_user).json()
    assert empty["summary"]["count"] == 0 and empty["insights"] == [] and empty["summary"]["highest"] is None
    assert empty["history"]["message"]
    assert client.get("/api/insights/analytics?start=2026-09-02&end=2026-09-01", headers=new_user).status_code == 422
    assert client.get("/api/insights/analytics?start=2020-01-01&end=2026-09-01", headers=new_user).status_code == 422
    assert client.get("/api/insights/analytics").status_code == 401


def test_overview_has_average_recent_and_alerts(client, new_user):
    add(client, new_user, merchant="Croma", amount=1999, category="Shopping", date="2026-09-10")
    add(client, new_user, merchant="Croma", amount=1999, category="Shopping", date="2026-09-10")
    add(client, new_user, amount=100, date="2026-09-12")
    o = client.get("/api/insights/overview?month=2026-09", headers=new_user).json()
    assert o["average"] == 1366 and [r["merchant"] for r in o["recent"]] == ["DMart", "Croma", "Croma"]
    assert [a["type"] for a in o["alerts"]] == ["repeated"] and o["history"]["months"] == 0


def test_month_helpers():
    assert shift_month("2026-01", -1) == "2025-12"
    assert alerts.earlier_months([], "2026-09") == []
