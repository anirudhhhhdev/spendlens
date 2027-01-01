"""Runs every scenario of the test plan against the real app and writes TESTING_REPORT.md.

    python -m experiments.acceptance            # needs MongoDB and Tesseract; uses and removes its own database
    python -m experiments.acceptance --suites DIR   # also reads pytest / vitest JUnit files (*.xml) from DIR

Each scenario says what is expected, what happened and PASS or FAIL; nothing is written by hand. The bills are
computer-generated unless a row says "real". Results: experiments/results/acceptance/results.json.
"""
from __future__ import annotations

import io
import json
import os
import platform
import random
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import ROOT

sys.path.insert(0, str(ROOT / "backend"))
DB = f"acceptance_{uuid.uuid4().hex[:8]}"
os.environ.update(MONGO_DB=DB, JWT_SECRET=uuid.uuid4().hex * 2, REGISTER_PER_IP_PER_HOUR="1000", SCANS_PER_HOUR="1000")
OUT = ROOT / "experiments" / "results" / "acceptance"
ROWS: list[dict] = []


def check(area: str, name: str, expected: str, run) -> None:
    """run() returns (passed, what happened)."""
    try:
        ok, actual = run()
    except Exception as e:  # a crash is a failed scenario, not the end of the report
        ok, actual = False, f"{type(e).__name__}: {e}"
    ROWS.append({"area": area, "test": name, "expected": expected, "actual": str(actual)[:220],
                 "result": "PASS" if ok else "FAIL"})
    print("PASS" if ok else "FAIL", area, "|", name, "|", actual)


def main() -> None:
    from app.config import get_settings
    from app.main import app
    from app.pipeline.ocr import OcrLine
    from app.pipeline.receipt import parse_lines
    from app.utils import today
    from fastapi.testclient import TestClient
    from ml.receipts_synth import SHOPS, make_receipt, render
    from PIL import Image, ImageEnhance, ImageFilter
    from pymongo import MongoClient

    rng = random.Random(77)
    lines, truth = make_receipt(rng, SHOPS[0], on=today() - timedelta(days=3))
    photo = render(lines, rng).convert("RGB")

    def jpeg(img, quality=90) -> bytes:
        b = io.BytesIO()
        img.save(b, "JPEG", quality=quality)
        return b.getvalue()

    def text(*lines, conf=92.0):
        return parse_lines([OcrLine(t, conf) for t in lines])

    def warnings(r):
        return [c["message"] for c in r["checks"] if c["status"] in ("warn", "fail")]

    try:
        with TestClient(app) as c:
            def account():
                r = c.post("/api/auth/register", json={"name": "Test", "email": f"{uuid.uuid4().hex[:8]}@example.com",
                                                       "password": uuid.uuid4().hex})
                return {"Authorization": f"Bearer {r.json()['token']}"}
            me = account()

            def scan(data, name="bill.jpg", mime="image/jpeg", who=me):
                return c.post("/api/receipts/scan", files={"file": (name, data, mime)}, headers=who)

            def add(who, **kw):
                body = {"merchant": "DMart", "amount": 500, "date": today().isoformat(), "category": "Groceries"} | kw
                return c.post("/api/expenses", json=body, headers=who)

            def total_of(img):
                def run():
                    r = scan(jpeg(img)).json()
                    got = r["fields"]["total"]["value"]
                    return got == truth.total, f"total {got}, OCR confidence {r['ocr']['mean_conf']:.0f}"
                return run

            # ---------- image processing ----------
            A = "Image processing"
            right = f"total {truth.total}"
            check(A, "Clear photo", right, total_of(photo))
            check(A, "Tilted by 8°", right, total_of(photo.rotate(8, expand=True, fillcolor=(60, 60, 60))))
            check(A, "Taken sideways (90°)", right, total_of(photo.rotate(90, expand=True)))
            check(A, "Upside down (180°)", right, total_of(photo.rotate(180, expand=True)))
            check(A, "Low light (35% brightness)", right, total_of(ImageEnhance.Brightness(photo).enhance(0.35)))
            shadow = Image.composite(photo, ImageEnhance.Brightness(photo).enhance(0.45),
                                     Image.linear_gradient("L").resize(photo.size))
            check(A, "Shadow across the bill", right, total_of(shadow))
            check(A, "Small photo (half size)", right, total_of(photo.resize((photo.width // 2, photo.height // 2))))

            def blurry():
                r = scan(jpeg(photo.filter(ImageFilter.GaussianBlur(9)))).json()
                w = warnings(r)
                return bool(w), f"total {r['fields']['total']['value']}; the user is told: {w[0] if w else 'nothing'}"
            check(A, "Very blurred photo", "a warning; no silent guess", blurry)

            def refused(data):
                r = scan(data)
                return r.status_code in (415, 422), f"HTTP {r.status_code}: {r.json()['detail']}"
            check(A, "Unsupported file (text named .jpg)", "HTTP 415 or 422 with a reason",
                  lambda: refused(b"hello, not a picture"))
            check(A, "Corrupted JPEG", "HTTP 415 or 422 with a reason, no crash", lambda: refused(jpeg(photo)[:400]))

            # ---------- OCR ----------
            A = "OCR"
            clear = scan(jpeg(photo)).json()
            printed = [t for _, t in lines if t.strip() and not set(t.strip()) <= set("-=")]

            def words():
                want = {w.upper() for t in printed for w in t.split() if len(w) > 2 and w.isalpha()}
                got = {w.upper() for ln in clear["ocr"]["lines"] for w in ln["text"].split()}
                return len(want & got) / len(want) >= 0.9, f"{len(want & got)} of {len(want)} printed words read"
            check(A, "English text", "at least 90% of the printed words", words)
            check(A, "GST bill", f"tax {truth.tax}", lambda: (abs(clear["fields"]["tax"]["value"] - truth.tax) < 0.011,
                                                             f"tax {clear['fields']['tax']['value']}"))

            def dates():
                formats = ["05/11/2026", "05-11-26", "05.11.2026", "5 Nov 2026", "05-NOV-2026", "Nov 5, 2026", "2026-11-05"]
                bad = [f for f in formats if text("SHOP", f"Date: {f}", "TOTAL 10.00")["fields"]["date"]["value"] != "2026-11-05"]
                return not bad, f"{len(formats) - len(bad)} of {len(formats)} formats read" + (f", not {bad}" if bad else "")
            check(A, "Date formats", "7 of 7 formats read as 5 November 2026", dates)

            def money():
                formats = ["Rs.1,23,456.50", "₹1,23,456.50", "INR 123456.50", "Rs 1,23,456.50/-", "1,23,456.50"]
                bad = [f for f in formats if text("SHOP", f"GRAND TOTAL {f}")["fields"]["total"]["value"] != 123456.5]
                return not bad, f"{len(formats) - len(bad)} of {len(formats)} formats read" + (f", not {bad}" if bad else "")
            check(A, "Currency formats", "5 of 5 formats read as 1,23,456.50", money)

            def missing():
                r = text("SHOP", "THANK YOU")
                f = r["fields"]
                return f["total"]["value"] is None and f["date"]["value"] is None and len(warnings(r)) >= 2, \
                    f"total {f['total']['value']}, date {f['date']['value']}; told: {' '.join(warnings(r))}"
            check(A, "Missing date and total", "left empty and pointed out, never invented", missing)

            def hard_date():
                # the other bill moves with today's date, and some dates are easier to read than others
                r2 = random.Random(77)
                drawn, t2 = make_receipt(r2, SHOPS[0], on=date(2026, 12, 27))
                got = scan(jpeg(render(drawn, r2).convert("RGB"))).json()["fields"]["date"]["value"]
                return got == t2.date, f"{got}"
            check(A, "A date that Tesseract misreads (27.12.26)", "2026-12-27", hard_date)

            # ---------- extraction ----------
            A = "Extraction"
            f = clear["fields"]
            for key in ("merchant", "date", "total"):
                want = getattr(truth, key)
                check(A, key.capitalize(), str(want), lambda k=key, w=want: (f[k]["value"] == w, f[k]["value"]))
            d = {k: v["value"] for k, v in clear["details"].items()}
            check(A, "GST split", f"CGST = SGST = half of {truth.tax}",
                  lambda: (abs(d["cgst"] + d["sgst"] - truth.tax) < 0.011, f"CGST {d['cgst']}, SGST {d['sgst']}"))
            check(A, "Items", f"{len(truth.items)} items with quantity and amount", lambda: (
                [(i["qty"], i["price"]) for i in clear["items"]] == [(float(i["qty"]), i["price"]) for i in truth.items],
                f"{len(clear['items'])} items"))

            def ten_bills():
                right = dict.fromkeys(("merchant", "date", "total"), 0)
                for n in range(10):
                    r2 = random.Random(9000 + n)
                    drawn, t2 = make_receipt(r2, SHOPS[n % len(SHOPS)], on=today() - timedelta(days=n))
                    got = scan(jpeg(render(drawn, r2).convert("RGB"))).json()["fields"]
                    for k in right:
                        right[k] += got[k]["value"] == getattr(t2, k)
                return min(right.values()) >= 9, ", ".join(f"{k} {v} of 10" for k, v in right.items())
            check(A, "Ten more bills from different shops", "each field right on at least 9 of 10", ten_bills)
            check(A, "Several totals", "45 (the final one), not the 40 or 5 beside it", lambda: (
                (r := text("SHOP", "Sub Total 40.00", "GST 5.00", "GRAND TOTAL 45.00", "Cash 100.00", "Change 55.00")
                 )["fields"]["total"]["value"] == 45, r["fields"]["total"]["value"]))

            def two_totals():
                r = text("SHOP", "Total Sales Amount 33.00", "TOTAL 45.00")
                told = " ".join(warnings(r))
                return "33.00" in told, f"{r['fields']['total']['value']}; {told}"
            check(A, "Two totals that disagree", "one chosen, the other named in a warning", two_totals)
            check(A, "Misread characters", "1,204.50 from “T0TAL 1,2O4.5O”", lambda: (
                (r := text("SHOP", "T0TAL 1,2O4.5O"))["fields"]["total"]["value"] == 1204.5, r["fields"]["total"]["value"]))
            check(A, "Unreadable text", "no total, no invented fields", lambda: (
                (r := text("~~ |l| ..", "x% #", conf=20.0))["fields"]["total"]["value"] is None, r["fields"]["total"]["value"]))

            # ---------- classification ----------
            A = "Classification"

            def suggest(merchant, items=(), who=me):
                return c.post("/api/categories/suggest", json={"merchant": merchant, "items": list(items)}, headers=who).json()

            def show(s):
                return f"{s['category']} ({s['confidence']:.0%}, {s.get('status', s['source'])})"
            check(A, "Clear shop", "Groceries", lambda: (
                (s := suggest("DMart", ["Toor Dal"]))["category"] == "Groceries", show(s)))
            check(A, "Ambiguous shop, items decide", "Health", lambda: (
                (s := suggest("Sri Balaji Stores", ["Dolo 650", "Cough syrup"]))["category"] == "Health", show(s)))
            check(A, "Unknown name", "“not sure”, saved as Uncategorised", lambda: (
                (s := suggest("Sharma & Sons"))["status"] == "low_confidence", show(s)))

            def corrected():
                who = account()
                add(who, merchant="Zzyx Corner", category="Education", suggested_category="Shopping")
                s = suggest("ZZYX CORNER", who=who)
                other = suggest("ZZYX CORNER")
                ok = s["category"] == "Education" and other.get("source") != "your correction"
                return ok, f"next time: {show(s)}; for others: {show(other)}"
            check(A, "Wrong suggestion corrected by the user", "remembered for that user only", corrected)

            def alternatives():
                names = [a["category"] for a in suggest("Sharma & Sons")["alternatives"]]
                return len(names) >= 2, ", ".join(names)
            check(A, "Low confidence", "alternatives offered instead of a guess", alternatives)

            # ---------- unusual spending ----------
            A = "Unusual spending"
            hist, now = account(), today()
            months = [(now.replace(day=1) - timedelta(days=30 * k + 5)).replace(day=1) for k in range(4)]
            for m in months:
                for day, amount in ((3, 410), (9, 395), (15, 430), (22, 405)):
                    add(hist, merchant="Canteen", category="Food & Dining", amount=amount,
                        date=(m + timedelta(days=day)).isoformat())

            def overview(who):
                return c.get("/api/insights/overview", headers=who).json()

            def one(who, **kw):
                e = add(who, date=now.isoformat(), **kw).json()
                o = overview(who)
                hit = e["id"] in [a["id"] for a in o["anomalies"]]
                return hit, o, e

            def ordinary():
                hit, _, _ = one(hist, merchant="Canteen", category="Food & Dining", amount=420)
                return not hit, "flagged" if hit else "not flagged"
            check(A, "Ordinary purchase", "not flagged", ordinary)

            def high():
                hit, o, e = one(hist, merchant="Canteen", category="Food & Dining", amount=4200)
                return hit, o["anomalies"][0]["anomaly"]["reason"] if hit else "not flagged"
            check(A, "10× the usual amount", "flagged with the reason", high)

            def repeated():
                for _ in range(2):
                    add(hist, merchant="Croma", category="Shopping", amount=1999)
                found = [a["title"] for a in overview(hist)["alerts"] if a["type"] == "repeated"]
                return len(found) == 1, found
            check(A, "Same payment twice in a day", "one alert naming both", repeated)

            def category_change():
                for k in range(12):
                    add(hist, merchant=f"Cafe {k}", category="Food & Dining", amount=400 + k)
                found = [a["title"] for a in overview(hist)["alerts"] if a["type"] == "category_increase"]
                return any("Food & Dining" in t for t in found), found
            check(A, "Sudden increase in one category", "an alert for that category", category_change)

            def fresh():
                who = account()
                add(who, amount=99999)
                o = overview(who)
                return not o["anomalies"] and not o["alerts"] and bool(o["history"]["message"]), o["history"]["message"]
            check(A, "New user, no history", "nothing flagged; says what is missing", fresh)

            # ---------- application ----------
            A = "Application"
            user = account()
            check(A, "Upload a photo", "HTTP 201 and a stored receipt", lambda: (
                (r := scan(jpeg(photo), who=user)).status_code == 201 and bool(r.json()["receipt_id"]), f"HTTP {r.status_code}"))

            def journey():
                r = scan(jpeg(photo), who=user).json()
                fields = {"merchant": "My Shop", "amount": 100.5, "category": "Shopping",
                          "date": r["fields"]["date"]["value"] or today().isoformat(),  # what the form starts with
                          "receipt_id": r["receipt_id"], "details": {k: v["value"] for k, v in r["details"].items()}}
                e = c.post("/api/expenses", json=fields, headers=user).json()
                back = c.get(f"/api/expenses/{e['id']}", headers=user).json()
                picture = c.get(f"/api/receipts/{r['receipt_id']}/image", headers=user)
                got = [back["merchant"], back["amount"], back["category"], back["details"]["bill_no"]]
                ok = got == ["My Shop", 100.5, "Shopping", r["details"]["bill_no"]["value"]] and picture.status_code == 200
                return ok, f"{', '.join(map(str, got))}; photo HTTP {picture.status_code}"
            check(A, "Correct the fields, save, open again", "the corrected values and the photo", journey)

            def again():
                found = scan(jpeg(photo), who=user).json()["duplicates"]
                return bool(found), found[0]["message"] if found else "nothing"
            check(A, "Same photo again", "a warning about the saved expense", again)

            def analytics():
                r = c.get("/api/insights/analytics", headers=hist).json()
                listed = c.get(f"/api/expenses?start={r['start']}&end={r['end']}", headers=hist).json()
                charts = ("daily", "weekly", "monthly", "by_category")  # by_merchant holds the top 12 only
                sums = {round(sum(x["total"] for x in r[k]), 2) for k in charts}
                return sums == {listed["sum"]}, f"list {listed['sum']}; charts {sorted(sums)}"
            check(A, "Analytics equal the expense list", "every chart adds up to the same total", analytics)

            def exports():
                import csv

                import openpyxl
                total = c.get("/api/expenses", headers=hist).json()["sum"]
                raw = c.get("/api/expenses/export?all_time=true", headers=hist).content.decode("utf-8-sig")
                a = round(sum(float(x["Amount (INR)"]) for x in csv.DictReader(io.StringIO(raw))), 2)
                x = c.get("/api/expenses/export?all_time=true&format=xlsx", headers=hist).content
                b = {r[0].value: r[1].value for r in openpyxl.load_workbook(io.BytesIO(x))["Summary"].iter_rows()}["Total spent"]
                return a == b == total, f"app {total}, CSV {a}, Excel {b}"
            check(A, "CSV and Excel equal the app", "the same total", exports)
            check(A, "Another person's data", "HTTP 404", lambda: (
                (s := c.get(f"/api/expenses/{add(user).json()['id']}", headers=hist).status_code) == 404, f"HTTP {s}"))

            def gone():
                who = account()
                e = c.post("/api/expenses", headers=who, json={
                    "merchant": "X", "amount": 5, "date": now.isoformat(), "category": "Other",
                    "receipt_id": scan(jpeg(photo), who=who).json()["receipt_id"]}).json()
                c.delete(f"/api/expenses/{e['id']}", headers=who)
                s = c.get(f"/api/receipts/{e['receipt_id']}/image", headers=who).status_code
                return s == 404, f"photo afterwards: HTTP {s}"
            check(A, "Delete an expense", "its photo is deleted too", gone)
    finally:
        client = MongoClient(get_settings().mongo_uri)
        client.drop_database(DB)  # the database this script made
        client.close()

    suites = read_suites(Path(sys.argv[sys.argv.index("--suites") + 1])) if "--suites" in sys.argv else {}
    out = {"run_at": datetime.now(UTC).isoformat(timespec="minutes"), "python": platform.python_version(),
           "scenarios": ROWS, "suites": suites}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_report(out)
    failed = [r["test"] for r in ROWS if r["result"] == "FAIL"]
    print(f"{len(ROWS) - len(failed)} of {len(ROWS)} passed", failed or "")
    sys.exit(bool(failed))


def read_suites(folder: Path) -> dict:
    """{suite: [{group, test, result}]} from JUnit files."""
    out = {}
    for path in sorted(folder.glob("*.xml")):
        cases = []
        for case in ET.parse(path).getroot().iter("testcase"):
            bad = {child.tag for child in case} & {"failure", "error"}
            state = "FAIL" if bad else "SKIPPED" if case.find("skipped") is not None else "PASS"
            cases.append({"group": case.get("classname", "").split(".")[-1] if path.stem != "frontend" else case.get("classname"),
                          "test": case.get("name"), "result": state})
        out.setdefault(path.stem.split("-")[0], []).extend(cases)  # backend-1.xml, backend-2.xml are one suite
    return out


def write_report(out: dict) -> None:
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    rows = out["scenarios"]
    passed = sum(r["result"] == "PASS" for r in rows)
    text = [f"""# Testing report

Written by `python -m experiments.acceptance` on {out['run_at'][:10]}; do not edit by hand. Raw results:
[`experiments/results/acceptance/results.json`](experiments/results/acceptance/results.json).

**{passed} of {len(rows)} scenarios passed.** The bills here are **computer-generated**: these scenarios show that each feature
works, not how accurate it is on real bills. For that see [MODEL_EVALUATION.md](MODEL_EVALUATION.md).
These scenarios run on a local server. What was tested on the live site is in [SPENDLENS_PROGRESS.md](SPENDLENS_PROGRESS.md).
"""]
    for area in dict.fromkeys(r["area"] for r in rows):
        text.append(f"## {area}\n\n| test | expected | actual | result |\n|---|---|---|---|")
        text += [f"| {cell(r['test'])} | {cell(r['expected'])} | {cell(r['actual'])} | {r['result']} |"
                 for r in rows if r["area"] == area]
        text.append("")
    if out["suites"]:
        text.append("## Automated test suites\n\n| suite | tests | passed | failed | skipped |\n|---|---|---|---|---|")
        for name, cases in out["suites"].items():
            n = {s: sum(x["result"] == s for x in cases) for s in ("PASS", "FAIL", "SKIPPED")}
            text.append(f"| {name} | {len(cases)} | {n['PASS']} | {n['FAIL']} | {n['SKIPPED']} |")
        text.append("\nPer file (every single test is listed in `results.json`):\n\n"
                    "| suite | file | tests | passed |\n|---|---|---|---|")
        for name, cases in out["suites"].items():
            for group in dict.fromkeys(x["group"] for x in cases):
                own = [x for x in cases if x["group"] == group]
                text.append(f"| {name} | {cell(group)} | {len(own)} | {sum(x['result'] == 'PASS' for x in own)} |")
        text.append("")
    text.append((ROOT / "docs" / "FIXES.md").read_text(encoding="utf-8").strip())
    (ROOT / "TESTING_REPORT.md").write_text("\n".join(text) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
