"""How well are the bill details (GSTIN, address, bill number, tax split, ...) read?

    python -m experiments.details_eval

Two sources, reported apart:
  synthetic  60 generated Indian bills with invented but valid GSTINs, tax splits, discounts and service charges.
             Seed 77 was used while writing the rules, seed 901 is scored for the report.
  real       SROIE receipts, which label only the address. Train split = development, test split = report.
             They are Malaysian, so GSTIN and CGST/SGST cannot be tested on them.
Writes experiments/results/details-parser15/metrics.json.
"""
from __future__ import annotations

import io
import json
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

from . import ROOT

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "experiments" / "results" / "details-parser15"
OCR = {"preprocess": True, "dual": "auto", "psm": 6}
N = 60


def norm(v) -> str:
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def same(key: str, got, want) -> bool:
    if key == "address":
        from rapidfuzz import fuzz
        return fuzz.ratio(norm(got), norm(want)) >= 80
    if isinstance(want, float):
        return abs(float(got) - want) < 0.005
    return norm(got) == norm(want)


def one_synthetic(job: tuple[int, int]) -> dict:
    seed, i = job
    from app.pipeline.receipt import parse_lines
    from ml.receipts_synth import SHOPS, make_detailed_receipt, render

    from .receipts_eval import cached_ocr
    rng = random.Random(seed * 1000 + i)
    lines, truth, want = make_detailed_receipt(rng, SHOPS[i % len(SHOPS)])
    buf = io.BytesIO()
    render(lines, rng).save(buf, "JPEG", quality=85)
    ocr = cached_ocr("synthetic_details", {"id": f"details-{seed}-{i:03d}", "image": buf.getvalue()}, OCR)
    p = parse_lines(ocr["lines_obj"])
    return {"want": want, "got": {k: v["value"] for k, v in p["details"].items()}, "total": truth.total,
            "total_got": p["fields"]["total"]["value"], "tax": truth.tax, "tax_got": p["fields"]["tax"]["value"],
            "units": [(it["qty"], it["price"], it["unit_price"]) for it in p["items"]]}


def score(rows: list[dict]) -> dict:
    def right(r, key):
        return r["got"][key] is not None and same(key, r["got"][key], r["want"][key])

    def share(flags):
        flags = list(flags)
        return round(sum(flags) / len(flags), 4) if flags else None

    out = {}
    for key in sorted({k for r in rows for k in r["got"]} - {"round_off", "other_tax"}):
        printed = [r for r in rows if key in r["want"]]
        absent = [r for r in rows if key not in r["want"]]
        out[key] = {"printed_on": len(printed),
                    "read_right": share(right(r, key) for r in printed),
                    "missed": sum(r["got"][key] is None for r in printed),
                    "wrong": sum(r["got"][key] is not None and not right(r, key) for r in printed),
                    "invented_when_not_printed": sum(r["got"][key] is not None for r in absent)}
    for key in ("total", "tax"):
        out[key] = {"printed_on": len(rows), "read_right": share(abs((r[f"{key}_got"] or 0) - r[key]) < 0.005 for r in rows)}
    return out


def addresses(dataset: str, n: int) -> dict:
    from app.pipeline.receipt import parse_lines

    from .receipts_eval import cached_ocr, select
    recs = [r for r in select(dataset, n, 0) if r["fields"].get("address")]
    got = [(parse_lines(cached_ocr(dataset, r, OCR)["lines_obj"])["details"]["address"]["value"], r["fields"]["address"])
           for r in recs]
    return {"dataset": dataset, "n": len(recs), "filled": round(sum(g is not None for g, _ in got) / len(got), 4),
            "recognisable": round(sum(g is not None and same("address", g, w) for g, w in got) / len(got), 4)}


def main() -> None:
    out: dict = {"parser": "1.5", "recognisable": "similarity of letters and digits at least 80 of 100"}
    with ProcessPoolExecutor(4) as pool:
        for name, seed in (("development", 77), ("report", 901)):
            out[f"synthetic_{name}"] = {"synthetic": True, "seed": seed, "n": N,
                                        "fields": score(list(pool.map(one_synthetic, [(seed, i) for i in range(N)])))}
    out["real_address_development"] = addresses("sroie_train", 150)
    out["real_address_report"] = addresses("sroie", 200)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
