"""B3: adding expenses without a paper bill - SMS, statement CSV, PDF bills, quick add."""
import io

import pytest
from app.services.sms import parse_sms
from tests.sms_fixtures import NOT_TRANSACTIONS, SMS


@pytest.mark.parametrize("text,amount,direction,merchant,day", SMS)
def test_sms_formats(text, amount, direction, merchant, day):
    p = parse_sms(text)
    assert p is not None
    assert (p["amount"], p["direction"], p["merchant"], p["date"]) == (amount, direction, merchant, day)


@pytest.mark.parametrize("text", NOT_TRANSACTIONS)
def test_messages_that_are_not_payments(text):
    assert parse_sms(text) is None


def test_sms_endpoint_returns_drafts_and_saves_nothing(client, new_user):
    text = SMS[0][0] + "\n\n" + SMS[14][0] + "\n\n" + NOT_TRANSACTIONS[0]
    r = client.post("/api/import/sms", json={"text": text}, headers=new_user)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [d["merchant"] for d in body["drafts"]] == ["Chai Point"] and body["ignored"] == {"credits": 1, "other": 1}
    assert body["drafts"][0]["category"]["category"] == "Food & Dining" and body["drafts"][0]["payment_mode"] == "UPI"
    assert client.get("/api/expenses?month=2026-11", headers=new_user).json()["total"] == 0


CSV_HDFC = """Account Statement for XX1234

Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance
05/11/26,UPI-CHAI POINT-CHAIPOINT@HDFCBANK-HDFC0000001-631234567890-PAYMENT,631234567890,05/11/26,250.00,,10000.00
06/11/26,POS 4321XXXXXXXX DECATHLON SPORTS,0001,06/11/26,"1,499.00",,8501.00
07/11/26,NEFT CR-ACME TRADERS SALARY,0002,07/11/26,,25000.00,33501.00
bad row,,,,,,
"""
CSV_DRCR = "Txn Date;Description;Amount;Dr/Cr\n2026-11-08;ZOMATO ORDER;-420.50;DR\n2026-11-09;REFUND AMAZON;300;CR\n"


def _preview(client, h, text, **data):
    return client.post("/api/import/csv", files={"file": ("s.csv", text.encode(), "text/csv")}, data=data, headers=h)


def test_csv_preview_finds_columns_and_skips_income(client, new_user):
    b = _preview(client, new_user, CSV_HDFC).json()
    assert b["mapping"] == {"date": 0, "description": 1, "debit": 4, "credit": 5, "amount": None, "type": None}
    assert [(r["date"], r["merchant"], r["amount"]) for r in b["rows"]] == [
        ("2026-11-05", "Chai Point", 250.0), ("2026-11-06", "Decathlon Sports", 1499.0)]
    assert b["skipped"] == {"credits": 1, "unreadable": 1}
    b = _preview(client, new_user, CSV_DRCR).json()
    assert [(r["merchant"], r["amount"]) for r in b["rows"]] == [("Zomato Order", 420.5)] and b["skipped"]["credits"] == 1


def test_csv_mapping_can_be_corrected(client, new_user):
    text = "A,B,C\n01/11/2026,Kirana,55\n"
    assert _preview(client, new_user, text).json()["rows"] == []
    b = _preview(client, new_user, text, mapping='{"date": 0, "description": 1, "amount": 2}').json()
    assert b["rows"][0]["merchant"] == "Kirana" and b["rows"][0]["amount"] == 55


def test_duplicates_are_marked_and_bulk_save(client, new_user):
    client.post("/api/expenses", json={"merchant": "Chai Point", "amount": 250, "date": "2026-11-05"}, headers=new_user)
    rows = _preview(client, new_user, CSV_HDFC).json()["rows"]
    assert [bool(r["duplicate"]) for r in rows] == [True, False] and "Chai Point" in rows[0]["duplicate"]["merchant"]
    keep = [{"merchant": r["merchant"], "amount": r["amount"], "date": r["date"], "category": "Shopping"} for r in rows[1:]]
    r = client.post("/api/expenses/bulk", json={"expenses": keep, "source": "csv"}, headers=new_user)
    assert r.status_code == 201 and r.json()["saved"] == 1
    assert all(r["duplicate"] for r in _preview(client, new_user, CSV_HDFC).json()["rows"])  # importing again adds nothing new


def test_bulk_is_all_or_nothing(client, new_user):
    good = {"merchant": "A", "amount": 1, "date": "2026-11-05"}
    r = client.post("/api/expenses/bulk", json={"expenses": [good, good | {"amount": -5}], "source": "csv"}, headers=new_user)
    assert r.status_code == 422
    assert client.get("/api/expenses?month=2026-11", headers=new_user).json()["total"] == 0


def test_quick_add_suggestions(client, new_user):
    for d, m, a in (("2026-11-01", "Chai Point", 40), ("2026-11-02", "Chai Point", 60), ("2026-11-03", "Uber", 200)):
        client.post("/api/expenses", json={"merchant": m, "amount": a, "date": d, "category": "Food & Dining"}, headers=new_user)
    rows = client.get("/api/expenses/recent-merchants", headers=new_user).json()
    assert [r["merchant"] for r in rows] == ["Chai Point", "Uber"]  # most used first
    assert rows[0]["category"] == "Food & Dining" and rows[0]["last_amount"] == 60


# ---------- PDF ----------

def _pdf(lines: list[str]) -> bytes:
    """A minimal one-page text PDF."""
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    stream = ("BT /F1 12 Tf 50 780 Td 16 TL " + " ".join(f"({ln}) Tj T*" for ln in esc) + " ET").encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref


BILL = ["Swiggy", "Tax Invoice", "Invoice No: 12345", "Date: 05/11/2026", "Chicken Biryani 1 250.00 250.00",
        "Delivery charge 30.00", "Sub Total 280.00", "CGST 7.00", "SGST 7.00", "Grand Total 294.00", "Paid via UPI"]


def _scan(client, h, data, name="bill.pdf", ctype="application/pdf"):
    return client.post("/api/receipts/scan", files={"file": (name, data, ctype)}, headers=h)


def test_text_pdf_is_read_without_ocr(client, new_user):
    r = _scan(client, new_user, _pdf(BILL))
    assert r.status_code == 201, r.text
    b = r.json()
    f = b["fields"]
    got = [f[k]["value"] for k in ("merchant", "total", "date", "tax")]
    assert got == ["Swiggy", 294.0, "2026-11-05", 14.0]
    assert b["ocr"]["variant"] == "pdf text" and b["source_type"] == "pdf"
    assert client.get(f"/api/receipts/{b['receipt_id']}/image", headers=new_user).headers["content-type"] == "image/jpeg"


def test_scanned_pdf_goes_through_ocr(client, new_user):
    from ml.receipts_synth import generate
    from PIL import Image
    img, truth = generate(1, seed=9)[0]
    buf = io.BytesIO()
    Image.open(io.BytesIO(img)).save(buf, "PDF", resolution=110)
    b = _scan(client, new_user, buf.getvalue()).json()
    assert b["fields"]["total"]["value"] == truth.total and b["ocr"]["variant"] in ("gray", "binary")


@pytest.mark.parametrize("data", [b"%PDF-1.4 broken", b"%PDF-"])
def test_broken_pdf(client, new_user, data):
    assert _scan(client, new_user, data).status_code == 422
