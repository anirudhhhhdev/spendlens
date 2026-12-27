"""Score a saved category model on the hand-written set (experiments/data/category_handwritten.csv).

    python -m experiments.category_check --model backend/ml/artifacts/category_model.joblib --label after

Writes experiments/results/category_handwritten-<label>/metrics.json and errors.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path

from app.categories import MODEL_CATEGORIES
from app.pipeline.lexicon import known_merchants
from app.services.classifier import CategoryModel, build_text
from app.utils import merchant_key
from ml.evaluate_classifier import save_production_model

from . import ROOT

DATA = ROOT / "experiments" / "data" / "category_handwritten.csv"


def evaluate(model: CategoryModel, rows: list[dict], known: set[str]) -> tuple[dict, list[dict]]:
    scored = []
    for r in rows:
        items = [i.strip() for i in r["items"].split(";") if i.strip()]
        p = model.predict(build_text(r["merchant"], items))
        top2 = sorted(range(len(p["probs"])), key=lambda i: -p["probs"][i])[:2]
        scored.append({**r, "predicted": p["top"], "confidence": round(p["p"], 3), "suggested": p["p"] >= model.threshold,
                       "correct": p["top"] == r["category"], "in_top2": r["category"] in [MODEL_CATEGORIES[i] for i in top2],
                       "known": merchant_key(r["merchant"]) in known})

    def summary(rs: list[dict]) -> dict:
        shown = [r for r in rs if r["suggested"]]
        mean = lambda xs, k: round(sum(x[k] for x in xs) / len(xs), 4) if xs else None  # noqa: E731
        return {"n": len(rs), "accuracy": mean(rs, "correct"), "top2_accuracy": mean(rs, "in_top2"),
                "coverage": mean(rs, "suggested"), "accuracy_when_suggested": mean(shown, "correct")}

    return {"all": summary(scored), "merchant_in_lexicon": summary([r for r in scored if r["known"]]),
            "merchant_unknown": summary([r for r in scored if not r["known"]])}, scored


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--set", choices=["first", "blind"], default="first")
    ap.add_argument("--without-overlap", action="store_true",
                    help="retrain the model's recipe without any December 2026 lexicon entry that also appears in the "
                         "scored rows, and score that instead (the honest number; the first lexicon is kept)")
    a = ap.parse_args()
    data = DATA if a.set == "first" else DATA.with_name("category_handwritten_blind.csv")
    rows = list(csv.DictReader(open(data, encoding="utf-8")))
    model = CategoryModel(a.model, auto_rebuild=False)
    if not model.ready:
        raise SystemExit(f"model not usable: {model.error}")
    if a.without_overlap:
        phrases = [p.strip() for r in rows for p in [r["merchant"], *r["items"].split(";")] if p.strip()]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.joblib"
            save_production_model(model.card["run_config"] | {"exclude": phrases}, {}, model.bundle["kind"],
                                  model.bundle["temperature"], model.threshold, path=path)
            model = CategoryModel(str(path), auto_rebuild=False)
    # "known" is judged by the lexicon as it was when this set was written, so before/after groups match
    known_file = DATA.with_name("lexicon_merchants_2026-12-26.txt")
    if not known_file.exists():
        known_file.write_text("\n".join(sorted({merchant_key(m) for m in known_merchants()})) + "\n", encoding="utf-8")
    known = set(known_file.read_text(encoding="utf-8").split("\n"))
    metrics, scored = evaluate(model, rows, known)
    out = ROOT / "experiments" / "results" / f"category_handwritten-{a.label}"
    out.mkdir(parents=True, exist_ok=True)
    meta = {"dataset": f"hand-written (not real transactions), {data.name}, {len(rows)} rows",
            "lexicon_entries_overlapping_these_rows":
            "removed before training" if a.without_overlap else "kept",
            "model_version": model.bundle["version"],
            "threshold": model.threshold, "kind": model.bundle["kind"]}
    (out / "metrics.json").write_text(json.dumps(meta | metrics, indent=2) + "\n", encoding="utf-8")
    with open(out / "errors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(scored[0]))
        w.writeheader()
        w.writerows(r for r in scored if not r["correct"])
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
