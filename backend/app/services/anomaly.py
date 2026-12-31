"""Unusually large purchases, one at a time (repeated payments, busy months and busy shops are in alerts.py).

A purchase is compared with this user's own last 180 days: with the other purchases at the same shop when there
are at least 6 of them, else with its category. Spending amounts are skewed (many small, a few large), so the
spread is measured on a logarithmic scale:

    z = 0.6745 * (ln x - median(ln)) / MAD(ln)         modified z-score, Iglewicz & Hoaglin 1993
    flagged when z > 2.5 AND x >= 2.5 x the median

- The median and the MAD (median absolute deviation) barely move when one huge purchase is added, so it cannot hide
  itself the way it does with a mean and a standard deviation.
- MIN_SPREAD keeps a shop with near-equal amounts from flagging tiny differences.
- A shop with 3 to 5 other purchases is too new for its own statistics, but a category flag is dropped when the
  amount is normal there (at most 1.5 x its median). Rent is far above the phone bill, yet the same every month.
- Fewer than 6 purchases in the category and at the shop: nothing is flagged, and the API says so.

Chosen with experiments/anomaly_compare.py (simulated spending): the earlier category-only rule, the IQR rule and an
Isolation Forest were compared. Unusual never means wrong or fraudulent; the UI words it as "worth a look".
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from ..money import WITH_PAISE, paise_of, to_rupees


@dataclass(frozen=True)
class AnomalyRule:
    z_threshold: float = 2.5
    min_ratio: float = 2.5
    min_history: int = 6
    window_days: int = 180
    shop_known: int = 3        # other purchases at a shop before its usual amount can veto a category flag
    shop_ratio: float = 1.5


RULE = AnomalyRule()
MIN_SPREAD = 0.1  # of the logarithm: amounts within about 10% of the median count as the same


@dataclass
class Stats:
    """What is normal for one user. Falsy until some category or shop has enough history to compare with."""
    category: dict[str, tuple[float, float]]
    shop: dict[str, list[float]]  # every amount paid at the shop

    def __bool__(self):
        return bool(self.category) or any(len(a) > RULE.min_history for a in self.shop.values())


def robust_stats(amounts: list[float], rule: AnomalyRule = RULE) -> tuple[float, float] | None:
    """(median amount, MAD of the logarithms), or None with too little history."""
    a = np.asarray([x for x in amounts if x > 0], dtype=float)
    if len(a) < rule.min_history:
        return None
    logs = np.log(a)
    med = float(np.median(logs))
    return float(np.exp(med)), max(MIN_SPREAD, float(np.median(np.abs(logs - med))))


def score(amount: float, stats: tuple[float, float]) -> tuple[float, float]:
    med, mad = stats
    return 0.6745 * float(np.log(amount / med)) / mad, amount / med


def is_anomaly(amount: float, stats: tuple[float, float] | None, rule: AnomalyRule = RULE) -> tuple[bool, float, float]:
    if not stats or amount <= 0:
        return False, 0.0, 0.0
    z, ratio = score(amount, stats)
    return (z > rule.z_threshold and ratio >= rule.min_ratio), z, ratio


def judge(category: str, shop: str, amount: float, stats: Stats, rule: AnomalyRule = RULE) -> dict | None:
    """The explanation if this purchase is unusual for the user, else None. `stats` includes the purchase itself."""
    others = list(stats.shop.get(shop, []))
    if amount in others:
        others.remove(amount)
    own = robust_stats(others, rule)
    if own:
        return explain(None, amount, own, rule) if is_anomaly(amount, own, rule)[0] else None
    cat = stats.category.get(category)
    if not is_anomaly(amount, cat, rule)[0]:
        return None
    if len(others) >= rule.shop_known and amount <= rule.shop_ratio * float(np.median(others)):
        return None
    return explain(category, amount, cat, rule)


def explain(category: str | None, amount: float, stats: tuple[float, float], rule: AnomalyRule = RULE) -> dict:
    """Plain-language reason + the numbers behind it (shown in the UI tooltip). category=None: compared with the shop."""
    z, ratio = score(amount, stats)
    med = stats[0]
    usual = f"your usual {category} spend" if category else "what you usually pay here"
    typical = f"A typical {category} expense" if category else "Your typical purchase at this shop"
    return {
        "z": round(z, 1), "ratio": round(ratio, 1), "median": round(med, 2),
        "reason": f"{ratio:.1f}× {usual}",
        "detail": (f"{typical} is ₹{med:,.0f}. This one is {ratio:.1f}× that "
                   f"(robust z = {z:.1f}; flagged above z {rule.z_threshold} and {rule.min_ratio:g}×)."),
        "rule": {"z_threshold": rule.z_threshold, "min_ratio": rule.min_ratio, "min_history": rule.min_history},
    }


def stats_of(rows, rule: AnomalyRule = RULE) -> Stats:
    """rows: (category, merchant_key, amount in rupees)."""
    by_category: dict[str, list[float]] = {}
    by_shop: dict[str, list[float]] = {}
    for category, shop, amount in rows:
        by_category.setdefault(category, []).append(amount)
        by_shop.setdefault(shop, []).append(amount)
    return Stats({c: st for c, a in by_category.items() if (st := robust_stats(a, rule))}, by_shop)


async def load_stats(db, user_id, days: int = RULE.window_days) -> Stats:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = db.expenses.aggregate([
        {"$match": {"user_id": user_id, "date": {"$gte": since}}},
        WITH_PAISE,
        {"$project": {"_id": 0, "category": 1, "merchant_key": 1, "_amount": 1}},
    ])
    return stats_of([(r["category"], r["merchant_key"], to_rupees(r["_amount"])) async for r in rows])


def annotate(expenses: list[dict], stats: Stats) -> list[dict]:
    """Adds an 'anomaly' dict to expenses that are unusual for the user (None otherwise)."""
    for e in expenses:
        e["anomaly"] = judge(e["category"], e["merchant_key"], to_rupees(paise_of(e, "amount")), stats)
    return expenses
