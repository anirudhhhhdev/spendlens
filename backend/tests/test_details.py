"""Bill details (parser 1.5): GSTIN, address, phone, bill number, time, tax split, discount, and the totals fixes."""
import random

import pytest
from app.pipeline.details import extract_details, gstin_check_char, repair_gstin
from app.pipeline.ocr import OcrLine
from app.pipeline.receipt import parse_lines
from ml.receipts_synth import SHOPS, make_detailed_receipt


def L(*texts):
    return [OcrLine(t, 92.0) for t in texts]


def values(*texts):
    return {k: d["value"] for k, d in extract_details(L(*texts)).items() if d["value"] is not None}


BILL = ("SARAVANA BHAVAN", "T NAGAR, CHENNAI 600017", "GSTIN: 29AAGCB7383J1Z4", "Ph: 044-28342020",
        "Bill No: A/1042   Date: 05/11/2026", "Time: 20:41  Cashier: RAVI", "Item Qty Rate Amount", "MASALA DOSA 2 110.00 220.00",
        "FILTER COFFEE 2 45.00 90.00", "Sub Total 310.00", "Discount 10% 31.00", "Service Charge 15.50", "CGST @2.5% 7.36",
        "SGST @2.5% 7.36", "Round Off -0.22", "GRAND TOTAL Rs.309.00", "Paid via UPI")


def test_all_details_of_an_indian_bill():
    out = parse_lines(L(*BILL))
    d = {k: v["value"] for k, v in out["details"].items()}
    assert d == {
        "address": "T NAGAR, CHENNAI 600017", "gstin": "29AAGCB7383J1Z4", "phone": "044-28342020", "bill_no": "A/1042",
        "time": "20:41", "currency": "INR", "subtotal": 310.0, "cgst": 7.36, "sgst": 7.36, "igst": None, "other_tax": None,
        "service_charge": 15.5, "discount": 31.0, "round_off": -0.22}
    assert out["fields"]["total"]["value"] == 309.0 and out["fields"]["total"]["confidence"] >= 0.9
    arithmetic = next(c for c in out["checks"] if c["id"] == "total_arithmetic")
    assert arithmetic["status"] == "pass" and "discount ₹31.00" in arithmetic["message"]
    assert [(i["qty"], i["unit_price"], i["price"]) for i in out["items"]] == [(2, 110.0, 220.0), (2, 45.0, 90.0)]


def test_nothing_is_invented_when_nothing_is_printed():
    assert values("CORNER SHOP", "TOTAL 40.00") == {}
    assert values("Discount 0.00", "$ 5", "thank you") == {}


def test_gstin_check_character_and_repair():
    assert gstin_check_char("29AAGCB7383J1Z") == "4" and gstin_check_char("27AAPFU0939F1Z") == "V"  # published examples
    assert repair_gstin("O7AAGCB7383J1Z4")[:2] == "07"   # letter O in the state code
    assert repair_gstin("29AAGCB73B3J1Z4") == "29AAGCB7383J1Z4"  # B for 8 where a digit belongs
    assert repair_gstin("99999") is None and repair_gstin("55AAGCB7383J1Z4") is None  # no such state
    good = extract_details(L("GSTIN 29 AAGCB 7383J1Z4"))["gstin"]
    bad = extract_details(L("GSTIN: 29AAGCB7384J1Z4"))["gstin"]
    assert good["value"] == "29AAGCB7383J1Z4" and good["confidence"] > 0.9
    assert bad["confidence"] < 0.6  # fails its check character: shown as unsure


def test_the_customers_own_details_are_not_taken():
    d = values("DMART", "Customer Mobile: 9876543210", "Buyer GSTIN: 29AAGCB7383J1Z4", "TOTAL 100.00")
    assert "phone" not in d and "gstin" not in d


@pytest.mark.parametrize("text,want", [
    ("Time: 08:05", "08:05"), ("05/11/2026 6:30 PM", "18:30"), ("05-11-26 23:59:10", "23:59"), ("12:10 AM", "00:10"),
    ("Order Time : 18:07:35 Date :11/04/18", "18:07"), ("Ratio 3:20", None), ("Rate 10.50", None), ("Time: 25:10", None)])
def test_times(text, want):
    assert extract_details(L(text))["time"]["value"] == want


@pytest.mark.parametrize("text,want", [
    ("Bill No: 1234", "1234"), ("Invoice # : OR18031002160274", "OR18031002160274"), ("INV NO. gst/22-23/0091", "GST/22-23/0091"),
    ("Receipt No : R000012", "R000012"), ("Bill No: CASH", None)])
def test_bill_numbers(text, want):
    assert extract_details(L(text))["bill_no"]["value"] == want


def test_a_foreign_bill_is_pointed_out():
    out = parse_lines(L("POPULAR BOOK CO", "PEN RM 4.00", "TOTAL RM 4.00"))
    assert out["details"]["currency"]["value"] == "MYR"
    assert any(c["id"] == "currency" and "MYR" in c["message"] for c in out["checks"])


def test_unequal_cgst_and_sgst_are_pointed_out():
    out = parse_lines(L("DMART", "Sub Total 200.00", "CGST 5.00", "SGST 6.00", "TOTAL 210.00"))
    assert any(c["id"] == "gst_split" for c in out["checks"])


def test_igst_bill():
    d = values("CROMA", "Sub Total 1,25,000.50", "IGST @18% 22,500.09", "TOTAL 1,47,500.59")
    assert d["igst"] == 22500.09 and d["subtotal"] == 125000.5 and "cgst" not in d


# ---------- totals (found on real receipts, SROIE train split) ----------

def test_gst_summary_row_is_not_the_total():
    out = parse_lines(L("AEON", "Total Sales (Excluding GST) 140.00", "Total GST 8.40", "Total Sales (Inclusive of GST) 148.40",
                        "GST Summary Amount Tax", "Total 140.00 8.40"))
    assert out["fields"]["total"]["value"] == 148.4


def test_tax_included_in_the_total_is_not_the_total():
    out = parse_lines(L("MCDONALD'S", "TakeOut Total (incl GST) 8.50", "TOTAL INCLUDES 6% GST 0.48"))
    assert out["fields"]["total"]["value"] == 8.5


def test_two_different_totals_are_flagged_unless_the_sum_settles_it():
    unclear = parse_lines(L("SHOP", "Total Sales Amount 33.00", "TOTAL 45.00"))
    assert any(c["id"] == "total_ambiguous" and "₹45.00" in c["message"] for c in unclear["checks"])
    clear = parse_lines(L("SHOP", "Sub Total 45.00", "Total Sales Amount 33.00", "GRAND TOTAL 45.00"))
    assert not any(c["id"] == "total_ambiguous" for c in clear["checks"])


def test_earlier_parser_versions_still_behave_as_measured():
    lines = L("AEON", "Total Sales (Inclusive of GST) 148.40", "Total 140.00 8.40", "Discount 5.00")
    old = parse_lines(lines, version="1.4")
    assert old["parser_version"] == "1.4" and not any(c["id"] == "total_ambiguous" for c in old["checks"])


def test_generated_bills_read_back_exactly_without_ocr_noise():
    rng = random.Random(5)
    for shop in SHOPS:
        lines, truth, want = make_detailed_receipt(rng, shop)
        out = parse_lines(L(*[t for _, t in lines if t.strip()]))
        got = {k: v["value"] for k, v in out["details"].items()}
        assert {k: got[k] for k in want} == want
        assert out["fields"]["total"]["value"] == truth.total
