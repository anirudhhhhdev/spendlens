"""The shared demo account: made-up data around today, refreshed by the app itself (A1, A2).

Nobody has to run a script. When someone enters the demo and the data is older than
`demo_reset_hours` (12), everything in the account is replaced: first the new rows are written, then the
old ones are removed, so there is never an empty screen. That also undoes whatever earlier visitors did.
The two receipt pictures take a second to draw and are added after the response.

All of it is synthetic: the user has is_demo=True, every expense has demo=True, and the UI says so.
"""
from __future__ import annotations

import asyncio
import io
import logging
import random
import uuid
from datetime import UTC, date, datetime, timedelta

from ..config import get_settings
from ..db import get_bucket, get_db
from ..money import items_to_db, to_paise
from ..security import hash_password
from ..utils import merchant_key, month_bounds, shift_month, to_utc_midnight, today
from . import recurring
from .images import shrink_jpeg

log = logging.getLogger(__name__)
EMAIL = "demo@spendlens.app"
PASSWORD = "demo1234"  # noqa: S105 - public on purpose, shown on the sign-in page

# merchant, category, amount range, payment modes, typical items, times per week
PATTERNS = [
    ("DMart", "Groceries", (650, 2400), ["UPI", "Card"], ["Toor Dal 1kg", "Aashirvaad Atta 5kg", "Amul Butter"], 1.0),
    ("BigBasket", "Groceries", (400, 1600), ["UPI"], ["Onion", "Tomato", "Amul Taaza 1L", "Eggs 6pc"], 0.9),
    ("Reliance Fresh", "Groceries", (150, 700), ["UPI", "Cash"], ["Banana", "Curd", "Bread"], 0.6),
    ("Swiggy", "Food & Dining", (180, 650), ["UPI"], ["Chicken Biryani", "Delivery charge"], 2.0),
    ("Zomato", "Food & Dining", (200, 700), ["UPI", "Card"], ["Paneer Butter Masala", "Butter Naan"], 1.4),
    ("Chaayos", "Food & Dining", (120, 320), ["UPI"], ["Masala Chai", "Vada Pav"], 0.8),
    ("Saravana Bhavan", "Food & Dining", (260, 900), ["Card", "Cash"], ["Masala Dosa", "Filter Coffee"], 0.4),
    ("Indian Oil", "Transport & Fuel", (500, 1500), ["Card", "UPI"], ["Petrol"], 0.8),
    ("Uber", "Transport & Fuel", (140, 480), ["UPI"], ["Trip fare"], 1.2),
    ("Namma Metro", "Transport & Fuel", (200, 500), ["UPI"], ["Smart card top-up"], 0.3),
    ("Apollo Pharmacy", "Health", (120, 650), ["UPI", "Card"], ["Dolo 650", "Vitamin D3"], 0.6),
    ("Amazon", "Shopping", (300, 2200), ["Card"], ["USB-C cable", "Phone cover"], 0.5),
    ("Myntra", "Shopping", (700, 2400), ["Card", "UPI"], ["T-shirt", "Jeans"], 0.2),
    ("PVR INOX", "Entertainment", (450, 1100), ["Card"], ["Movie ticket", "Popcorn combo"], 0.3),
    ("Sapna Book House", "Education", (250, 900), ["UPI"], ["Reference book", "Long notebook"], 0.15),
]
MONTHLY = [  # merchant, category, amount, day of month, payment mode
    ("BESCOM", "Bills & Utilities", 1860, 5, "UPI"),
    ("Airtel", "Bills & Utilities", 599, 9, "UPI"),
    ("ACT Fibernet", "Bills & Utilities", 1049, 12, "Card"),
    ("Netflix", "Entertainment", 499, 3, "Card"),
    ("Indane Gas", "Bills & Utilities", 905, 18, "UPI"),
]
# always present on the current day, so even on the 1st of a month every screen has data
TODAY = [
    ("Chaayos", "Food & Dining", 185, "UPI", ["Masala Chai", "Bun Maska"]),
    ("BigBasket", "Groceries", 742.5, "UPI", ["Tomato", "Curd", "Eggs 6pc"]),
    ("Uber", "Transport & Fuel", 236, "UPI", ["Trip fare"]),
    ("Apollo Pharmacy", "Health", 148, "UPI", ["Dolo 650"]),
]
BUDGETS = {"Groceries": 9000, "Food & Dining": 7000, "Transport & Fuel": 4500, "Shopping": 4000,
           "Bills & Utilities": 5000, "Entertainment": 2000, "Health": 2500}
# merchants the demo user "corrected" earlier: the app suggests these categories for them
CORRECTIONS = [("Namma Metro", "Transport & Fuel"), ("Sapna Book House", "Education"), ("Amazon", "Shopping")]


def build_expenses(user_id, day: date, now: datetime) -> list[dict]:
    """Seven months of spending ending on `day`, so months can be compared. The same day always gives the same rows."""
    rng = random.Random(11)
    docs: list[dict] = []

    def add(d: date, merchant, category, amount, mode, items, notes="", source="manual"):
        at = to_utc_midnight(d)
        docs.append({
            "user_id": user_id, "merchant": merchant, "merchant_key": merchant_key(merchant),
            "amount_paise": to_paise(amount),
            "tax_paise": to_paise(amount * 0.05) if category in ("Groceries", "Food & Dining") else 0,
            "date": at, "category": category, "suggested_category": None, "payment_mode": mode, "items": [],
            "notes": notes or ("Demo: " + ", ".join(items) if items else "Demo data"),
            "receipt_id": None, "source": source, "demo": True,
            "created_at": min(now, at + timedelta(hours=rng.randint(9, 21))), "updated_at": now})

    month_start = day.replace(day=1)
    d = month_bounds(shift_month(f"{day:%Y-%m}", -6))[0].date()
    while d < day:
        for merchant, category, (lo, hi), modes, items, per_week in PATTERNS:
            if rng.random() < per_week / 7:
                amount = rng.uniform(lo, hi)
                add(d, merchant, category, round(amount) if rng.random() < 0.6 else round(amount, 2),
                    rng.choice(modes), rng.sample(items, k=min(2, len(items))))
        for merchant, category, amount, dom, mode in MONTHLY:
            if d.day == dom:
                add(d, merchant, category, amount, mode, [], source="recurring")
        d += timedelta(days=1)
    for merchant, category, amount, mode, items in TODAY:
        add(day, merchant, category, amount, mode, items)
    # clearly unusual amounts for the "Worth a look" panel; the first is always in the current month
    add(max(month_start, day - timedelta(days=4)), "Barbeque Nation", "Food & Dining", 3480, "Card",
        ["Veg buffet", "Non-veg buffet"], notes="Demo: team dinner")
    for _ in range(2):  # and a payment that looks like it was made twice
        add(max(month_start, day - timedelta(days=2)), "Decathlon", "Shopping", 1299, "UPI", ["Water bottle"])
    add(day - timedelta(days=36), "Croma", "Shopping", 8999, "Card", ["Earphones", "Power bank"])
    return docs


def build_rules(user_id, day: date, now: datetime) -> list[dict]:
    """The monthly bills as recurring expenses. build_expenses stops before `day`, so a bill of today is still due."""
    rules = []
    for merchant, category, amount, dom, mode in MONTHLY:
        start = to_utc_midnight(recurring.next_from(day.replace(day=dom), "month", day))
        rules.append({"user_id": user_id, "merchant": merchant, "amount_paise": to_paise(amount), "category": category,
                      "payment_mode": mode, "notes": "Demo data", "every": "month", "start": start, "next_date": start,
                      "active": True, "created_at": now, "updated_at": now})
    return rules


def is_stale(user: dict, now: datetime | None = None) -> bool:
    seeded = user.get("demo_seeded_at")
    now = now or datetime.now(UTC)
    return seeded is None or now - seeded > timedelta(hours=get_settings().demo_reset_hours)


async def claim_reset(db, user: dict) -> bool:
    """True for exactly one of several logins that arrive together. A claim left behind by a crash
    expires after five minutes."""
    now = datetime.now(UTC)
    res = await db.users.update_one(
        {"_id": user["_id"], "demo_seeded_at": user.get("demo_seeded_at"),
         "$or": [{"demo_reset_started": None}, {"demo_reset_started": {"$lt": now - timedelta(minutes=5)}}]},
        {"$set": {"demo_reset_started": now}})
    return res.modified_count == 1


async def reset(db, user: dict) -> list:
    """Replace everything in the demo account. Returns the photos that belonged to the old data."""
    uid, now, batch = user["_id"], datetime.now(UTC), uuid.uuid4().hex
    old_photos = [f["_id"] async for f in db["receipts.files"].find({"metadata.user_id": uid}, {"_id": 1})]
    await db.expenses.insert_many([d | {"demo_batch": batch} for d in build_expenses(uid, today(), now)])
    for coll, key, rows in (
        ("budgets", "category", [{"category": c, "amount_paise": to_paise(a)} for c, a in BUDGETS.items()]),
        ("merchant_overrides", "merchant_key",
         [{"merchant_key": merchant_key(m), "merchant": m, "category": c, "created_at": now} for m, c in CORRECTIONS]),
    ):
        for r in rows:
            await db[coll].replace_one({"user_id": uid, key: r[key]},
                                       {"user_id": uid, **r, "updated_at": now, "demo_batch": batch}, upsert=True)
    await db.recurring.insert_many([r | {"demo_batch": batch} for r in build_rules(uid, today(), now)])
    for coll in ("expenses", "budgets", "merchant_overrides", "recurring"):
        await db[coll].delete_many({"user_id": uid, "demo_batch": {"$ne": batch}})
    await db.category_feedback.delete_many({"user_id": uid})
    await recurring.refresh(db, uid)
    await db.users.update_one({"_id": uid}, {"$set": {"demo_seeded_at": now, "name": "Demo User", "is_demo": True,
                                                      "password_hash": hash_password(PASSWORD)},
                                             "$unset": {"demo_reset_started": ""}})
    log.info("demo account reset")
    return old_photos


def _draw_receipts() -> list[tuple[bytes, object]]:
    from ml.receipts_synth import SHOPS, make_receipt, render
    rng, out = random.Random(11), []
    for shop, days_ago in ((SHOPS[0], 2), (SHOPS[4], 6)):
        lines, truth = make_receipt(rng, shop, on=today() - timedelta(days=days_ago))
        buf = io.BytesIO()
        render(lines, rng).save(buf, "JPEG", quality=88)
        out.append((shrink_jpeg(buf.getvalue()), truth))
    return out


async def add_receipts(db, user_id, old_photos: list) -> None:
    """Runs after the response: two scanned (computer-generated) receipts, then the old photos go."""
    now, bucket = datetime.now(UTC), get_bucket()
    try:
        for jpeg, t in await asyncio.to_thread(_draw_receipts):
            rid = await bucket.upload_from_stream("receipt.jpg", jpeg, metadata={
                "user_id": user_id, "content_type": "image/jpeg", "uploaded_at": now, "status": "attached",
                "synthetic": True})
            await db.expenses.insert_one({
                "user_id": user_id, "merchant": t.merchant, "merchant_key": merchant_key(t.merchant),
                "amount_paise": to_paise(t.total), "tax_paise": to_paise(t.tax),
                "date": to_utc_midnight(date.fromisoformat(t.date)), "category": t.category, "suggested_category": None,
                "payment_mode": t.payment_mode,
                "items": items_to_db([{"name": i["name"].title(), "qty": float(i["qty"]), "price": i["price"]} for i in t.items]),
                "notes": "Demo: computer-generated receipt", "receipt_id": rid, "source": "scan", "demo": True,
                "created_at": now, "updated_at": now})
    finally:
        await delete_photos(db, old_photos)


async def delete_photos(db, ids: list) -> None:
    bucket = get_bucket()
    for fid in ids:
        try:
            await bucket.delete(fid)
        except Exception:  # already gone
            pass
    if ids:
        await db.expenses.update_many({"receipt_id": {"$in": ids}}, {"$set": {"receipt_id": None}})


async def enter(background) -> dict:
    """The demo user, created if missing and refreshed if its data is old."""
    db, now = get_db(), datetime.now(UTC)
    await db.users.update_one({"email": EMAIL}, {"$setOnInsert": {
        "name": "Demo User", "password_hash": hash_password(PASSWORD), "is_demo": True, "token_version": 0,
        "created_at": now}}, upsert=True)
    user = await db.users.find_one({"email": EMAIL})
    if is_stale(user) and await claim_reset(db, user):
        old_photos = await reset(db, user)
        background.add_task(add_receipts, db, user["_id"], old_photos)
        user = await db.users.find_one({"_id": user["_id"]})
    return user


async def trim_photos(db, user: dict) -> None:
    """Demo uploads must not fill the database: only the newest few are kept (A2)."""
    keep = get_settings().demo_max_photos
    ids = [f["_id"] async for f in db["receipts.files"].find(
        {"metadata.user_id": user["_id"], "metadata.synthetic": {"$ne": True}}, {"_id": 1}).sort("_id", -1).skip(keep)]
    await delete_photos(db, ids)
