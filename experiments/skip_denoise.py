"""Can noise removal be skipped on photos that are already clean?

    python -m experiments.skip_denoise

Reads the same receipts with and without NL-means noise removal and compares accuracy and time, for all photos and
for the ones whose measured noise is below a limit. Real receipts (SROIE train split, 90) and generated ones (30).
Writes experiments/results/skip-denoise/metrics.json.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from . import ROOT

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "experiments" / "results" / "skip-denoise"
LIMITS = (0.5, 1.0, 1.5, 2.0, 3.0)


def one(rec: dict) -> dict:
    import cv2
    from app.pipeline.ocr import run_ocr
    from app.pipeline.preprocess import decode, noise_sigma, resize_for_ocr
    from app.pipeline.receipt import parse_lines

    from .receipts_eval import cer, label_total, norm_text
    out = {"noise": round(noise_sigma(cv2.cvtColor(resize_for_ocr(decode(rec["image"])), cv2.COLOR_BGR2GRAY)), 2)}
    want = label_total(rec["fields"]["total"])
    truth = norm_text(" ".join(rec["gt_lines"])) if rec.get("gt_lines") else None
    for name, method in (("denoised", "nlmeans"), ("skipped", "none")):
        t = time.perf_counter()
        r = run_ocr(rec["image"], dual="auto", denoise=method)
        got = parse_lines(r["lines"])["fields"]["total"]["value"]
        out[name] = {"ms": 1000 * (time.perf_counter() - t),
                     "total_right": want is not None and got is not None and abs(got - want) < 0.005,
                     "cer": cer(norm_text(" ".join(ln.text for ln in r["lines"])), truth) if truth else None}
    return out


def summary(rows: list[dict]) -> dict:
    out: dict = {"n": len(rows)}
    for name in ("denoised", "skipped"):
        v = [r[name] for r in rows]
        cers = [x["cer"] for x in v if x["cer"] is not None]
        out[name] = {"total_right": round(sum(x["total_right"] for x in v) / max(1, len(v)), 4),
                     "cer": round(sum(cers) / len(cers), 4) if cers else None,
                     "ms_mean": round(sum(x["ms"] for x in v) / max(1, len(v)))}
    return out


def main() -> None:
    from .receipts_eval import select, synthetic_records
    out: dict = {"note": "three receipts at a time, one Tesseract thread each"}
    with ProcessPoolExecutor(3) as pool:
        for name, recs in (("real_sroie_train", select("sroie_train", 90, 0)), ("synthetic", synthetic_records(30, 77))):
            rows = list(pool.map(one, recs))
            noise = sorted(r["noise"] for r in rows)
            out[name] = {"synthetic": name == "synthetic", "all": summary(rows),
                         "noise_quartiles": [noise[len(noise) * q // 4] for q in (1, 2, 3)],
                         "noise_below": {str(x): summary([r for r in rows if r["noise"] < x]) for x in LIMITS}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
