"""B9: spreadsheet formula injection in the CSV export."""
import csv
import io

import pytest


def _expense(client, headers, **kw):
    body = {"merchant": "Chai Point", "amount": 40, "date": "2026-11-02"} | kw
    return client.post("/api/expenses", json=body, headers=headers)


# ---------- B9 ----------

@pytest.mark.parametrize("payload", ['=HYPERLINK("http://evil","x")', "+1+1", "-2+3", "@SUM(A1)", "\t=1", "\r=1"])
def test_csv_export_neutralises_formulas(client, new_user, payload):
    assert _expense(client, new_user, merchant=payload, notes=payload, date="2026-11-02").status_code == 201
    text = client.get("/api/expenses/export?month=2026-11", headers=new_user).text.lstrip("\ufeff")
    row = list(csv.reader(io.StringIO(text)))[1]
    merchant, notes = row[1], row[7]
    for cell in (merchant, notes):
        assert cell.startswith("'"), cell
        assert cell[1:] == payload.strip() or cell[1:] == payload


def test_csv_export_keeps_normal_text(client, new_user):
    _expense(client, new_user, merchant="Haldiram's", notes="lunch - office", date="2026-11-03")
    text = client.get("/api/expenses/export?month=2026-11", headers=new_user).text.lstrip("\ufeff")
    row = list(csv.reader(io.StringIO(text)))[1]
    assert row[1] == "Haldiram's" and row[7] == "lunch - office" and row[3] == "40.00"


