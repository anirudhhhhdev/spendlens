"""The slim rows that alerts, insights and exports are worked out from. One query, then plain Python functions
that are easy to test."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ..money import WITH_PAISE, to_rupees
from ..utils import to_utc_midnight

MAX_ROWS = 20_000  # far above one person's spending in two years; keeps a runaway account from filling memory


@dataclass(frozen=True)
class Row:
    id: str
    day: date
    merchant: str
    key: str
    category: str
    paise: int

    @property
    def month(self) -> str:
        return f"{self.day:%Y-%m}"

    def public(self) -> dict:
        return {"id": self.id, "date": self.day.isoformat(), "merchant": self.merchant, "category": self.category,
                "amount": to_rupees(self.paise)}


async def load_rows(db, user_id, start: date, end: date) -> list[Row]:
    """Expenses from start to end (both included), oldest first."""
    cursor = db.expenses.aggregate([
        {"$match": {"user_id": user_id, "date": {"$gte": to_utc_midnight(start), "$lte": to_utc_midnight(end)}}},
        {"$sort": {"date": -1}}, {"$limit": MAX_ROWS}, WITH_PAISE,
        {"$project": {"date": 1, "merchant": 1, "merchant_key": 1, "category": 1, "_amount": 1}},
    ])
    rows = [Row(str(r["_id"]), r["date"].date(), r["merchant"], r["merchant_key"], r["category"], int(r["_amount"]))
            async for r in cursor]
    return rows[::-1]
