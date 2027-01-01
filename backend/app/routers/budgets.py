import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from ..categories import CATEGORIES
from ..db import get_db
from ..money import WITH_PAISE, paise_of, to_paise, to_rupees
from ..schemas import BudgetIn
from ..security import current_user
from ..services import recurring
from ..utils import current_month, days_in_month, month_bounds, today

router = APIRouter(prefix="/api/budgets", tags=["budgets"])

FORECAST_FROM_DAY = 5  # one shopping trip on the 1st, times 31, would warn about every budget


def month_progress(month: str) -> tuple[int, int]:
    """(days elapsed, days in month). Past months are complete, future months have 0 elapsed."""
    dim = days_in_month(month)
    cur = current_month()
    if month < cur:
        return dim, dim
    if month > cur:
        return 0, dim
    return today().day, dim


def project(spent: float, elapsed: int, dim: int, repeated: float = 0, upcoming: float = 0) -> float:
    """Linear pace: if you keep spending at this month's daily average, where do you end up?
    The first days of a month say too little, so until day 5 this is only what was spent.
    Recurring expenses have fixed dates, so they are counted once each: `repeated` is the part of `spent` they
    already added, `upcoming` what they will still add. Otherwise the rent of the 1st would be paid daily."""
    if elapsed < FORECAST_FROM_DAY:
        return spent + upcoming
    return repeated + (spent - repeated) / elapsed * dim + upcoming


async def budget_status(db, user_id, month: str) -> list[dict]:
    async def nothing():
        return {}
    budgets, coming = await asyncio.gather(
        db.budgets.find({"user_id": user_id}).to_list(len(CATEGORIES)),
        recurring.upcoming(db, user_id, month) if month == current_month() else nothing())
    if not budgets:
        return []
    start, end = month_bounds(month)
    spent_rows = await db.expenses.aggregate([
        {"$match": {"user_id": user_id, "date": {"$gte": start, "$lt": end},
                    "category": {"$in": [b["category"] for b in budgets]}}},
        WITH_PAISE,
        {"$group": {"_id": "$category", "spent": {"$sum": "$_amount"},
                    "repeated": {"$sum": {"$cond": [{"$eq": ["$source", "recurring"]}, "$_amount", 0]}}}},
    ]).to_list(None)
    spent = {r["_id"]: r["spent"] for r in spent_rows}
    repeated = {r["_id"]: r["repeated"] for r in spent_rows}
    elapsed, dim = month_progress(month)
    out = []
    for b in sorted(budgets, key=lambda b: CATEGORIES.index(b["category"])):
        limit, s = paise_of(b, "amount"), spent.get(b["category"], 0)  # whole paise, so == and > are exact
        proj = round(project(s, elapsed, dim, repeated.get(b["category"], 0), coming.get(b["category"], 0)))
        status = "over" if s > limit else "at_risk" if proj > limit else "ok"
        out.append({"category": b["category"], "budget": to_rupees(limit), "spent": to_rupees(s),
                    "projected": to_rupees(proj), "pct": round(100 * s / limit, 1) if limit else 0.0,
                    "status": status, "remaining": to_rupees(limit - s)})
    return out


@router.get("")
async def list_budgets(month: str = Query(default_factory=current_month, pattern=r"^\d{4}-\d{2}$"),
                       user: dict = Depends(current_user)):
    elapsed, dim = month_progress(month)
    return {"month": month, "days_elapsed": elapsed, "days_in_month": dim,
            "budgets": await budget_status(get_db(), user["_id"], month)}


@router.put("")
async def upsert(body: BudgetIn, user: dict = Depends(current_user)):
    await get_db().budgets.update_one(
        {"user_id": user["_id"], "category": body.category},
        {"$set": {"amount_paise": to_paise(body.amount), "updated_at": datetime.now(UTC)},
         "$unset": {"amount": ""}},
        upsert=True,
    )
    return {"category": body.category, "amount": to_rupees(to_paise(body.amount))}


@router.delete("/{category}", status_code=204)
async def remove(category: str, user: dict = Depends(current_user)):
    res = await get_db().budgets.delete_one({"user_id": user["_id"], "category": category})
    if not res.deleted_count:
        raise HTTPException(404, "No budget for that category")
