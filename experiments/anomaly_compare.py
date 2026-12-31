"""Which rule finds unusual purchases best? Simulated spending with planted unusual purchases.

    python -m experiments.anomaly_compare

SYNTHETIC: no labelled real spending data exists for this project, so the scores say how the rules compare with
each other, not how often the app will be right for a real person. The simulated amounts are log-normal, which
suits a rule on a log scale; the Isolation Forest is told roughly how many to flag (3%), which suits it too.

Each simulated user has six months of purchases at usual shops (log-normal amounts), monthly bills with a fixed
amount (rent, internet) and 6 planted purchases, 3 to 8 times what is normal at that shop. Everything planted
is "unusual", everything else is not. Users 0-39 were used while choosing the rule, users 1000-1099 are scored.
Writes experiments/results/anomaly-compare/metrics.json.
"""
from __future__ import annotations

import json
import random
import sys
import time

import numpy as np

from . import ROOT

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "experiments" / "results" / "anomaly-compare"
SHOPS = [  # shop, category, median amount, spread of log(amount), purchases a week
    ("chai", "Food & Dining", 40, 0.3, 5), ("canteen", "Food & Dining", 120, 0.35, 3),
    ("restaurant", "Food & Dining", 700, 0.45, 0.8),
    ("grocer", "Groceries", 450, 0.5, 1.6),
    ("supermarket", "Groceries", 1800, 0.35, 0.5), ("cab", "Transport & Fuel", 220, 0.4, 1.8),
    ("petrol", "Transport & Fuel", 900, 0.3, 0.5), ("pharmacy", "Health", 350, 0.6, 0.4),
    ("online shop", "Shopping", 900, 0.7, 0.7),
    ("cinema", "Entertainment", 500, 0.35, 0.3)]
MONTHLY = [("landlord", "Bills & Utilities", 14000), ("internet", "Bills & Utilities", 799), ("phone", "Bills & Utilities", 299),
           ("electricity", "Bills & Utilities", 1300), ("gym", "Health", 1500), ("music", "Entertainment", 119)]
Row = tuple[str, str, float, bool]  # category, shop, amount, planted


def simulate(seed: int) -> list[Row]:
    rng = random.Random(seed)
    rows: list[Row] = []
    scale = rng.uniform(0.6, 1.8)
    for shop, category, median, spread, weekly in SHOPS:
        for _ in range(np.random.default_rng(seed * 31 + len(rows)).poisson(weekly * 26)):
            rows.append((category, shop, round(scale * median * float(np.exp(rng.gauss(0, spread))), 2), False))
    for shop, category, amount in MONTHLY:
        rows += [(category, shop, round(scale * amount * (rng.uniform(0.8, 1.25) if shop == "electricity" else 1), 2), False)
                 for _ in range(6)]
    for _ in range(6):
        shop, category, median, _, _ = rng.choice(SHOPS)
        rows.append((category, shop, round(scale * median * rng.uniform(3, 8), 2), True))
    return rows


def category_mad(rows: list[Row]) -> list[bool]:
    """The rule the app used until December 2026: category only, plain amounts, z > 3.5 and at least 2x the median."""
    stats = {}
    for c in {r[0] for r in rows}:
        a = np.array([r[2] for r in rows if r[0] == c])
        med = float(np.median(a))
        if len(a) >= 6:
            stats[c] = med, float(np.median(np.abs(a - med))) or max(1.0, 0.1 * med)
    return [c in stats and 0.6745 * (a - stats[c][0]) / stats[c][1] > 3.5 and a >= 2 * stats[c][0] for c, _, a, _ in rows]


def app_rule(rows: list[Row]) -> list[bool]:
    from app.services import anomaly
    stats = anomaly.stats_of([r[:3] for r in rows])
    return [anomaly.judge(c, m, a, stats) is not None for c, m, a, _ in rows]


def iqr(rows: list[Row], k: float = 3.0) -> list[bool]:
    limit = {}
    for c in {r[0] for r in rows}:
        a = [r[2] for r in rows if r[0] == c]
        q1, q3 = np.percentile(a, [25, 75])
        limit[c] = q3 + k * (q3 - q1) if len(a) >= 6 else np.inf
    return [a > limit[c] for c, _, a, _ in rows]


def isolation_forest(rows: list[Row]) -> list[bool]:
    """Features: log amount, and log amount minus the category and the shop median. Only large ones count."""
    from sklearn.ensemble import IsolationForest
    logs = np.log([r[2] for r in rows])
    med = {k: np.median([v for v, r in zip(logs, rows) if k in r[:2]]) for r in rows for k in r[:2]}
    X = np.array([[v, v - med[r[0]], v - med[r[1]]] for v, r in zip(logs, rows)])
    out = IsolationForest(n_estimators=100, contamination=0.03, random_state=0).fit_predict(X) == -1
    return [bool(o and x[2] > 0) for o, x in zip(out, X)]


RULES = {"earlier_category_rule": category_mad, "app_rule_shop_and_category_log": app_rule,
         "iqr_1_5": lambda r: iqr(r, 1.5), "iqr_3": iqr, "isolation_forest": isolation_forest}


def score(users: range) -> dict:
    data = [simulate(s) for s in users]
    out = {"users": len(data), "purchases": sum(map(len, data)), "planted": sum(r[3] for d in data for r in d), "rules": {}}
    for name, rule in RULES.items():
        t = time.perf_counter()
        flags = [rule(d) for d in data]
        ms = 1000 * (time.perf_counter() - t) / len(data)
        flags = [[bool(f) for f in fl] for fl in flags]
        tp = sum(f and r[3] for d, fl in zip(data, flags) for r, f in zip(d, fl))
        fp = sum(f and not r[3] for d, fl in zip(data, flags) for r, f in zip(d, fl))
        rent = sum(f and r[1] in {m[0] for m in MONTHLY} for d, fl in zip(data, flags) for r, f in zip(d, fl))
        p, rec = tp / max(1, tp + fp), tp / out["planted"]
        out["rules"][name] = {"precision": round(p, 4), "recall": round(rec, 4), "f1": round(2 * p * rec / max(1e-9, p + rec), 4),
                              "false_alarms_per_user_month": round(fp / len(data) / 6, 2),
                              "monthly_bills_flagged": rent, "ms_per_user": round(ms, 1)}
    return out


def main() -> None:
    out = {"synthetic": True, "development": score(range(40)), "report": score(range(1000, 1100))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
