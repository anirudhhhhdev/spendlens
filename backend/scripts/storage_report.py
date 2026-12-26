"""How full is the database? For the owner; read-only, prints no names or emails (B4).

    python -m scripts.storage_report
"""
from __future__ import annotations

import json

import pymongo
from app.config import get_settings

ATLAS_FREE_MB = 512


def report(db) -> dict:
    mb = lambda b: round(b / 1024 / 1024, 2)  # noqa: E731
    stats = db.command("dbStats")
    used = stats["dataSize"] + stats["indexSize"]
    per_user = list(db["receipts.files"].aggregate([
        {"$group": {"_id": "$metadata.user_id", "bytes": {"$sum": "$length"}, "photos": {"$sum": 1}}},
        {"$sort": {"bytes": -1}}]))
    return {"database_mb": mb(used), "percent_of_atlas_free": round(100 * mb(used) / ATLAS_FREE_MB, 1),
            "photos": sum(u["photos"] for u in per_user), "photo_mb": mb(sum(u["bytes"] for u in per_user)),
            "users": db.users.count_documents({}), "expenses": db.expenses.count_documents({}),
            "unsaved_scans": db["receipts.files"].count_documents({"metadata.status": "pending"}),
            "top_users": [{"user_id": str(u["_id"]), "photos": u["photos"], "mb": mb(u["bytes"])} for u in per_user[:10]]}


if __name__ == "__main__":
    s = get_settings()
    print(json.dumps(report(pymongo.MongoClient(s.mongo_uri)[s.mongo_db]), indent=2))
