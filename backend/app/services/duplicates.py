"""Is this purchase already in the ledger? The user is told and decides; nothing is blocked or removed.

    same_file  the very same photo or PDF was saved before
    same_bill  the same bill number for the same amount
    similar    the same amount within a day, at a shop with a similar name. Rows that came from a bank message or a
               statement often carry another name, so for those the same day is enough.
"""
from __future__ import annotations

from datetime import date, timedelta
from difflib import SequenceMatcher

from ..money import WITH_PAISE, to_rupees
from ..utils import merchant_key, to_utc_midnight

IMPORTED = ("sms", "csv")
REASONS = {"same_file": "This exact photo or file is already saved", "same_bill": "A bill with this number is already saved",
           "similar": "A very similar purchase is already saved"}


def norm_bill(value: str | None) -> str:
    return "".join(c for c in (value or "").upper() if c.isalnum()).lstrip("0")


def reason_for(e: dict, *, merchant: str, paise: int, day: date, bill_no: str | None, sha: str | None, source: str) -> str | None:
    if sha and e.get("receipt_sha256") == sha:
        return "same_file"
    if e["_amount"] != paise:
        return None
    bill = norm_bill(bill_no)
    if len(bill) >= 3 and bill == norm_bill((e.get("details") or {}).get("bill_no")):
        return "same_bill"
    apart = abs((e["date"].date() - day).days)
    if apart > 1:
        return None
    alike = SequenceMatcher(None, merchant_key(merchant), e["merchant_key"]).ratio() >= 0.6
    imported = source in IMPORTED or e.get("source") in IMPORTED
    return "similar" if alike or (imported and apart == 0) else None


async def find(db, user_id, *, merchant: str, paise: int | None, day: date | None, bill_no: str | None = None,
               sha: str | None = None, source: str = "manual") -> list[dict]:
    wanted: list[dict] = []
    if sha:
        wanted.append({"receipt_sha256": sha})
    if paise and bill_no:
        wanted.append({"details.bill_no": {"$exists": True}})
    if paise and day:
        one = timedelta(days=1)
        wanted.append({"date": {"$gte": to_utc_midnight(day - one), "$lte": to_utc_midnight(day + one)}})
    if not wanted:
        return []
    rows = await db.expenses.aggregate([
        {"$match": {"user_id": user_id, "$or": wanted}}, WITH_PAISE,
        {"$match": {"$or": [{"_amount": paise}, {"receipt_sha256": sha or "-"}]}},
        {"$sort": {"date": -1}}, {"$limit": 200},
    ]).to_list(200)
    found = [(r, e) for e in rows if (r := reason_for(e, merchant=merchant, paise=paise or 0, day=day or date.min,
                                                      bill_no=bill_no, sha=sha, source=source))]
    found.sort(key=lambda f: list(REASONS).index(f[0]))
    return [{"id": str(e["_id"]), "merchant": e["merchant"], "amount": to_rupees(e["_amount"]),
             "date": e["date"].date().isoformat(), "reason": r, "message": REASONS[r]} for r, e in found[:3]]
