"""Duplicate warnings, the shared list/export filters, CSV and Excel."""
import csv
import io

import openpyxl
from ml.receipts_synth import generate

BASE = {"merchant": "DMart", "amount": 512.5, "date": "2026-11-05", "category": "Groceries"}


def save(client, headers, code=201, **kw):
    r = client.post("/api/expenses", json=BASE | kw, headers=headers)
    assert r.status_code == code, r.text
    return r.json()


def scan(client, headers, image):
    r = client.post("/api/receipts/scan", files={"file": ("a.jpg", image, "image/jpeg")}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- duplicates ----------

def test_the_user_is_asked_before_a_probable_duplicate_is_saved(client, new_user):
    first = save(client, new_user, check_duplicates=True)
    again = save(client, new_user, 409, merchant="D Mart", date="2026-11-06", check_duplicates=True)
    assert again["code"] == "possible_duplicate" and again["duplicates"][0]["id"] == first["id"]
    assert again["duplicates"][0]["reason"] == "similar"
    assert client.get("/api/expenses?all_time=1", headers=new_user).json()["total"] == 1
    save(client, new_user, merchant="D Mart", date="2026-11-06")  # "save anyway"
    assert client.get("/api/expenses", headers=new_user).json()["total"] == 2


def test_different_purchases_are_not_duplicates(client, new_user):
    save(client, new_user)
    save(client, new_user, amount=512.6, check_duplicates=True)
    save(client, new_user, date="2026-11-08", check_duplicates=True)
    save(client, new_user, merchant="Apollo Pharmacy", check_duplicates=True)


def test_other_people_do_not_count(client, new_user, auth_headers):
    save(client, auth_headers, merchant="Unique Bakery", amount=77.7)
    save(client, new_user, merchant="Unique Bakery", amount=77.7, check_duplicates=True)


def test_an_imported_row_matches_on_the_same_day_whatever_its_name(client, new_user):
    save(client, new_user, merchant="POS 4411 AVENUE", source="csv")
    assert save(client, new_user, 409, check_duplicates=True)["duplicates"][0]["reason"] == "similar"


def test_same_bill_number_on_another_day(client, new_user):
    save(client, new_user, details={"bill_no": "INV-00771"})
    r = save(client, new_user, 409, date="2026-11-20", details={"bill_no": "inv 00771"}, check_duplicates=True)
    assert r["duplicates"][0]["reason"] == "same_bill"


def test_scanning_the_same_photo_twice_is_noticed(client, new_user):
    image = generate(1, seed=31)[0][0]
    a = scan(client, new_user, image)
    assert a["duplicates"] == []
    f = a["fields"]
    body = {"merchant": f["merchant"]["value"], "amount": f["total"]["value"], "date": f["date"]["value"],
            "category": "Groceries", "receipt_id": a["receipt_id"], "details": {k: d["value"] for k, d in a["details"].items()}}
    saved = client.post("/api/expenses", json=body, headers=new_user).json()
    assert saved["details"]["bill_no"] == a["details"]["bill_no"]["value"] and saved["details"]["subtotal"] > 0
    b = scan(client, new_user, image)
    assert b["duplicates"][0] | {"message": ""} == {"id": saved["id"], "merchant": saved["merchant"], "amount": saved["amount"],
                                                     "date": saved["date"], "reason": "same_file", "message": ""}


def test_one_photo_cannot_belong_to_two_expenses(client, new_user):
    rid = scan(client, new_user, generate(1, seed=32)[0][0])["receipt_id"]
    first = save(client, new_user, receipt_id=rid)
    save(client, new_user, 409, receipt_id=rid, amount=1)
    assert client.get(f"/api/receipts/{first['receipt_id']}/image", headers=new_user).status_code == 200


def test_duplicate_check_endpoint(client, new_user):
    save(client, new_user)
    r = client.post("/api/expenses/duplicates", json={"merchant": "DMart", "amount": 512.5, "date": "2026-11-05"},
                    headers=new_user)
    assert len(r.json()["duplicates"]) == 1


# ---------- details ----------

def test_details_are_stored_in_paise_and_can_be_changed(client, new_user):
    from app.db import get_settings
    from pymongo import MongoClient
    e = save(client, new_user, details={"gstin": "29AAGCB7383J1Z4", "cgst": 7.36, "sgst": 7.36, "phone": "",
                                        "address": "  T Nagar,  Chennai "})
    assert e["details"] == {"gstin": "29AAGCB7383J1Z4", "cgst": 7.36, "sgst": 7.36, "address": "T Nagar, Chennai"}
    s = get_settings()
    stored = MongoClient(s.mongo_uri)[s.mongo_db].expenses.find_one({"details.gstin": "29AAGCB7383J1Z4"})
    assert stored["details"]["cgst_paise"] == 736
    e = client.patch(f"/api/expenses/{e['id']}", json={"details": {"bill_no": "9"}}, headers=new_user).json()
    assert e["details"] == {"bill_no": "9"}
    assert client.patch(f"/api/expenses/{e['id']}", json={"notes": "x"}, headers=new_user).json()["details"] == {"bill_no": "9"}
    save(client, new_user, 422, details={"time": "27:99"})
    save(client, new_user, 422, details={"cgst": -1})


# ---------- filters and exports ----------

def seed(client, headers):
    save(client, headers, date="2026-09-30", tax=24.4,
         items=[{"name": "Rice", "qty": 2, "price": 200}, {"name": "=1+1", "qty": 0, "price": 5}],
         details={"bill_no": "77"})
    save(client, headers, date="2026-10-01", merchant="=HYPERLINK(1)", amount=100000.5, category="Shopping")
    save(client, headers, date="2026-10-15", merchant="d mart")
    save(client, headers, date="2026-10-31", merchant="Uber", amount=99.9, category="Transport & Fuel")


def test_date_range_and_merchant_filters(client, new_user):
    seed(client, new_user)
    get = lambda q: [e["date"] for e in client.get(f"/api/expenses?{q}", headers=new_user).json()["items"]]  # noqa: E731
    assert get("start=2026-09-30&end=2026-10-15") == ["2026-10-15", "2026-10-01", "2026-09-30"]
    assert get("month=2026-10&start=2026-10-10") == ["2026-10-31", "2026-10-15"]
    assert get("month=2026-10&start=2026-01-01") == ["2026-10-31", "2026-10-15", "2026-10-01"]
    assert get("merchant=D-Mart") == ["2026-10-15"] and get("merchant=DMart") == ["2026-09-30"]
    assert get("end=2026-09-30&category=Groceries") == ["2026-09-30"]
    assert client.get("/api/expenses?start=2026-10-02&end=2026-10-01", headers=new_user).status_code == 422
    names = client.get("/api/expenses/merchants", headers=new_user).json()
    assert {m["merchant"] for m in names} == {"DMart", "d mart", "Uber", "=HYPERLINK(1)"}


def test_csv_uses_the_same_filters(client, new_user):
    seed(client, new_user)
    r = client.get("/api/expenses/export?start=2026-10-01&end=2026-10-20", headers=new_user)
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert [x["Merchant"] for x in rows] == ["'=HYPERLINK(1)", "d mart"]
    every = client.get("/api/expenses/export?all_time=true", headers=new_user).content.decode("utf-8-sig")
    assert len(list(csv.reader(io.StringIO(every)))) == 5


def test_excel_matches_the_app(client, new_user):
    seed(client, new_user)
    r = client.get("/api/expenses/export?format=xlsx&start=2026-09-01&end=2026-10-31", headers=new_user)
    assert r.status_code == 200 and "spendlens-expenses.xlsx" in r.headers["content-disposition"]
    book = openpyxl.load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == ["Summary", "Expenses", "Items"]
    listed = client.get("/api/expenses?start=2026-09-01&end=2026-10-31", headers=new_user).json()
    summary = {row[0].value: row[1].value for row in book["Summary"].iter_rows()}
    assert summary["Total spent"] == listed["sum"] and summary["Number of expenses"] == 4
    assert summary["Groceries"] == 1025 and summary["Oct 2026"] == 100612.9 and summary["Tax on bills"] == 24.4
    rows = list(book["Expenses"].iter_rows(values_only=True))
    assert len(rows) == 6 and round(sum(x[3] for x in rows[1:5]), 2) == listed["sum"] and rows[5][3] == "=SUM(D2:D5)"
    bad = book["Expenses"]["B3"]
    assert bad.value == "=HYPERLINK(1)" and bad.data_type == "s"  # text, not a formula
    items = list(book["Items"].iter_rows(values_only=True))
    assert items[1][2:] == ("Rice", 2, 100, 200) and items[2][4] is None


def test_an_empty_export_still_opens(client, new_user):
    r = client.get("/api/expenses/export?format=xlsx&month=2020-01", headers=new_user)
    assert openpyxl.load_workbook(io.BytesIO(r.content))["Summary"]["B4"].value == 0
