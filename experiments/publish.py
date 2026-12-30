"""Copy the headline receipt scores into the API, so the live Models page can show them.

    python -m experiments.publish

The Docker image holds only backend/, not experiments/results/. This writes backend/app/evaluations.json from
the runs named below; backend/tests/test_evaluations.py fails if the file and the results disagree.
"""
from __future__ import annotations

import json

from . import ROOT

OUT = ROOT / "backend" / "app" / "evaluations.json"
RUNS = {
    "receipts_real_sroie": ("sroie_main_parser15-20261230", "parser_1_5",
                            "Test receipts. One rule for totals (1.2) was added after an earlier run on them."),
    "receipts_real_sroie_dev": ("sroie_dev_parser15-20261230", "parser_1_5", "Receipts the rules were written against."),
    "receipts_real_cord": ("cord_main_parser15-20261230", "parser_1_5", "Indonesian receipts; only the total is labelled."),
    "receipts_synthetic_test": ("synthetic_main_parser15-20261230", "parser_1_5", "Clean generated Indian receipts."),
}


def build() -> dict:
    out = {}
    for key, (run, variant, note) in RUNS.items():
        m = json.loads((ROOT / "experiments" / "results" / run / "metrics.json").read_text(encoding="utf-8"))
        v, ds = m["variants"][variant], m["dataset"]
        out[key] = {
            "run_id": m["run_id"], "dataset": ds.get("title") or ds.get("name"), "synthetic": ds.get("synthetic"),
            "n": v.get("n_receipts"), "merchant_exact": (v.get("merchant") or {}).get("exact"),
            "merchant_close": (v.get("merchant") or {}).get("partial"), "date_exact": (v.get("date") or {}).get("exact"),
            "total_exact": (v.get("total") or {}).get("exact"), "cer": (v.get("ocr") or {}).get("cer_mean"),
            "parser_version": v.get("parser_version", "1.4"), "note": note}
    return out


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))
