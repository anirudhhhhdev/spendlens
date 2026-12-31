import math
import re
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse

from .. import ratelimit
from ..categories import CATEGORIES
from ..db import get_bucket, get_db
from ..money import WITH_PAISE, details_to_api, details_to_db, items_to_api, items_to_db, paise_of, to_paise, to_rupees
from ..schemas import BulkIn, DuplicateIn, ExpenseIn, ExpensePatch
from ..security import current_user
from ..services import anomaly, classifier, duplicates
from ..services import export as exports
from ..utils import current_month, merchant_key, month_bounds, oid, to_utc_midnight

router = APIRouter(prefix="/api/expenses", tags=["expenses"])


def public(e: dict) -> dict:
    return {
        "id": str(e["_id"]), "merchant": e["merchant"], "amount": to_rupees(paise_of(e, "amount")),
        "tax": to_rupees(paise_of(e, "tax")),
        "date": e["date"].date().isoformat(), "category": e["category"],
        "payment_mode": e.get("payment_mode", "Unknown"), "items": items_to_api(e.get("items")),
        "details": details_to_api(e.get("details")),
        "notes": e.get("notes", ""), "source": e.get("source", "manual"),
        "receipt_id": str(e["receipt_id"]) if e.get("receipt_id") else None,
        "suggested_category": e.get("suggested_category"),
        "created_at": e["created_at"].isoformat() if e.get("created_at") else None,
        "anomaly": e.get("anomaly"),
        "demo": bool(e.get("demo")),
    }


class Filters:
    """The filters of the expense list; the exports use the same ones, so a file always matches the screen."""

    def __init__(self, month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"), start: date | None = None,
                 end: date | None = None, category: str | None = None, merchant: str | None = Query(None, max_length=80),
                 q: str | None = Query(None, max_length=60)):
        if category and category not in CATEGORIES:
            raise HTTPException(422, "Unknown category")
        if start and end and start > end:
            raise HTTPException(422, "The start date is after the end date")
        self.month, self.start, self.end, self.category, self.merchant, self.q = month, start, end, category, merchant, q

    def query(self, user_id) -> dict:
        f: dict = {"user_id": user_id}
        when: dict = {}
        if self.month:
            first, after = month_bounds(self.month)
            when |= {"$gte": first, "$lt": after}
        if self.start:
            when["$gte"] = max(when.get("$gte", to_utc_midnight(self.start)), to_utc_midnight(self.start))
        if self.end:
            when["$lte"] = to_utc_midnight(self.end)
        if when:
            f["date"] = when
        if self.category:
            f["category"] = self.category
        if self.merchant:
            f["merchant_key"] = merchant_key(self.merchant)
        if self.q and self.q.strip():
            rx = {"$regex": re.escape(self.q.strip()[:60]), "$options": "i"}
            f["$or"] = [{"merchant": rx}, {"items.name": rx}, {"notes": rx}]
        return f

    def title(self) -> str:
        period = f"{month_bounds(self.month)[0]:%B %Y}" if self.month else " to ".join(
            f"{d:%d %b %Y}" for d in (self.start, self.end) if d) or "All expenses"
        extra = [x for x in (self.category, self.merchant, f'"{self.q.strip()}"' if self.q and self.q.strip() else None) if x]
        return ", ".join([period, *extra])


@router.get("")
async def list_expenses(
    f: Filters = Depends(),
    page: int = Query(1, ge=1, le=10_000),
    limit: int = Query(20, ge=1, le=100),
    user: dict = Depends(current_user),
):
    db = get_db()
    # one round trip: page of rows + count + sum
    res = await db.expenses.aggregate([
        {"$match": f.query(user["_id"])},
        WITH_PAISE,
        {"$facet": {
            "rows": [{"$sort": {"date": -1, "_id": -1}}, {"$skip": (page - 1) * limit}, {"$limit": limit}],
            "meta": [{"$group": {"_id": None, "count": {"$sum": 1}, "sum": {"$sum": "$_amount"}}}],
        }},
    ]).to_list(1)
    rows = res[0]["rows"]
    meta = res[0]["meta"][0] if res[0]["meta"] else {"count": 0, "sum": 0}
    anomaly.annotate(rows, await anomaly.load_stats(db, user["_id"]))
    return {"items": [public(r) for r in rows], "total": meta["count"], "sum": to_rupees(meta["sum"]),
            "page": page, "pages": max(1, math.ceil(meta["count"] / limit)), "limit": limit}


async def _check_receipt(db, user_id, receipt_id: str | None) -> tuple[object, str | None]:
    """(id, hash of the uploaded file) of a scan that no expense uses yet."""
    if not receipt_id:
        return None, None
    _id = oid(receipt_id)
    doc = await db["receipts.files"].find_one({"_id": _id, "metadata.user_id": user_id}, {"metadata": 1})
    if not doc:
        raise HTTPException(422, "Receipt not found")
    if doc["metadata"].get("status") == "attached":  # a second save would share one photo between two expenses
        raise HTTPException(409, "This receipt is already saved")
    return _id, doc["metadata"].get("sha256")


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
    receipt_id, sha = await _check_receipt(db, uid, body.receipt_id)
    doc = {
        "user_id": uid, "merchant": body.merchant, "merchant_key": merchant_key(body.merchant),
        "amount_paise": to_paise(body.amount), "tax_paise": to_paise(body.tax), "date": to_utc_midnight(body.date),
        "category": category, "suggested_category": suggested, "payment_mode": body.payment_mode,
        "items": items_to_db([i.model_dump() for i in body.items]), "notes": body.notes,
        "receipt_id": receipt_id,
        "source": "scan" if body.receipt_id else body.source, "created_at": now, "updated_at": now,
    }
    details = details_to_db(body.details.model_dump()) if body.details else None
    return doc | ({"details": details} if details else {}) | ({"receipt_sha256": sha} if sha else {}) | (
        {"demo": True} if demo else {})


@router.post("", status_code=201)
async def create(body: ExpenseIn, user: dict = Depends(current_user)):
    ratelimit.count_demo_write(user)
    db = get_db()
    if body.check_duplicates:
        _, sha = await _check_receipt(db, user["_id"], body.receipt_id)
        found = await duplicates.find(db, user["_id"], merchant=body.merchant, paise=to_paise(body.amount), day=body.date,
                                      bill_no=body.details.bill_no if body.details else None, sha=sha)
        if found:
            return JSONResponse({"detail": found[0]["message"], "code": "possible_duplicate", "duplicates": found}, 409)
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


EXPORT_ROWS = 20_000


@router.get("/export")
async def export(format: Literal["csv", "xlsx"] = "csv", all_time: bool = False, f: Filters = Depends(),
                 user: dict = Depends(current_user)):
    """The filtered expenses as CSV, or as Excel with a summary. Without a period: this month."""
    if not (f.month or f.start or f.end or all_time):
        f.month = current_month()
    cursor = get_db().expenses.find(f.query(user["_id"])).sort([("date", 1), ("_id", 1)]).limit(EXPORT_ROWS)
    name = f"spendlens-{f.month or 'expenses'}.{format}"
    disposition = {"Content-Disposition": f'attachment; filename="{name}"'}
    if format == "csv":
        return StreamingResponse(exports.csv_rows(cursor), media_type="text/csv; charset=utf-8", headers=disposition)
    data = await run_in_threadpool(exports.workbook, await cursor.to_list(EXPORT_ROWS), f.title())
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=disposition)


@router.get("/merchants")
async def merchants(user: dict = Depends(current_user)):
    """Every shop in the ledger, most used first, for the merchant filter."""
    rows = await get_db().expenses.aggregate([
        {"$match": {"user_id": user["_id"]}}, {"$sort": {"date": 1}},
        {"$group": {"_id": "$merchant_key", "merchant": {"$last": "$merchant"}, "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "merchant": 1}}, {"$limit": 300}]).to_list(300)
    return [{"merchant": r["merchant"], "count": r["count"]} for r in rows]


@router.post("/duplicates")
async def check_duplicates(body: DuplicateIn, user: dict = Depends(current_user)):
    return {"duplicates": await duplicates.find(get_db(), user["_id"], merchant=body.merchant, paise=to_paise(body.amount),
                                                day=body.date, bill_no=body.bill_no)}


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
    if "details" in changes:
        changes["details"] = details_to_db(changes["details"])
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
