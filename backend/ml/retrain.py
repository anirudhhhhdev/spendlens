"""Offline: fold user category corrections into the shared model, and ship it only if it is not worse (B6).

    python -m ml.retrain --from-db                 # reads category_feedback from MONGO_URI (read-only)
    python -m ml.retrain --file corrections.json   # [{"user_id", "merchant", "text", "category", "created_at"}, ...]
    ... --dry-run                                  # evaluate and report, write nothing

There is deliberately no API for this. Online retraining changed the model for every user without a
check, lived on Render's temporary disk, and let one person repeat a correction until it won. Here:

1. Votes, not rows. Each user has one vote per merchant (their latest). A merchant is used only when at
   least MIN_USERS different people corrected it and MIN_SHARE of them agree.
2. Evaluate first. The same recipe is trained with and without the corrections and both are scored on the
   held-out synthetic rows. Corrections about held-out merchants are left out of that comparison.
3. Refuse if the held-out macro-F1 is lower. Otherwise write a new versioned model and card, and a report in
   experiments/results/. Review the diff and commit it: git keeps every version, so rollback is a revert.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from app.categories import MODEL_CATEGORIES
from app.utils import merchant_key
from sklearn.metrics import accuracy_score, f1_score

from ml import dataset
from ml.evaluate_classifier import CARD, FACTORIES, save_production_model

MIN_USERS = 2
MIN_SHARE = 2 / 3
ROWS_PER_MERCHANT = 12  # the same weight as one merchant of the extended lexicon
RESULTS = Path(__file__).resolve().parents[2] / "experiments" / "results"


def aggregate(rows: list[dict], min_users: int = MIN_USERS, min_share: float = MIN_SHARE) -> list[dict]:
    """[{"merchant", "category", "texts", "users"}] for merchants enough different people agree on."""
    votes: dict[str, dict] = defaultdict(dict)  # merchant -> user -> their latest correction
    for r in sorted(rows, key=lambda r: str(r.get("created_at", ""))):
        key = merchant_key(r.get("merchant", ""))
        if key and r.get("category") in MODEL_CATEGORIES:
            votes[key][str(r["user_id"])] = r
    out = []
    for key, by_user in votes.items():
        category, n = Counter(r["category"] for r in by_user.values()).most_common(1)[0]
        if n >= min_users and n / len(by_user) >= min_share:
            texts = sorted({r.get("text") or r["merchant"] for r in by_user.values() if r["category"] == category})
            out.append({"merchant": key, "category": category, "texts": texts, "users": n})
    return sorted(out, key=lambda x: x["merchant"])


def to_samples(agreed: list[dict]) -> tuple[list[str], list[str]]:
    X, y = [], []
    for a in agreed:
        for i in range(ROWS_PER_MERCHANT):
            X.append(a["texts"][i % len(a["texts"])])
            y.append(a["category"])
    return X, y


def _score(kind: str, X, y, held: dict) -> dict:
    m = FACTORIES[kind]().fit(X, y)
    pred = np.asarray(m.predict(held["X"]))
    return {"macro_f1": round(float(f1_score(held["y"], pred, average="macro", labels=MODEL_CATEGORIES, zero_division=0)), 4),
            "accuracy": round(float(accuracy_score(held["y"], pred)), 4)}


def compare(agreed: list[dict], card: dict) -> dict:
    """The current recipe with and without the corrections, on rows neither has seen."""
    rc = card["run_config"]
    sp = dataset.build_splits(seed=rc["seed"], per_merchant=rc["per_merchant"], holdout_items=rc["holdout_items"],
                              extra=bool(rc.get("extra_lexicon")))
    held = {k: sp["val"][k] + sp["test"][k] for k in ("X", "y", "merchant")}
    names = [f" {merchant_key(m)} " for m in set(held["merchant"])]
    usable = [a for a in agreed if not dataset.overlaps(a["merchant"], names)]
    X, y = to_samples(usable)
    tr = sp["train"]
    return {"held_out_rows": len(held["X"]), "corrections_compared": len(usable),
            "before": _score(card["kind"], tr["X"], tr["y"], held),
            "after": _score(card["kind"], tr["X"] + X, tr["y"] + y, held)}


def retrain(rows: list[dict], dry_run: bool = False, model_path: Path | None = None, results: Path = RESULTS) -> dict:
    card_path = CARD if model_path is None else Path(str(model_path).replace(".joblib", ".card.json"))
    card = json.loads(card_path.read_text(encoding="utf-8"))
    agreed = aggregate(rows)
    report = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "correction_rows": len(rows),
              "distinct_users": len({str(r["user_id"]) for r in rows}), "min_users": MIN_USERS,
              "merchants_used": [{k: a[k] for k in ("merchant", "category", "users")} for a in agreed],
              "previous_version": card["version"], "shipped": False}
    if not agreed:
        return report | {"reason": f"no merchant was corrected the same way by {MIN_USERS} or more people"}
    report |= compare(agreed, card)
    if report["after"]["macro_f1"] < report["before"]["macro_f1"]:
        report["reason"] = "refused: worse on the held-out rows"
    elif dry_run:
        report["reason"] = "dry run"
    else:
        X, y = to_samples(agreed)
        note = {"note": f"{len(agreed)} merchants from user corrections added; held-out macro-F1 "
                        f"{report['before']['macro_f1']} -> {report['after']['macro_f1']}"}
        saved = save_production_model(card["run_config"], card["evaluation"] | note, card["kind"],
                                      card["calibration"]["temperature"], card["abstention"]["threshold"],
                                      extra_X=X, extra_y=y, feedback_rows=len(agreed), path=model_path)
        report |= {"shipped": True, "new_version": saved["version"]}
    out = results / f"category_retrain-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-db", action="store_true")
    src.add_argument("--file", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.file:
        rows = json.loads(a.file.read_text(encoding="utf-8"))
    else:
        import pymongo
        from app.config import get_settings
        s = get_settings()
        rows = list(pymongo.MongoClient(s.mongo_uri)[s.mongo_db].category_feedback.find({}))
    report = retrain(rows, a.dry_run)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["shipped"] or a.dry_run or "after" not in report else 1)


if __name__ == "__main__":
    main()
