import csv
import io
import math
import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from .. import ratelimit
from ..categories import CATEGORIES
from ..db import get_bucket, get_db
from ..money import WITH_PAISE, items_to_api, items_to_db, paise_of, to_paise, to_rupees
from ..schemas import BulkIn, ExpenseIn, ExpensePatch
from ..security import current_user
from ..services import anomaly, classifier
from ..utils import current_month, merchant_key, month_bounds, oid, to_utc_midnight

router = APIRouter(prefix="/api/expenses", tags=["expenses"])


def public(e: dict) -> dict:
    return {
        "id": str(e["_id"]), "merchant": e["merchant"], "amount": to_rupees(paise_of(e, "amount")),
        "tax": to_rupees(paise_of(e, "tax")),
        "date": e["date"].date().isoformat(), "category": e["category"],
        "payment_mode": e.get("payment_mode", "Unknown"), "items": items_to_api(e.get("items")),
        "notes": e.get("notes", ""), "source": e.get("source", "manual"),
        "receipt_id": str(e["receipt_id"]) if e.get("receipt_id") else None,
        "suggested_category": e.get("suggested_category"),
        "created_at": e["created_at"].isoformat() if e.get("created_at") else None,
        "anomaly": e.get("anomaly"),
        "demo": bool(e.get("demo")),
    }


def _filter(user_id, month: str | None, category: str | None, q: str | None) -> dict:
    f: dict = {"user_id": user_id}
    if month:
        start, end = month_bounds(month)
        f["date"] = {"$gte": start, "$lt": end}
    if category:
        if category not in CATEGORIES:
            raise HTTPException(422, "Unknown category")
        f["category"] = category
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()[:60]), "$options": "i"}
        f["$or"] = [{"merchant": rx}, {"items.name": rx}, {"notes": rx}]
    return f


@router.get("")
async def list_expenses(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    category: str | None = None,
    q: str | None = Query(None, max_length=60),
    page: int = Query(1, ge=1, le=10_000),
    limit: int = Query(20, ge=1, le=100),
    user: dict = Depends(current_user),
):
    db = get_db()
    f = _filter(user["_id"], month, category, q)
    # one round trip: page of rows + count + sum
    res = await db.expenses.aggregate([
        {"$match": f},
        WITH_PAISE,
        {"$facet": {
            "rows": [{"$sort": {"date": -1, "_id": -1}}, {"$skip": (page - 1) * limit}, {"$limit": limit}],
            "meta": [{"$group": {"_id": None, "count": {"$sum": 1}, "sum": {"$sum": "$_amount"}}}],
        }},
    ]).to_list(1)
    rows = res[0]["rows"]
    meta = res[0]["meta"][0] if res[0]["meta"] else {"count": 0, "sum": 0}
    stats = await anomaly.category_stats(db, user["_id"])
    anomaly.annotate(rows, stats)
    return {"items": [public(r) for r in rows], "total": meta["count"], "sum": to_rupees(meta["sum"]),
            "page": page, "pages": max(1, math.ceil(meta["count"] / limit)), "limit": limit}


async def _check_receipt(db, user_id, receipt_id: str | None):
    if not receipt_id:
        return None
    _id = oid(receipt_id)
    if not await db["receipts.files"].find_one({"_id": _id, "metadata.user_id": user_id}, {"_id": 1}):
        raise HTTPException(422, "Receipt not found")
    return _id


async def _new_document(db, user: dict, body: ExpenseIn, learned: dict | None = None) -> dict:
    """The database document for a new expense; learns from the category if the user changed the suggestion."""
    uid, demo = user["_id"], bool(user.get("is_demo"))
    item_names = [i.name for i in body.items]
    suggested, category = body.suggested_category, body.category
    if category is None:
        s = await classifier.suggest(db, uid, body.merchant, item_names, learned=learned)
        suggested = s["category"] if s["status"] != "unavailable" else None
        category = classifier.resolved_category(s)
    elif suggested and suggested != category:
        await classifier.record_correction(db, uid, body.merchant, item_names, category, suggested, demo=demo)
    now = datetime.now(UTC)
    doc = {
        "user_id": uid, "merchant": body.merchant, "merchant_key": merchant_key(body.merchant),
        "amount_paise": to_paise(body.amount), "tax_paise": to_paise(body.tax), "date": to_utc_midnight(body.date),
        "category": category, "suggested_category": suggested, "payment_mode": body.payment_mode,
        "items": items_to_db([i.model_dump() for i in body.items]), "notes": body.notes,
        "receipt_id": await _check_receipt(db, uid, body.receipt_id),
        "source": "scan" if body.receipt_id else body.source, "created_at": now, "updated_at": now,
    }
    return doc | ({"demo": True} if demo else {})


@router.post("", status_code=201)
async def create(body: ExpenseIn, user: dict = Depends(current_user)):
    ratelimit.count_demo_write(user)
    db = get_db()
    doc = await _new_document(db, user, body)
    doc["_id"] = (await db.expenses.insert_one(doc)).inserted_id
    if doc["receipt_id"]:
        from .receipts import mark_attached
        if user.get("keep_photos", True):
            await mark_attached(doc["receipt_id"])
        else:
            await get_bucket().delete(doc["receipt_id"])
            await db.expenses.update_one({"_id": doc["_id"]}, {"$set": {"receipt_id": None}})
            doc["receipt_id"] = None
    return public(doc)


@router.post("/bulk", status_code=201)
async def create_many(body: BulkIn, user: dict = Depends(current_user)):
    """Save checked rows of a statement or several messages. One invalid row refuses all of them."""
    for _ in body.expenses:
        ratelimit.count_demo_write(user)
    db = get_db()
    learned = {o["merchant_key"]: o["category"] async for o in db.merchant_overrides.find({"user_id": user["_id"]})}
    docs = [await _new_document(db, user, e.model_copy(update={"source": body.source, "receipt_id": None}), learned)
            for e in body.expenses]
    res = await db.expenses.insert_many(docs)
    return {"saved": len(res.inserted_ids)}


@router.get("/recent-merchants")
async def recent_merchants(user: dict = Depends(current_user)):
    """For quick add: the shops used most in the last 90 days, with the usual category and the last amount."""
    since = datetime.now(UTC) - timedelta(days=90)
    rows = await get_db().expenses.aggregate([
        {"$match": {"user_id": user["_id"], "date": {"$gte": since}}},
        WITH_PAISE,
        {"$sort": {"date": 1, "_id": 1}},
        {"$group": {"_id": "$merchant_key", "merchant": {"$last": "$merchant"}, "category": {"$last": "$category"},
                    "payment_mode": {"$last": "$payment_mode"}, "last": {"$last": "$_amount"},
                    "count": {"$sum": 1}, "latest": {"$max": "$date"}}},
        {"$sort": {"count": -1, "latest": -1}}, {"$limit": 8},
    ]).to_list(8)
    return [{"merchant": r["merchant"], "category": r["category"], "payment_mode": r["payment_mode"],
             "last_amount": to_rupees(r["last"]), "count": r["count"]} for r in rows]


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value) -> str:
    """Spreadsheet apps run a cell that starts with = + - @ (or a tab / carriage return before one) as a
    formula. Merchant names can come from OCR of someone else's receipt, so a leading ' makes Excel and
    Sheets show the text instead of running it (B9, OWASP "CSV injection")."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


@router.get("/export")
async def export_csv(month: str = Query(default_factory=current_month, pattern=r"^\d{4}-\d{2}$"),
                     user: dict = Depends(current_user)):
    f = _filter(user["_id"], month, None, None)
    cursor = get_db().expenses.find(f).sort("date", 1)

    async def rows():
        buf = io.StringIO()
        w = csv.writer(buf)
        buf.write("﻿")  # BOM so Excel on Windows opens UTF-8 (₹, names) correctly
        w.writerow(["Date", "Merchant", "Category", "Amount (INR)", "Tax (INR)", "Payment mode", "Items", "Notes", "Source"])
        async for e in cursor:
            w.writerow([e["date"].date().isoformat(), csv_safe(e["merchant"]), csv_safe(e["category"]),
                        f"{to_rupees(paise_of(e, 'amount')):.2f}", f"{to_rupees(paise_of(e, 'tax')):.2f}",
                        csv_safe(e.get("payment_mode", "")),
                        csv_safe("; ".join(f"{i['name']} x{i['qty']:g}" for i in e.get("items", []))),
                        csv_safe(e.get("notes", "")), csv_safe(e.get("source", ""))])
            yield buf.getvalue()
            buf.seek(0); buf.truncate()
        yield buf.getvalue()

    return StreamingResponse(rows(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="spendlens-{month}.csv"'})


@router.get("/{expense_id}")
async def get_one(expense_id: str, user: dict = Depends(current_user)):
    e = await get_db().expenses.find_one({"_id": oid(expense_id), "user_id": user["_id"]})
    if not e:
        raise HTTPException(404, "Expense not found")
    return public(e)


@router.patch("/{expense_id}")
async def update(expense_id: str, body: ExpensePatch, user: dict = Depends(current_user)):
    db = get_db()
    e = await db.expenses.find_one({"_id": oid(expense_id), "user_id": user["_id"]})
    if not e:
        raise HTTPException(404, "Expense not found")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "date" in changes:
        changes["date"] = to_utc_midnight(changes["date"])
    if "merchant" in changes:
        changes["merchant"] = changes["merchant"].strip()
        changes["merchant_key"] = merchant_key(changes["merchant"])
    replaced = {}  # old float fields this edit supersedes
    for k in ("amount", "tax"):
        if k in changes:
            changes[f"{k}_paise"] = to_paise(changes.pop(k))
            replaced[k] = ""
    if "items" in changes:
        changes["items"] = items_to_db(changes["items"])
    if "category" in changes and changes["category"] != e["category"]:
        items = [i["name"] for i in changes.get("items", e.get("items", []))]
        await classifier.record_correction(db, user["_id"], changes.get("merchant", e["merchant"]), items,
                                           changes["category"], e["category"], demo=bool(user.get("is_demo")))
    changes["updated_at"] = datetime.now(UTC)
    change = {"$set": changes} | ({"$unset": replaced} if replaced else {})
    updated = await db.expenses.find_one_and_update({"_id": e["_id"], "user_id": user["_id"]}, change,
                                                    return_document=True)
    return public(updated)


@router.delete("/{expense_id}", status_code=204)
async def delete(expense_id: str, user: dict = Depends(current_user)):
    db = get_db()
    e = await db.expenses.find_one_and_delete({"_id": oid(expense_id), "user_id": user["_id"]})
    if not e:
        raise HTTPException(404, "Expense not found")
    if e.get("receipt_id"):
        try:
            await get_bucket().delete(e["receipt_id"])
        except Exception:
            pass
