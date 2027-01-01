"""Expenses that repeat: rent, subscriptions, a weekly maid's pay.

A rule is added to the ledger on its date. The free server sleeps and has no timer, so due rules are added the
next time their owner uses the app, with their real dates. To keep that free of cost, the earliest due date is
kept on the user document, which every request reads anyway (`recurring_next`).

Nothing can be added twice: an expense made by a rule has an _id computed from the rule and the date, so when
several requests arrive together, MongoDB accepts only the first copy. A deleted one does not come back, because
the rule has moved on to its next date.
"""
from __future__ import annotations

import hashlib
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta

from bson import ObjectId
from pymongo.errors import BulkWriteError

from ..money import paise_of
from ..utils import merchant_key, month_bounds, to_utc_midnight, today

MAX_CATCH_UP = 120  # per rule and visit: more than two years of weeks


def occurrence(start: date, every: str, n: int) -> date:
    """The n-th date after `start`. Counted from the start, so the 31st gives 28 Feb and then 31 March again."""
    if every == "week":
        return start + timedelta(weeks=n)
    idx = start.year * 12 + start.month - 1 + n * (12 if every == "year" else 1)
    y, m = idx // 12, idx % 12 + 1
    return date(y, m, min(start.day, monthrange(y, m)[1]))


def dates_from(start: date, every: str, first: date):
    """The rule's dates on or after `first`, without end."""
    n = max(0, (first - start).days // {"week": 7, "month": 31, "year": 366}[every] - 1)
    while True:
        d = occurrence(start, every, n)
        if d >= first:
            yield d
        n += 1


def next_from(start: date, every: str, first: date) -> date:
    return next(dates_from(start, every, first))


def _expense_id(rule_id, day: date) -> ObjectId:
    return ObjectId(hashlib.sha256(f"{rule_id}:{day.isoformat()}".encode()).digest()[:12])


def is_due(user: dict) -> bool:
    due = user.get("recurring_next")
    return due is not None and due.date() <= today()


async def refresh(db, user_id, seen=None) -> None:
    """Write the earliest next date to the user. With `seen`, only if nobody changed it in the meantime."""
    first = await db.recurring.find_one({"user_id": user_id, "active": True}, {"next_date": 1}, sort=[("next_date", 1)])
    who = {"_id": user_id} | ({"recurring_next": seen} if seen else {})
    await db.users.update_one(who, {"$set": {"recurring_next": first["next_date"]}} if first
                              else {"$unset": {"recurring_next": ""}})


async def add_due(db, user: dict) -> int:
    """Add every expense that is due up to today. Returns how many this call added."""
    uid, day, now, added = user["_id"], today(), datetime.now(UTC), 0
    async for r in db.recurring.find({"user_id": uid, "active": True, "next_date": {"$lte": to_utc_midnight(day)}}):
        docs, following = [], None
        for d in dates_from(r["start"].date(), r["every"], r["next_date"].date()):
            if d > day or len(docs) == MAX_CATCH_UP:
                following = d
                break
            docs.append({
                "_id": _expense_id(r["_id"], d), "user_id": uid, "merchant": r["merchant"],
                "merchant_key": merchant_key(r["merchant"]), "amount_paise": r["amount_paise"], "tax_paise": 0,
                "date": to_utc_midnight(d), "category": r["category"], "suggested_category": None,
                "payment_mode": r["payment_mode"], "items": [], "notes": r["notes"], "receipt_id": None,
                "source": "recurring", "recurring_id": r["_id"], "created_at": now, "updated_at": now,
            } | ({"demo": True, "demo_batch": r.get("demo_batch")} if user.get("is_demo") else {}))
        try:
            added += len((await db.expenses.insert_many(docs, ordered=False)).inserted_ids)
        except BulkWriteError as e:
            if any(w["code"] != 11000 for w in e.details["writeErrors"]):
                raise
            added += e.details["nInserted"]  # the others were added by a request at the same moment
        # only after the expenses are stored: a crash in between repeats the insert, which changes nothing
        await db.recurring.update_one({"_id": r["_id"], "next_date": r["next_date"]},
                                      {"$set": {"next_date": to_utc_midnight(following)}})
    await refresh(db, uid, seen=user.get("recurring_next"))
    return added


async def upcoming(db, user_id, month: str) -> dict[str, int]:
    """Paise per category that the rules will still add in `month`."""
    _, after = month_bounds(month)
    out: dict[str, int] = {}
    async for r in db.recurring.find({"user_id": user_id, "active": True, "next_date": {"$lt": after}}):
        for d in dates_from(r["start"].date(), r["every"], r["next_date"].date()):
            if d >= after.date():
                break
            out[r["category"]] = out.get(r["category"], 0) + paise_of(r, "amount")
    return out
