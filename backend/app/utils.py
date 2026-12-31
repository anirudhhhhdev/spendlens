import re
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

IST = timezone(timedelta(hours=5, minutes=30))


def today() -> date:
    """The current date in India. With UTC, an expense entered between midnight and 5:30 am would count
    as "tomorrow", and on the 1st the app would still show last month."""
    return datetime.now(IST).date()


def oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Not found")


def merchant_key(name: str) -> str:
    """Normalised merchant used for overrides and grouping: 'D-Mart  Ltd.' -> 'd mart ltd'."""
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def month_bounds(month: str) -> tuple[datetime, datetime]:
    """'2026-09' -> [2026-09-01, 2026-10-01) as UTC datetimes."""
    try:
        y, m = (int(p) for p in month.split("-"))
        start = datetime(y, m, 1, tzinfo=UTC)
    except (ValueError, TypeError):
        raise HTTPException(422, "month must look like YYYY-MM")
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
    return start, end


def shift_month(month: str, delta: int) -> str:
    y, m = (int(p) for p in month.split("-"))
    idx = y * 12 + (m - 1) + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def current_month() -> str:
    return today().strftime("%Y-%m")


def days_in_month(month: str) -> int:
    y, m = (int(p) for p in month.split("-"))
    return monthrange(y, m)[1]


def to_utc_midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def month_name(month: str) -> str:
    """'2026-09' -> 'September'."""
    return date(int(month[:4]), int(month[5:]), 1).strftime("%B")
