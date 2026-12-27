"""B5: OCR time per receipt on ONE CPU core, always two reads vs a second read only when unsure.

    taskset -c 0 python -m experiments.scan_speed --n 24

Render's free plan has far less than one core, so read the ratio, not the seconds. Live numbers come from
experiments/live_latency.py.
"""
from __future__ import annotations

import argparse
import json
import os
import time

import cv2
from app.pipeline.ocr import run_ocr

from . import ROOT
from .receipts_eval import select


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=24)
    a = ap.parse_args()
    cores = len(os.sched_getaffinity(0))
    if cores != 1:
        raise SystemExit("run it on one core: taskset -c 0 python -m experiments.scan_speed")
    cv2.setNumThreads(1)
    recs = select("sroie_train", a.n, 5)
    out = {"dataset": "sroie_train", "n": len(recs), "cpu_cores": cores, "variants": {}}
    for name, dual in (("always_two_reads", True), ("second_read_when_unsure", "auto")):
        secs, reads = [], []
        for r in recs:
            t = time.perf_counter()
            reads.append(run_ocr(r["image"], dual=dual)["reads"])
            secs.append(time.perf_counter() - t)
        secs.sort()
        out["variants"][name] = {"mean_s": round(sum(secs) / len(secs), 2), "p50_s": round(secs[len(secs) // 2], 2),
                                 "p95_s": round(secs[int(0.95 * (len(secs) - 1))], 2),
                                 "mean_reads": round(sum(reads) / len(reads), 2)}
    d = ROOT / "experiments" / "results" / "scan_speed-one-core"
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["variants"]))


if __name__ == "__main__":
    main()
