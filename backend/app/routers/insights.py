from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import get_db
from ..money import WITH_PAISE, to_rupees
from ..security import current_user
from ..services import alerts, anomaly, insights
from ..services.ledger import load_rows
from ..utils import current_month, days_in_month, month_bounds, month_name, shift_month, today
from .budgets import budget_status
from .expenses import public

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("/overview")
async def overview(month: str = Query(default_factory=current_month, pattern=r"^\d{4}-\d{2}$"),
                   user: dict = Depends(current_user)):
    db = get_db()
    uid = user["_id"]
    start, end = month_bounds(month)
    prev = shift_month(month, -1)
    pstart, pend = month_bounds(prev)

    facet = await db.expenses.aggregate([
        {"$match": {"user_id": uid, "date": {"$gte": pstart, "$lt": end}}},
        WITH_PAISE,
        {"$facet": {
            "prev": [{"$match": {"date": {"$lt": pend}}},
                     {"$group": {"_id": None, "total": {"$sum": "$_amount"}, "count": {"$sum": 1}}}],
            "totals": [{"$match": {"date": {"$gte": start}}},
                       {"$group": {"_id": None, "total": {"$sum": "$_amount"}, "count": {"$sum": 1},
                                   "tax": {"$sum": "$_tax"}}}],
            "by_category": [{"$match": {"date": {"$gte": start}}},
                            {"$group": {"_id": "$category", "total": {"$sum": "$_amount"}, "count": {"$sum": 1}}},
                            {"$sort": {"total": -1}}],
            "prev_by_category": [{"$match": {"date": {"$lt": pend}}},
                                 {"$group": {"_id": "$category", "total": {"$sum": "$_amount"}}}],
            "daily": [{"$match": {"date": {"$gte": start}}},
                      {"$group": {"_id": {"$dayOfMonth": "$date"}, "total": {"$sum": "$_amount"}}}],
            "prev_daily": [{"$match": {"date": {"$lt": pend}}},
                           {"$group": {"_id": {"$dayOfMonth": "$date"}, "total": {"$sum": "$_amount"}}}],
            "merchants": [{"$match": {"date": {"$gte": start}}},
                          {"$group": {"_id": "$merchant_key", "merchant": {"$first": "$merchant"},
                                      "category": {"$first": "$category"},
                                      "total": {"$sum": "$_amount"}, "count": {"$sum": 1}}},
                          {"$sort": {"total": -1}}, {"$limit": 6}],
            "month_rows": [{"$match": {"date": {"$gte": start}}}, {"$sort": {"_amount": -1}}, {"$limit": 200}],
        }},
    ]).to_list(1)
    f = facet[0]
    total = to_rupees(f["totals"][0]["total"]) if f["totals"] else 0.0
    count = f["totals"][0]["count"] if f["totals"] else 0
    prev_total = to_rupees(f["prev"][0]["total"]) if f["prev"] else 0.0

    # cumulative daily series for this month and last month, so the line shows pace, not noise
    def cumulative(rows, n):
        per_day = {r["_id"]: r["total"] for r in rows}
        out, run = [], 0
        for d in range(1, n + 1):
            run += per_day.get(d, 0)
            out.append({"day": d, "amount": to_rupees(per_day.get(d, 0)), "cumulative": to_rupees(run)})
        return out

    daily = cumulative(f["daily"], days_in_month(month))
    prev_daily = cumulative(f["prev_daily"], days_in_month(prev))
    # a month in progress is compared with the same days of last month, not the whole of it
    in_progress = month == current_month()
    upto = min(today().day, len(prev_daily)) if in_progress else len(prev_daily)
    prev_to_date = prev_daily[upto - 1]["cumulative"] if prev_daily else 0.0

    stats = await anomaly.load_stats(db, uid)
    rows = anomaly.annotate(f["month_rows"], stats)
    anomalies = [public(r) for r in rows if r.get("anomaly")][:6]
    # 13 months back: enough for monthly, quarterly and yearly payments and for comparing months
    last = min(today(), end.date() - timedelta(days=1)) if in_progress else end.date() - timedelta(days=1)
    ledger = await load_rows(db, uid, start.date() - timedelta(days=400), end.date())
    this_month = [r for r in ledger if r.month == month]
    first = month_bounds(prev)[0].date()
    before = [r for r in ledger if r.month == prev and r.day.day <= (upto if in_progress else 31)]
    if not insights.complete(ledger, first, start.date()):
        before = []
    regular = insights.recurring([r for r in ledger if r.day <= last], last)
    prev_cat = {r["_id"]: r["total"] for r in f["prev_by_category"]}

    return {
        "month": month,
        "total": total,
        "count": count,
        "average": to_rupees(round(100 * total / count)) if count else 0.0,
        "recent": [r.public() for r in this_month[::-1][:6]],
        "insights": insights.write(this_month, before, regular,
                                   f"the same days of {month_name(prev)}" if in_progress else month_name(prev)),
        "alerts": alerts.find(ledger, month),
        "history": alerts.history(ledger, month, stats),
        "tax": to_rupees(f["totals"][0]["tax"]) if f["totals"] else 0.0,
        "previous_month": prev,
        "previous_total": prev_total,
        "previous_to_date": prev_to_date,
        "compared_days": upto if in_progress else None,
        "change_pct": round(100 * (total - prev_to_date) / prev_to_date, 1) if prev_to_date else None,
        "by_category": [{"category": r["_id"], "total": to_rupees(r["total"]), "count": r["count"],
                         "previous": to_rupees(prev_cat.get(r["_id"], 0))} for r in f["by_category"]],
        "daily": daily,
        "previous_daily": prev_daily,
        "top_merchants": [{"merchant": r["merchant"], "category": r["category"], "total": to_rupees(r["total"]),
                           "count": r["count"]} for r in f["merchants"]],
        "anomalies": anomalies,
        "anomalies_ready": bool(stats),  # False until some category has enough past expenses to compare with
        "budgets": await budget_status(db, uid, month),
    }


MAX_DAYS = 731


@router.get("/analytics")
async def analytics(start: date | None = None, end: date | None = None, user: dict = Depends(current_user)):
    """Everything the Analytics page shows for a period (both dates included). Without dates: the last six months."""
    db, uid = get_db(), user["_id"]
    end = end or today()
    start = start or month_bounds(shift_month(f"{end:%Y-%m}", -5))[0].date()
    if start > end:
        raise HTTPException(422, "The start date is after the end date")
    if (end - start).days >= MAX_DAYS:
        raise HTTPException(422, "Pick a period of two years or less")
    length = end - start
    before_end = start - timedelta(days=1)
    before_start = before_end - length
    month = f"{end:%Y-%m}"
    ledger = await load_rows(db, uid, min(before_start, end - timedelta(days=400)), end)
    rows = [r for r in ledger if start <= r.day]
    comparable = insights.complete(ledger, before_start, before_end)
    before = [r for r in ledger if before_start <= r.day <= before_end] if comparable else []
    stats = await anomaly.load_stats(db, uid)
    large = []
    for r in sorted(rows, key=lambda r: -r.paise):
        why = anomaly.judge(r.category, r.key, to_rupees(r.paise), stats) if len(large) < 10 else None
        if why:
            large.append(r.public() | {"anomaly": why})
    regular = insights.recurring(ledger, end)
    return {
        "start": start.isoformat(), "end": end.isoformat(),
        "previous": {"start": before_start.isoformat(), "end": before_end.isoformat(), "comparable": comparable,
                     "total": to_rupees(sum(r.paise for r in before)), "count": len(before)},
        "summary": insights.summary(rows, start, end),
        "daily": insights.daily(rows, start, end), "weekly": insights.weekly(rows, start, end),
        "monthly": insights.monthly(rows, start, end),
        "by_category": insights.by_category(rows, before), "by_merchant": insights.by_merchant(rows),
        "recurring": regular,
        "insights": insights.write(rows, before, regular, f"the {length.days + 1} days before"),
        "large": large, "alerts": alerts.find(ledger, month), "alerts_month": month,
        "history": alerts.history(ledger, month, stats),
    }
