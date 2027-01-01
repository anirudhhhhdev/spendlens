"""Everything stored for one user: delete it, or export it (A10). Also used by the demo reset (A1)."""
from __future__ import annotations

from datetime import UTC, datetime

from gridfs.errors import NoFile

from ..db import get_bucket
from ..money import details_to_api, items_to_api, paise_of, to_rupees

# collections whose documents carry a plain user_id; receipt photos live in GridFS (metadata.user_id)
USER_COLLECTIONS = ("expenses", "budgets", "merchant_overrides", "category_feedback", "recurring", "password_resets")


async def delete_user_data(db, user_id) -> dict:
    """Remove all data of a user but not the user document. Returns what was removed."""
    bucket = get_bucket()
    photos = 0
    async for f in db["receipts.files"].find({"metadata.user_id": user_id}, {"_id": 1}):
        try:
            await bucket.delete(f["_id"])  # the file and its chunks
            photos += 1
        except NoFile:  # removed by the clean-up loop in the meantime
            pass
    counts = {"receipt_photos": photos}
    for coll in USER_COLLECTIONS:
        counts[coll] = (await db[coll].delete_many({"user_id": user_id})).deleted_count
    return counts


def _clean(doc: dict) -> dict:
    """Without the internal owner id, and with money in rupees like everywhere else in the API."""
    out = {("id" if k == "_id" else k): v for k, v in doc.items() if k != "user_id"}
    for field in ("amount", "tax"):
        if field in doc or f"{field}_paise" in doc:
            out[field] = to_rupees(paise_of(doc, field))
            out.pop(f"{field}_paise", None)
    if "items" in doc:
        out["items"] = items_to_api(doc["items"])
    if "details" in doc:
        out["details"] = details_to_api(doc["details"])
    return out


async def export_user_data(db, user: dict) -> dict:
    """All data of a user. Photos are listed, not embedded: GET /api/receipts/{id}/image returns each."""
    uid = user["_id"]

    async def rows(coll: str, sort: str = "_id") -> list[dict]:
        return [_clean(d) async for d in db[coll].find({"user_id": uid}).sort(sort, 1)]

    return {
        "format": "spendlens-export-1",
        "exported_at": datetime.now(UTC),
        "user": {"name": user["name"], "email": user["email"], "created_at": user.get("created_at")},
        "expenses": await rows("expenses", "date"),
        "budgets": await rows("budgets"),
        "recurring_expenses": await rows("recurring"),
        "merchant_overrides": await rows("merchant_overrides"),
        "category_corrections": await rows("category_feedback"),
        "receipts": [{"id": f["_id"], "bytes": f.get("length"), "uploaded_at": f["metadata"].get("uploaded_at"),
                      "status": f["metadata"].get("status")}
                     async for f in db["receipts.files"].find({"metadata.user_id": uid})],
    }
