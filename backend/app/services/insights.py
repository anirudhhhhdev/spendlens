"""Spending summaries, recurring payments and written insights. Each insight names the purchases behind it, and is
left out when the data does not support it. Plain functions over ledger rows, no database."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

from ..money import to_rupees
from ..utils import days_in_month, shift_month
from .alerts import SHOWN, rupees
from .ledger import Row

MIN_EXPENSES = 5          # fewer than this and there is nothing worth saying
CHANGE_SHARE, CHANGE_MIN = 0.25, 500_00
SMALL, SMALL_COUNT = 100_00, 10
PERIODS = [("weekly", 7, 1), ("every two weeks", 14, 2), ("monthly", 30, 4), ("every three months", 91, 8), ("yearly", 365, 15)]
AMOUNT_SPREAD = 0.35      # an electricity bill varies, groceries vary much more


def totals(rows: list[Row], key) -> dict:
    out: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        t = out[key(r)]
        t[0] += r.paise
        t[1] += 1
    return out


def summary(rows: list[Row], start: date, end: date) -> dict:
    total, days = sum(r.paise for r in rows), (end - start).days + 1
    top = max(rows, key=lambda r: r.paise, default=None)
    cats, shops = totals(rows, lambda r: r.category), totals(rows, lambda r: r.key)
    name = {r.key: r.merchant for r in rows}
    category = max(cats, key=lambda c: cats[c][0], default=None)
    shop = max(shops, key=lambda k: (shops[k][1], shops[k][0]), default=None)
    top_category = {"category": category, "total": to_rupees(cats[category][0]), "count": cats[category][1]} if rows else None
    return {
        "total": to_rupees(total), "count": len(rows), "days": days,
        "average": to_rupees(round(total / len(rows))) if rows else 0.0,
        "median": to_rupees(round(median(r.paise for r in rows))) if rows else 0.0,
        "per_day": to_rupees(round(total / days)),
        "highest": top.public() if top else None,
        "top_category": top_category,
        "top_merchant": {"merchant": name[shop], "total": to_rupees(shops[shop][0]), "count": shops[shop][1]} if rows else None,
    }


def _series(rows: list[Row], start: date, end: date, key, step) -> list[dict]:
    """Every day / week / month between start and end, the empty ones too."""
    t, out, d = totals(rows, key), [], start
    seen = set()
    while d <= end:
        k = key(Row("", d, "", "", "", 0))
        if k not in seen:
            seen.add(k)
            out.append({"key": k, "total": to_rupees(t[k][0]) if k in t else 0.0, "count": t[k][1] if k in t else 0})
        d += step
    return out


def daily(rows, start, end):
    return _series(rows, start, end, lambda r: r.day.isoformat(), timedelta(days=1))


def weekly(rows, start, end):
    """Weeks start on Monday; the key is that Monday."""
    return _series(rows, start, end, lambda r: (r.day - timedelta(days=r.day.weekday())).isoformat(), timedelta(days=1))


def monthly(rows, start, end):
    out = _series(rows, start, end, lambda r: r.month, timedelta(days=1))
    split = totals(rows, lambda r: (r.month, r.category))
    for m in out:
        m["by_category"] = {c: to_rupees(t[0]) for (month, c), t in split.items() if month == m["key"]}
    return out


def by_category(rows, before) -> list[dict]:
    now, prev = totals(rows, lambda r: r.category), totals(before, lambda r: r.category)
    return [{"category": c, "total": to_rupees(t[0]), "count": t[1], "previous": to_rupees(prev[c][0]) if c in prev else 0.0}
            for c, t in sorted(now.items(), key=lambda x: -x[1][0])]


def by_merchant(rows, limit: int = 12) -> list[dict]:
    now, name = totals(rows, lambda r: r.key), {r.key: r for r in rows}
    return [{"merchant": name[k].merchant, "category": name[k].category, "total": to_rupees(t[0]), "count": t[1],
             "average": to_rupees(round(t[0] / t[1]))}
            for k, t in sorted(now.items(), key=lambda x: -x[1][0])[:limit]]


# ---------- recurring ----------

def _next(last: date, length: int, typical: float) -> date:
    """The same day of a later month for monthly, quarterly and yearly payments; else the usual gap."""
    months = {30: 1, 91: 3, 365: 12}.get(length)
    if not months:
        return last + timedelta(days=round(typical))
    month = shift_month(f"{last:%Y-%m}", months)
    return date(int(month[:4]), int(month[5:]), min(last.day, days_in_month(month)))


def _regular(rows: list[Row], today: date) -> dict | None:
    """The rhythm of these payments, or None. Three payments at least, evenly spaced, for similar amounts."""
    per_day: dict[date, Row] = {}
    for r in rows:
        if r.day in per_day:
            return None  # twice a day is shopping, not a subscription
        per_day[r.day] = r
    days = sorted(per_day)
    if len(days) < 3:
        return None
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    typical = median(gaps)
    period = next((p for p in PERIODS if abs(typical - p[1]) <= p[2]), None)
    if period is None:
        return None
    label, length, slack = period
    if sum(abs(g - length) <= slack for g in gaps) < 0.75 * len(gaps):
        return None
    amounts = [per_day[d].paise for d in days]
    usual = median(amounts)
    if median(abs(a - usual) for a in amounts) > AMOUNT_SPREAD * usual / 2 or max(amounts) > (1 + 2 * AMOUNT_SPREAD) * usual:
        return None
    due = _next(days[-1], length, typical)
    if (today - days[-1]).days > length + 2 * slack + 3:
        return None  # it stopped
    last = per_day[days[-1]]
    return {"merchant": last.merchant, "category": last.category, "every": label, "amount": to_rupees(round(usual)),
            "same_amount": len(set(amounts)) == 1, "count": len(days), "last": days[-1].isoformat(), "next": due.isoformat(),
            "per_month": to_rupees(round(usual * 30.44 / length)),
            "transactions": [per_day[d].public() for d in days[::-1]][:SHOWN]}


def recurring(rows: list[Row], today: date) -> list[dict]:
    """Payments that come back at a steady pace. A shop as a whole first, else one repeated amount at the shop
    (a monthly Prime fee between ordinary Amazon orders)."""
    by_shop: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_shop[r.key].append(r)
    out = []
    for own in by_shop.values():
        found = _regular(own, today)
        if found:
            out.append(found)
            continue
        for paise, n in Counter(r.paise for r in own).items():
            if n >= 3 and (found := _regular([r for r in own if r.paise == paise], today)):
                out.append(found)
    return sorted(out, key=lambda r: -r["per_month"])


# ---------- insights ----------

def _insight(kind: str, text: str, rows: list[Row], **extra) -> dict:
    rows = sorted(rows, key=lambda r: -r.paise)
    return {"kind": kind, "text": text, "count": len(rows), "transactions": [r.public() for r in rows[:SHOWN]]} | extra


def write(rows: list[Row], before: list[Row], regular: list[dict], before_label: str) -> list[dict]:
    """`before` is the period of the same length just before this one; empty when nothing was recorded then."""
    if len(rows) < MIN_EXPENSES:
        return []
    out, total = [], sum(r.paise for r in rows)
    cats = totals(rows, lambda r: r.category)
    top = max(cats, key=lambda c: cats[c][0])
    spent, n = cats[top]
    out.append(_insight("top_category", f"{top} took {round(100 * spent / total)}% of your spending: {rupees(spent)} "
                        f"over {n} purchase{'s' if n > 1 else ''}.", [r for r in rows if r.category == top]))

    if len(before) >= MIN_EXPENSES:
        prev = totals(before, lambda r: r.category)
        changes = [(cats[c][0] - prev[c][0], c) for c in cats if c in prev and prev[c][1] >= 2 and cats[c][1] >= 2]
        for diff, c in (max(changes, default=(0, "")), min(changes, default=(0, ""))):
            if abs(diff) >= CHANGE_MIN and abs(diff) >= CHANGE_SHARE * prev[c][0]:
                word = "more" if diff > 0 else "less"
                out.append(_insight("category_up" if diff > 0 else "category_down",
                                    f"You spent {rupees(abs(diff))} {word} on {c} than in {before_label} "
                                    f"({rupees(cats[c][0])} against {rupees(prev[c][0])}).",
                                    [r for r in rows if r.category == c]))

    shops = totals(rows, lambda r: r.key)
    shop = max(shops, key=lambda k: (shops[k][1], shops[k][0]))
    if shops[shop][1] >= 3:
        own = [r for r in rows if r.key == shop]
        out.append(_insight("frequent_merchant", f"You bought from {own[0].merchant} most often: {len(own)} times, "
                            f"{rupees(shops[shop][0])} in all.", own))
    big = max(rows, key=lambda r: r.paise)
    if big.paise >= 0.1 * total:
        out.append(_insight("largest", f"Your largest purchase was {rupees(big.paise)} at {big.merchant}, "
                            f"{round(100 * big.paise / total)}% of the total.", [big]))
    if regular:
        month = sum(round(r["per_month"] * 100) for r in regular)
        names = ", ".join(r["merchant"] for r in regular[:3]) + (f" and {len(regular) - 3} more" if len(regular) > 3 else "")
        out.append({"kind": "recurring", "text": f"Regular payments come to about {rupees(month)} a month: {names}.",
                    "count": len(regular), "transactions": [r["transactions"][0] for r in regular[:SHOWN]]})
    small = [r for r in rows if r.paise < SMALL]
    if len(small) >= SMALL_COUNT:
        out.append(_insight("small_purchases", f"{len(small)} purchases under {rupees(SMALL)} added up to "
                            f"{rupees(sum(r.paise for r in small))}.", small))
    return out


def complete(ledger: list[Row], start: date, end: date) -> bool:
    """Whether recording had already begun when this period did. Someone who started half-way through it would
    otherwise seem to spend far more now. A tenth of the period (a day at least) is allowed for."""
    return bool(ledger) and min(r.day for r in ledger) <= start + timedelta(days=max(1, (end - start).days // 10))
