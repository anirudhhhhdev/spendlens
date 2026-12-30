"""CSV and Excel exports of the same rows and numbers the app shows."""
from __future__ import annotations

import csv
import io
from datetime import date

from ..money import items_to_api, paise_of, to_rupees
from . import insights
from .ledger import Row

HEADER = ["Date", "Merchant", "Category", "Amount (INR)", "Tax (INR)", "Payment mode", "Items", "Notes", "Source",
          "Bill number", "Shop GSTIN"]
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value) -> str:
    """Spreadsheet apps run a cell that starts with = + - @ (or a tab / carriage return before one) as a
    formula. Merchant names can come from OCR of someone else's receipt, so a leading ' makes Excel and
    Sheets show the text instead of running it (B9, OWASP "CSV injection")."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def _detail(e: dict, key: str) -> str:
    return (e.get("details") or {}).get(key) or ""


async def csv_rows(cursor):
    buf = io.StringIO()
    w = csv.writer(buf)
    buf.write("﻿")  # BOM so Excel on Windows opens UTF-8 (₹, names) correctly
    w.writerow(HEADER)
    async for e in cursor:
        w.writerow([e["date"].date().isoformat(), csv_safe(e["merchant"]), csv_safe(e["category"]),
                    f"{to_rupees(paise_of(e, 'amount')):.2f}", f"{to_rupees(paise_of(e, 'tax')):.2f}",
                    csv_safe(e.get("payment_mode", "")),
                    csv_safe("; ".join(f"{i['name']} x{i['qty']:g}" for i in e.get("items", []))),
                    csv_safe(e.get("notes", "")), csv_safe(e.get("source", "")),
                    csv_safe(_detail(e, "bill_no")), csv_safe(_detail(e, "gstin"))])
        yield buf.getvalue()
        buf.seek(0); buf.truncate()
    yield buf.getvalue()


def workbook(expenses: list[dict], title: str) -> bytes:
    """Three sheets: Summary, Expenses, Items. Text goes in with write_string, so it can never run as a formula."""
    import xlsxwriter
    rows = [Row(str(e["_id"]), e["date"].date(), e["merchant"], e["merchant_key"], e["category"], paise_of(e, "amount"))
            for e in expenses]
    out = io.BytesIO()
    book = xlsxwriter.Workbook(out, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    head = book.add_format({"bold": True, "bottom": 1})
    big = book.add_format({"bold": True, "font_size": 14})
    bold = book.add_format({"bold": True})
    money = book.add_format({"num_format": '[>=10000000]"₹"##\\,##\\,##\\,##0.00;[>=100000]"₹"##\\,##\\,##0.00;"₹"##,##0.00'})
    day = book.add_format({"num_format": "dd mmm yyyy", "align": "left"})

    s = book.add_worksheet("Summary")
    s.set_column(0, 0, 30); s.set_column(1, 3, 16)
    s.write_string(0, 0, "SpendLens summary", big)
    s.write_string(1, 0, title)
    line = 3
    first, last = (min(r.day for r in rows), max(r.day for r in rows)) if rows else (date.today(), date.today())
    info = insights.summary(rows, first, last)
    tax = to_rupees(sum(paise_of(e, "tax") for e in expenses))
    for label, value, fmt in (("Total spent", info["total"], money), ("Number of expenses", info["count"], None),
                              ("Average expense", info["average"], money), ("Tax on bills", tax, money)):
        s.write_string(line, 0, label)
        s.write_number(line, 1, value, fmt)
        line += 1
    if info["highest"]:
        s.write_string(line, 0, "Largest expense")
        s.write_number(line, 1, info["highest"]["amount"], money)
        s.write_string(line, 2, info["highest"]["merchant"])
        line += 1

    def table(columns: list[str], data: list[list]) -> None:
        nonlocal line
        line += 1
        for c, name in enumerate(columns):
            s.write_string(line, c, name, head)
        for r in data:
            line += 1
            for c, v in enumerate(r):
                if isinstance(v, str):
                    s.write_string(line, c, v)
                else:
                    s.write_number(line, c, v, money if isinstance(v, float) else None)
        line += 1

    table(["Category", "Total", "Expenses"], [[c["category"], c["total"], c["count"]] for c in insights.by_category(rows, [])])
    table(["Month", "Total", "Expenses"], [[f"{date.fromisoformat(m['key'] + '-01'):%b %Y}", m["total"], m["count"]]
                                          for m in insights.monthly(rows, first, last)] if rows else [])
    table(["Merchant", "Total", "Expenses", "Average"],
          [[m["merchant"], m["total"], m["count"], m["average"]] for m in insights.by_merchant(rows, 25)])

    x = book.add_worksheet("Expenses")
    x.freeze_panes(1, 0)
    for c, (name, width) in enumerate(zip([h for h in HEADER if h != "Items"], (13, 28, 18, 14, 12, 14, 30, 10, 18, 20))):
        x.write_string(0, c, name, head)
        x.set_column(c, c, width)
    i = book.add_worksheet("Items")
    i.freeze_panes(1, 0)
    for c, (name, width) in enumerate(zip(["Date", "Merchant", "Item", "Quantity", "Unit price (INR)", "Amount (INR)"],
                                          (13, 28, 30, 10, 16, 14))):
        i.write_string(0, c, name, head)
        i.set_column(c, c, width)
    n_item = 0
    for n, e in enumerate(expenses, 1):
        x.write_datetime(n, 0, e["date"].replace(tzinfo=None), day)
        x.write_string(n, 1, e["merchant"])
        x.write_string(n, 2, e["category"])
        x.write_number(n, 3, to_rupees(paise_of(e, "amount")), money)
        x.write_number(n, 4, to_rupees(paise_of(e, "tax")), money)
        for c, v in enumerate((e.get("payment_mode", ""), e.get("notes", ""), e.get("source", ""), _detail(e, "bill_no"),
                               _detail(e, "gstin")), 5):
            x.write_string(n, c, v or "")
        for it in items_to_api(e.get("items")):
            n_item += 1
            i.write_datetime(n_item, 0, e["date"].replace(tzinfo=None), day)
            i.write_string(n_item, 1, e["merchant"])
            i.write_string(n_item, 2, it["name"])
            i.write_number(n_item, 3, it["qty"])
            if it["unit_price"] is not None:
                i.write_number(n_item, 4, it["unit_price"], money)
            i.write_number(n_item, 5, it["price"], money)
    if expenses:
        x.write_string(len(expenses) + 1, 2, "Total", bold)
        x.write_formula(len(expenses) + 1, 3, f"=SUM(D2:D{len(expenses) + 1})", money, info["total"])
        x.autofilter(0, 0, len(expenses), 9)
    book.close()
    return out.getvalue()
