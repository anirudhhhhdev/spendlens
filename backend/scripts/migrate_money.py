"""Convert old float-rupee documents to integer paise (B7).

    python -m scripts.migrate_money            # dry run: counts and totals, changes nothing
    python -m scripts.migrate_money --apply    # converts, one atomic update per document

Safe to run twice and safe to interrupt: a converted document no longer matches, and the app reads both
forms. Take a backup first (`mongodump`, or Atlas > Collections > export) - see docs/DEPLOYMENT.md.
"""
from __future__ import annotations

import argparse

import pymongo

from app.config import get_settings
from app.money import items_to_db, paise_of


def _total(coll) -> int:
    return sum(paise_of(d, "amount") for d in coll.find({}, {"amount": 1, "amount_paise": 1}))


def _convert(doc: dict, with_items: bool) -> dict:
    new = {"amount_paise": paise_of(doc, "amount")}
    old = {"amount": ""}
    if with_items:
        new |= {"tax_paise": paise_of(doc, "tax"),
                "items": items_to_db([{"name": i["name"], "qty": i["qty"], "price": paise_of(i, "price") / 100}
                                      for i in doc.get("items", [])])}
        old["tax"] = ""
    # the filter repeats the old amount, so an edit made in the meantime is not overwritten
    return {"filter": {"_id": doc["_id"], "amount": doc["amount"]}, "update": {"$set": new, "$unset": old}}


def migrate(db, apply: bool) -> dict:
    report = {}
    for name, with_items in (("expenses", True), ("budgets", False)):
        coll = db[name]
        todo = {"amount": {"$exists": True}}
        r = {"to_change": coll.count_documents(todo), "changed": 0, "rupees_before": _total(coll) / 100}
        if apply:
            for doc in coll.find(todo):
                r["changed"] += coll.update_one(**_convert(doc, with_items)).modified_count
            r["rupees_after"] = _total(coll) / 100
        report[name] = r
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    a = ap.parse_args()
    s = get_settings()
    db = pymongo.MongoClient(s.mongo_uri, tz_aware=True)[s.mongo_db]
    print(f"database '{s.mongo_db}' - {'APPLYING' if a.apply else 'dry run, nothing will change'}")
    for name, r in migrate(db, a.apply).items():
        print(f"  {name}: {r}")
        if a.apply and r["rupees_before"] != r["rupees_after"]:
            raise SystemExit(f"{name}: totals differ - stop and check before going on")


if __name__ == "__main__":
    main()
