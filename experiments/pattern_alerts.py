"""How often do the pattern alerts (busier month, busier shop, repeated payment) fire, and do they find real changes?

    python -m experiments.pattern_alerts [--grid]

SYNTHETIC, like anomaly_compare.py. Each simulated user has seven months of dated purchases with steady habits; the
last month is judged. "steady" users changed nothing, so every alert is a false alarm. The other users changed one
thing in the last month: buying 2.5 times as often in one category, going to one shop 3 times as often, or paying
one amount twice. Limits were chosen with users 0-149 (--grid) and are scored with users 5000-5199.
Writes experiments/results/pattern-alerts/metrics.json.
"""
from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta

import numpy as np

from . import ROOT
from .anomaly_compare import MONTHLY, SHOPS

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "experiments" / "results" / "pattern-alerts"
START, MONTH = date(2026, 5, 1), "2026-11"
CHANGES = ("steady", "category", "shop", "repeat")
FREQUENT = [s for s in SHOPS if s[4] >= 0.7]


def simulate(seed: int, change: str) -> tuple[list, str]:
    """Rows of one user, and what changed: a category, a shop or "" (nothing)."""
    from app.services.ledger import Row
    rng, nrng = random.Random(seed), np.random.default_rng(seed)
    scale = rng.uniform(0.6, 1.8)
    target = rng.choice(FREQUENT)
    rows, n = [], 0

    def add(day, shop, category, amount):
        nonlocal n
        n += 1
        rows.append(Row(str(n), day, shop, shop, category, round(100 * amount)))

    for i in range((date(2026, 12, 1) - START).days):
        day = START + timedelta(days=i)
        last = f"{day:%Y-%m}" == MONTH
        for shop, category, middle, spread, weekly in SHOPS:
            if last and change == "category" and category == target[1]:
                weekly *= 2.5
            if last and change == "shop" and shop == target[0]:
                weekly *= 3
            for _ in range(nrng.poisson(weekly / 7)):
                amount = scale * middle * float(np.exp(rng.gauss(0, spread)))
                add(day, shop, category, round(amount / 5) * 5 if rng.random() < 0.7 else round(amount, 2))
        for k, (shop, category, amount) in enumerate(MONTHLY):
            if day.day == 3 + 4 * k:
                add(day, shop, category, scale * amount * (rng.uniform(0.8, 1.25) if shop == "electricity" else 1))
    if change == "repeat":
        r = rng.choice([r for r in rows if r.month == MONTH and r.paise >= 200_00])
        add(r.day, r.merchant, r.category, r.paise / 100)
        return rows, r.key
    return rows, {"category": target[1], "shop": target[0]}.get(change, "")


def score(users: range) -> dict:
    from app.services import alerts
    out: dict = {"users": len(users)}
    for change in CHANGES:
        kinds: dict[str, int] = {}
        found = total = 0
        for seed in users:
            rows, what = simulate(seed, change)
            got = alerts.find(rows, MONTH)
            total += len(got)
            for a in got:
                kinds[a["type"]] = kinds.get(a["type"], 0) + 1
            want = {"category": "category_increase", "shop": "merchant_activity", "repeat": "repeated"}.get(change)
            found += any(a["type"] == want and what in (a["transactions"][0]["category"], a["transactions"][0]["merchant"])
                         for a in got)
        out[change] = {"alerts_per_user": round(total / len(users), 2), "by_kind": dict(sorted(kinds.items()))}
        if change != "steady":
            out[change]["found"] = round(found / len(users), 3)
    return out


def grid() -> None:
    from app.services import alerts
    for ratio, swings, visits, extra in [(1.5, 0, 2, 4), (1.5, 1.5, 2, 5), (1.5, 2, 2, 5), (1.5, 2.5, 2, 6), (1.3, 2, 2, 6)]:
        alerts.INCREASE_RATIO, alerts.INCREASE_SWINGS, alerts.VISITS_RATIO, alerts.VISITS_EXTRA = ratio, swings, visits, extra
        s = score(range(150))
        print(ratio, swings, visits, extra, s["steady"], *(f"{c} {s[c]['alerts_per_user']} {s[c]['found']}" for c in CHANGES[1:]))


def main() -> None:
    if "--grid" in sys.argv:
        return grid()
    out = {"synthetic": True, "development": score(range(150)), "report": score(range(5000, 5200))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
