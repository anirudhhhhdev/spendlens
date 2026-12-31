"""B5: when is the second OCR read worth its time?

Production read every photo twice (black-and-white and grayscale image) and kept the more confident read. On a
fraction of a CPU the two reads cannot really run in parallel, so this checks a cheaper rule: read one image
first and read the other only when Tesseract's mean confidence is below a limit.

    python -m experiments.second_read --dataset sroie_train --n 150 --seed 3

Both reads are made once and every rule is scored on them, so the comparison is exact.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
from app.pipeline.ocr import mean_conf, run_tesseract
from app.pipeline.preprocess import decode, preprocess
from app.pipeline.receipt import parse_lines

from . import ROOT
from .receipts_eval import cer, label_date, label_total, norm_text, select

LIMITS = (0, 60, 65, 70, 75, 80, 85, 101)  # 0: never a second read, 101: always (the old behaviour)


def read_both(rec: dict) -> dict:
    cv2.setNumThreads(1)
    p = preprocess(decode(rec["image"]))
    out = {}
    for name, img in (("binary", p.binary), ("gray", p.gray)):
        t = time.perf_counter()
        lines = run_tesseract(img)
        out[name] = {"lines": lines, "conf": mean_conf(lines), "s": time.perf_counter() - t}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="sroie_train")
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()
    recs = select(a.dataset, a.n, a.seed)
    with ThreadPoolExecutor(4) as pool:
        reads = list(pool.map(read_both, recs))
    table = []
    for first, other in (("binary", "gray"), ("gray", "binary")):
        for limit in LIMITS:
            row = {"first": first, "second_read_below": limit, "second_reads": 0, "tesseract_s": 0.0, "cer": 0.0}
            hits = {"merchant": [0, 0], "date": [0, 0], "total": [0, 0]}
            for rec, r in zip(recs, reads):
                pick, secs = r[first], r[first]["s"]
                if pick["conf"] < limit:
                    row["second_reads"] += 1
                    secs += r[other]["s"]
                    if r[other]["conf"] > pick["conf"]:
                        pick = r[other]
                row["tesseract_s"] += secs
                row["cer"] += cer(norm_text(" ".join(ln.text for ln in pick["lines"])), norm_text(" ".join(rec["gt_lines"])))
                f, lab = parse_lines(pick["lines"])["fields"], rec["fields"]
                for name, want, got in (("merchant", norm_text(lab["merchant"]) if lab.get("merchant") else None,
                                         norm_text(f["merchant"]["value"] or "")),
                                        ("date", label_date(lab.get("date")), f["date"]["value"]),
                                        ("total", label_total(lab.get("total")), f["total"]["value"])):
                    if want is not None:
                        hits[name][1] += 1
                        hits[name][0] += abs(got - want) < 0.005 if name == "total" and got is not None else got == want
            n = len(recs)
            row |= {k: round(v[0] / v[1], 4) if v[1] else None for k, v in hits.items()}
            row |= {"second_reads": round(row["second_reads"] / n, 4), "cer": round(row["cer"] / n, 4),
                    "tesseract_s": round(row["tesseract_s"] / n, 3)}
            table.append(row)
            print(row)
    out = ROOT / "experiments" / "results" / f"second_read-{a.dataset}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({"dataset": a.dataset, "n": len(recs), "seed": a.seed, "note":
        "tesseract_s: mean Tesseract time per receipt if the reads run one after the other, 4 receipts at a time on 4 CPUs",
        "rules": table}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
