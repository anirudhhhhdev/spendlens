"""Unusual patterns across purchases. (One unusually large purchase: anomaly.py.)

    repeated           the same amount at the same shop twice within a day: maybe charged or entered twice
    category_increase  a category this month is above every earlier month and 1.5 x a usual month
    spending_increase  the same for everything together
    merchant_activity  far more visits to one shop than in a usual month

Every alert carries the purchases it is based on. A month is compared with earlier whole months, so a normal rent
paid a few days earlier is not an "increase". Needs 3 earlier months; until then history() says what is missing.
None of this means fraud or a mistake; the UI says "worth a look".
"""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import median

from ..money import to_rupees
from ..utils import month_name, shift_month
from .anomaly import RULE, Stats
from .ledger import Row

# The limits were chosen on simulated users: experiments/pattern_alerts.py
MONTHS_NEEDED = 3
MONTHS_COMPARED = 6
INCREASE_RATIO, INCREASE_MIN = 1.5, 500_00     # paise
INCREASE_SWINGS = 2.5
REPEAT_MIN = 100_00                            # two teas on one day are not worth an alert
REPEAT_HABIT = 4                               # the same amount on this many days, less than a week apart, is a habit
VISITS_RATIO, VISITS_EXTRA = 2, 6
SHOWN = 8                                      # purchases listed with an alert


def rupees(paise: float) -> str:
    from ..pipeline.normalise import inr
    return inr(round(paise / 100, 2)).removesuffix(".00")


def _alert(kind: str, title: str, detail: str, rows: list[Row]) -> dict:
    rows = sorted(rows, key=lambda r: -r.paise)
    return {"type": kind, "title": title, "detail": detail, "total": to_rupees(sum(r.paise for r in rows)), "count": len(rows),
            "transactions": [r.public() for r in rows[:SHOWN]]}


def earlier_months(rows: list[Row], month: str) -> list[str]:
    """Up to six whole months before `month`, starting no earlier than the first recorded purchase."""
    if not rows:
        return []
    first = min(r.month for r in rows)
    return [m for m in (shift_month(month, -i) for i in range(1, MONTHS_COMPARED + 1)) if m >= first]


def history(rows: list[Row], month: str, stats: Stats) -> dict:
    months = len(earlier_months(rows, month))
    message = None
    if months < MONTHS_NEEDED:
        left = MONTHS_NEEDED - months
        message = (f"Comparing months needs {MONTHS_NEEDED} earlier months of expenses; you have {months}. "
                   f"{left} more to go.")
    if not stats:
        message = ((message + " ") if message else "") + (f"Spotting an unusually large purchase needs {RULE.min_history} "
                                                          "expenses in a category.")
    return {"months": months, "months_needed": MONTHS_NEEDED, "message": message}


def repeated(rows: list[Row], month: str) -> list[dict]:
    groups: dict[tuple[str, int], list[Row]] = defaultdict(list)
    for r in rows:
        if r.paise >= REPEAT_MIN:
            groups[r.key, r.paise].append(r)
    out = []
    for same in groups.values():
        days = sorted({r.day for r in same})
        if len(days) >= REPEAT_HABIT and median((b - a).days for a, b in zip(days, days[1:])) < 7:
            continue
        same.sort(key=lambda r: r.day)
        pair = [r for a, b in zip(same, same[1:]) if (b.day - a.day).days <= 1 and b.month == month for r in (a, b)]
        pair = list({r.id: r for r in pair}.values())
        if pair:
            when = "on the same day" if len({r.day for r in pair}) == 1 else "within a day"
            out.append(_alert("repeated", f"{pair[0].merchant} {rupees(pair[0].paise)}, {len(pair)} times {when}",
                              "Check that you were not charged twice or that it was not added twice.", pair))
    return out


def _increase(rows: list[Row], month: str, months: list[str]) -> tuple[int, float] | None:
    """(this month, a usual month) when this month is clearly above every earlier one."""
    totals: dict[str, int] = defaultdict(int)
    for r in rows:
        totals[r.month] += r.paise
    now, before = totals[month], [totals[m] for m in months]
    usual = median(before)
    # how much a month swings by chance: few large purchases swing it far more than many small ones
    swing = math.sqrt(sum(r.paise ** 2 for r in rows if r.month in months) / len(months))
    if (usual > 0 and now > max(before) and now >= INCREASE_RATIO * usual and now - usual >= INCREASE_MIN
            and now - usual >= INCREASE_SWINGS * swing):
        return now, usual
    return None


def increases(rows: list[Row], month: str) -> list[dict]:
    months = earlier_months(rows, month)
    if len(months) < MONTHS_NEEDED:
        return []
    by_category: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_category[r.category].append(r)
    found = []
    for category, own in [(None, rows), *sorted(by_category.items())]:
        hit = _increase(own, month, months)
        if hit:
            now, usual = hit
            what = f"{category} spending" if category else "Total spending"
            found.append((now - usual, _alert(
                "category_increase" if category else "spending_increase", f"{what} is up in {month_name(month)}",
                f"{rupees(now)} so far, {now / usual:.1f}× a usual month ({rupees(usual)}) and more than in any of the "
                f"{len(months)} months before.", [r for r in own if r.month == month])))
    return [a for _, a in sorted(found, key=lambda f: -f[0])]


def merchant_activity(rows: list[Row], month: str) -> list[dict]:
    months = earlier_months(rows, month)
    if len(months) < MONTHS_NEEDED:
        return []
    visits: dict[str, dict[str, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        visits[r.key][r.month].append(r)
    out = []
    for by_month in visits.values():
        now, before = by_month.get(month, []), [len(by_month.get(m, [])) for m in months]
        usual = median(before)
        if len(now) >= VISITS_RATIO * usual and len(now) - usual > VISITS_EXTRA and len(now) > max(before):
            often = f"usually {usual:g} a month" if usual else "hardly any before"
            out.append(_alert("merchant_activity", f"{len(now)} purchases at {now[0].merchant} in {month_name(month)}",
                              f"That is more than usual for you ({often}).", now))
    return out


def find(rows: list[Row], month: str) -> list[dict]:
    """All alerts for `month`. `rows` should reach back at least six months."""
    rows = [r for r in rows if r.month <= month]
    return repeated(rows, month) + increases(rows, month) + merchant_activity(rows, month)
