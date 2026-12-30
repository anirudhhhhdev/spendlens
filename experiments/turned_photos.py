"""Photos taken sideways or upside down: are they read, and does the extra step cost the others anything?

    python -m experiments.turned_photos

25 real receipts (SROIE train split) and 15 generated ones, each turned by 0, 90, 180 and 270 degrees.
Writes experiments/results/turned-photos/metrics.json.
"""
from __future__ import annotations

import io
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from . import ROOT

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "experiments" / "results" / "turned-photos"


def one(job: tuple[dict, int]) -> dict:
    from app.pipeline.ocr import run_ocr
    from app.pipeline.receipt import parse_lines
    from PIL import Image

    from .receipts_eval import label_total
    rec, angle = job
    want = label_total(rec["fields"]["total"])
    buf = io.BytesIO()
    Image.open(io.BytesIO(rec["image"])).convert("RGB").rotate(angle, expand=True).save(buf, "JPEG", quality=92)
    out: dict = {"angle": angle, "synthetic": rec["source"] == "synthetic"}
    for name, turn in (("before", False), ("after", True)):
        t = time.perf_counter()
        r = run_ocr(buf.getvalue(), turn=turn)
        got = parse_lines(r["lines"])["fields"]["total"]["value"]
        out[name] = {"ms": 1000 * (time.perf_counter() - t), "conf": r["mean_conf"], "turned": r["turned"],
                     "ok": want is not None and got is not None and abs(got - want) < 0.005}
    return out


def main() -> None:
    from .receipts_eval import select, synthetic_records
    recs = select("sroie_train", 25, 5) + synthetic_records(15, 55)
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(one, [(r, a) for r in recs for a in (0, 90, 180, 270)]))
    out: dict = {"receipts": len(recs)}
    for source, synthetic in (("real_sroie_train", False), ("synthetic", True)):
        out[source] = {}
        for angle in (0, 90, 180, 270):
            v = [r for r in rows if r["angle"] == angle and r["synthetic"] == synthetic]
            out[source][str(angle)] = {"n": len(v)} | {
                name: {"total_right": round(sum(r[name]["ok"] for r in v) / len(v), 4),
                       "mean_confidence": round(sum(r[name]["conf"] for r in v) / len(v), 1),
                       "seconds": round(sum(r[name]["ms"] for r in v) / len(v) / 1000, 2),
                       "turned": sum(bool(r[name]["turned"]) for r in v)} for name in ("before", "after")}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
