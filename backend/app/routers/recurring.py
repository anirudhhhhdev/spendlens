from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException

from .. import ratelimit
from ..db import get_db
from ..money import paise_of, to_paise, to_rupees
from ..schemas import RecurringIn, RecurringPatch
from ..security import current_user
from ..services import recurring
from ..utils import oid, to_utc_midnight, today

router = APIRouter(prefix="/api/recurring", tags=["recurring"])

MAX_RULES = 50


def public(r: dict) -> dict:
    return {"id": str(r["_id"]), "merchant": r["merchant"], "amount": to_rupees(paise_of(r, "amount")),
            "category": r["category"], "payment_mode": r["payment_mode"], "notes": r["notes"], "every": r["every"],
            "next_date": r["next_date"].date().isoformat(), "active": r["active"]}


async def _settle(db, user: dict) -> None:
    """After any change: note the next date, and add what is due today at once."""
    await recurring.refresh(db, user["_id"])
    fresh = await db.users.find_one({"_id": user["_id"]})
    if fresh and recurring.is_due(fresh):
        await recurring.add_due(db, fresh)


@router.get("")
async def list_rules(user: dict = Depends(current_user)):
    rows = await get_db().recurring.find({"user_id": user["_id"]}).sort(
        [("active", -1), ("next_date", 1), ("_id", 1)]).to_list(MAX_RULES)
    return [public(r) for r in rows]


@router.post("", status_code=201)
async def create(body: RecurringIn, user: dict = Depends(current_user)):
    ratelimit.count_demo_write(user)
    db = get_db()
    if await db.recurring.count_documents({"user_id": user["_id"]}) >= MAX_RULES:
        raise HTTPException(409, f"You can have at most {MAX_RULES} recurring expenses")
    now, first = datetime.now(UTC), to_utc_midnight(body.next_date)
    doc = {"user_id": user["_id"], "merchant": body.merchant, "amount_paise": to_paise(body.amount), "category": body.category,
           "payment_mode": body.payment_mode, "notes": body.notes, "every": body.every, "start": first, "next_date": first,
           "active": True, "created_at": now, "updated_at": now}
    _id = (await db.recurring.insert_one(doc)).inserted_id
    await _settle(db, user)
    return public(await db.recurring.find_one({"_id": _id}))


@router.patch("/{rule_id}")
async def update(rule_id: str, body: RecurringPatch, user: dict = Depends(current_user)):
    """Changes what will be added from now on. Expenses already in the ledger stay as they are."""
    db = get_db()
    mine = {"_id": oid(rule_id), "user_id": user["_id"]}
    r = await db.recurring.find_one(mine)
    if not r:
        raise HTTPException(404, "Recurring expense not found")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "amount" in changes:
        changes["amount_paise"] = to_paise(changes.pop("amount"))
    day = changes.pop("next_date", None)
    every = changes.get("every", r["every"])
    if day or every != r["every"]:
        changes["start"] = changes["next_date"] = to_utc_midnight(day) if day else r["next_date"]
    resumed = changes.get("active") and not r["active"]
    upcoming = changes.get("next_date", r["next_date"]).date()
    if resumed and upcoming < today():  # what fell into the pause is not added afterwards
        start = changes.get("start", r["start"]).date()
        changes["next_date"] = to_utc_midnight(recurring.next_from(start, every, today()))
    await db.recurring.update_one(mine, {"$set": changes | {"updated_at": datetime.now(UTC)}})
    await _settle(db, user)
    return public(await db.recurring.find_one(mine))


@router.delete("/{rule_id}", status_code=204)
async def delete(rule_id: str, user: dict = Depends(current_user)):
    """Expenses it already added stay in the ledger."""
    db = get_db()
    if not (await db.recurring.delete_one({"_id": oid(rule_id), "user_id": user["_id"]})).deleted_count:
        raise HTTPException(404, "Recurring expense not found")
    await recurring.refresh(db, user["_id"])
