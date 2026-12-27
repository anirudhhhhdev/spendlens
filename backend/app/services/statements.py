"""Bank statement CSV -> expense drafts (B3): guess the columns, let the user correct them, keep only money spent.

Nothing is saved here. Rows already in the ledger are marked as possible duplicates and left for the user.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, timedelta
from difflib import SequenceMatcher

from ..money import paise_of, to_paise
from ..pipeline.normalise import find_dates
from ..utils import merchant_key, to_utc_midnight
from .sms import tidy_name

MAX_ROWS = 300
COLUMNS = {  # first header that fits wins
    "date": r"^(txn|transaction|tran|trans|posting|book(ing)?)?\.?\s*date$",
    "description": r"narration|description|particulars|details|remarks|merchant|payee|transaction info",
    "debit": r"withdraw|debit|paid out|money out|\bdr\b(?!\s*/)(?!.*cr)",
    "credit": r"deposit|credit|paid in|money in|\bcr\b(?!\s*/)(?!.*dr)",
    "type": r"dr\s*/\s*cr|cr\s*/\s*dr|^type$|transaction type",
    "amount": r"^(transaction |txn )?(amount|amt)\b",
}
ROUTING = re.compile(r"^(upi|imps|neft|rtgs|pos|ach|ecom|mb|ib|dr|cr|p2[am]|payment|to|by|tpt|nfs|vps|vin|si|inb|bil|"
                     r"onl|from|transfer|debit|credit|card|purchase|no remarks)$", re.I)


class StatementError(ValueError):
    pass


def _read(data: bytes) -> list[list[str]]:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise StatementError("This file is not a readable CSV")
    if "\0" in text:
        raise StatementError("This is not a CSV file. If it is an Excel file, use Save As > CSV first.")
    delimiter = max(",;\t|", key=lambda d: sum(line.count(d) for line in text.splitlines()[:40]))
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def guess_mapping(header: list[str]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for field, rx in COLUMNS.items():
        out[field] = next((i for i, h in enumerate(header) if re.search(rx, h, re.I) and i not in out.values()), None)
    return out


def _find_header(rows: list[list[str]]) -> int | None:
    for i, row in enumerate(rows[:40]):
        m = guess_mapping(row)
        if None not in (m["date"], m["description"]) and any(m[k] is not None for k in ("debit", "credit", "amount")):
            return i
    return None


def _money(cell: str) -> float | None:
    s = re.sub(r"(?i)rs\.?|inr|₹|\s|,", "", cell)
    m = re.fullmatch(r"(-|\()?(\d+(?:\.\d+)?)\)?(cr|dr)?", s, re.I)
    if not m:
        return None
    return -float(m.group(2)) if m.group(1) or (m.group(3) or "").lower() == "dr" else float(m.group(2))


def clean_narration(text: str) -> str:
    """`UPI-CHAI POINT-CHAIPOINT@HDFCBANK-HDFC0000001-6312-PAYMENT` -> `Chai Point`; `POS 4321XXXX SHOP` -> `Shop`."""
    parts = [p.strip() for p in re.split(r"[/\-|]", text) if p.strip()]
    if len(parts) >= 3:
        for p in parts:
            reference = re.fullmatch(r"[A-Z]{4}0\w{6}|\w*\d{5,}\w*", p)  # IFSC code or transaction number
            if not ROUTING.match(p) and "@" not in p and re.search(r"[A-Za-z]{3}", p) and not reference:
                return tidy_name(p)[:80]
    words = [w for w in text.split() if not ROUTING.match(w) and not re.fullmatch(r"[\dXx*]{4,}|\w*\d{6,}\w*", w)]
    return tidy_name(" ".join(words) or text)[:80]


def parse_statement(data: bytes, mapping: dict | None = None) -> dict:
    rows = [r for r in _read(data) if any(r)]
    if not rows:
        raise StatementError("The file is empty")
    at = _find_header(rows)
    header = rows[at] if at is not None else rows[0]
    given = {k: v for k, v in (mapping or {}).items() if k in COLUMNS and isinstance(v, int) and 0 <= v < len(header)}
    m = dict.fromkeys(COLUMNS) | (given if mapping else guess_mapping(header))
    body = rows[(at if at is not None else 0) + 1:]
    order = ("date", "description", "debit", "credit", "amount", "type")
    out = {"columns": [h or f"Column {i + 1}" for i, h in enumerate(header)], "mapping": {k: m[k] for k in order},
           "sample": body[:3], "rows": [], "skipped": {"credits": 0, "unreadable": 0}, "truncated": len(body) > MAX_ROWS}
    if m["date"] is None or m["description"] is None or all(m[k] is None for k in ("debit", "credit", "amount")):
        return out  # the user picks the columns
    cell = lambda r, k: r[m[k]] if m[k] is not None and m[k] < len(r) else ""  # noqa: E731
    signed = m["amount"] is not None and any((_money(cell(r, "amount")) or 0) < 0 for r in body)
    for r in body[:MAX_ROWS]:
        days = find_dates(cell(r, "date"))
        debit, credit, amount = (_money(cell(r, k)) for k in ("debit", "credit", "amount"))
        kind = cell(r, "type").strip().lower()
        if not days or not cell(r, "description") or not any((debit, credit, amount)):
            out["skipped"]["unreadable"] += 1
            continue
        if amount and not debit and not credit:
            spent = kind.startswith(("d", "w")) if kind else amount < 0 if signed else True
            debit = abs(amount) if spent else None
        if not debit:
            out["skipped"]["credits"] += 1
            continue
        out["rows"].append({"date": days[0].isoformat(), "merchant": clean_narration(cell(r, "description")),
                            "description": cell(r, "description")[:200], "amount": round(abs(debit), 2)})
    return out


async def mark_duplicates(db, user_id, rows: list[dict]) -> None:
    """Same amount within a day, and the same date or a similar name: probably already saved."""
    if not rows:
        return
    days = [date.fromisoformat(r["date"]) for r in rows]
    one = timedelta(days=1)
    known = await db.expenses.find({"user_id": user_id, "date": {"$gte": to_utc_midnight(min(days) - one),
                                                                "$lte": to_utc_midnight(max(days) + one)}}).to_list(5000)
    used: set = set()  # one saved expense explains one row only
    for r, d in zip(rows, days):
        r["duplicate"] = None
        for e in known:
            same_day, name = e["date"].date() == d, SequenceMatcher(None, merchant_key(r["merchant"]), e["merchant_key"]).ratio()
            if (e["_id"] not in used and paise_of(e, "amount") == to_paise(r["amount"])
                    and abs(e["date"].date() - d) <= one and (same_day or name >= 0.6)):
                r["duplicate"] = {"id": str(e["_id"]), "merchant": e["merchant"], "date": e["date"].date().isoformat()}
                used.add(e["_id"])
                break
