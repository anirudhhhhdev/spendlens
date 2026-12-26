"""Money is stored as whole paise (integers) and shown as rupees (B7).

Floats cannot hold most decimal amounts exactly: 0.1 + 0.2 + 0.7 is 0.9999999999999999. Integers add up
exactly, so sums, budgets and the CSV always agree. The API keeps speaking rupees with two decimals.

Fields: `amount_paise` and `tax_paise` on expenses, `price_paise` on their items, `amount_paise` on budgets.
Documents written before this change have float rupees in `amount`, `tax` and `price`. Everything here reads
both, so the deploy and `scripts/migrate_money.py` can happen in either order.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def to_paise(rupees) -> int:
    """19.99 -> 1999. Goes through the written value (str), so 1.005 rounds to 101 and not to 100."""
    if rupees is None:
        return 0
    return int((Decimal(str(rupees)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def to_rupees(paise: int | None) -> float:
    """1999 -> 19.99. The nearest double to a two-decimal number always prints as that number."""
    return int(paise or 0) / 100


def paise_of(doc: dict, field: str) -> int:
    """`field` is the old name ("amount", "tax", "price"); works for new and old documents."""
    new = doc.get(f"{field}_paise")
    return int(new) if new is not None else to_paise(doc.get(field))


def _expr(field: str) -> dict:
    old = {"$toLong": {"$round": [{"$multiply": [{"$ifNull": [f"${field}", 0]}, 100]}, 0]}}
    return {"$ifNull": [f"${field}_paise", old]}


# first stage of every aggregation that adds money up: _amount and _tax in paise, old documents included
WITH_PAISE = {"$addFields": {"_amount": _expr("amount"), "_tax": _expr("tax")}}


def items_to_db(items: list[dict]) -> list[dict]:
    return [{"name": i["name"], "qty": i["qty"], "price_paise": to_paise(i["price"])} for i in items]


def items_to_api(items: list[dict] | None) -> list[dict]:
    return [{"name": i["name"], "qty": i["qty"], "price": to_rupees(paise_of(i, "price"))} for i in items or []]
