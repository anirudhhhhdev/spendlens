"""B5: does shrinking the photo in the browser before upload (frontend/src/lib/image.ts) hurt the reading?

    python -m experiments.client_resize --n 40

Takes development receipts that the rule changes at all, reads each one at full size and after the same resize
(Pillow stands in for the browser's canvas), and compares the fields. SROIE train split, not the test set.
"""
from __future__ import annotations

import argparse
import io
import json

from PIL import Image

from . import ROOT
from .receipts_eval import evaluate, select


def shrink(data: bytes) -> bytes | None:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    scale = min(1, max(2000 / max(im.size), 1000 / min(im.size)))
    if scale == 1:
        return None
    buf = io.BytesIO()
    im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    pairs = [(r, s) for r in select("sroie_train", 400, 11) if (s := shrink(r["image"]))][: a.n]
    cfg = {"preprocess": True, "dual": "auto", "psm": 6}
    res = {"dataset": "sroie_train (development)", "n": len(pairs), "variants": {}}
    for name, recs, tag in (("original", [r for r, _ in pairs], ""),
                            ("resized", [r | {"image": s} for r, s in pairs], "client2000")):
        s, _, _ = evaluate(recs, "sroie_train", cfg, progress=False, tag=tag)
        res["variants"][name] = {"total_exact": s["total"]["exact"], "date_exact": s["date"]["exact"],
                                 "merchant_close": s["merchant"]["partial"], "cer_mean": s["ocr"]["cer_mean"],
                                 "mean_upload_kb": round(sum(len(r["image"]) for r in recs) / len(recs) / 1024)}
    d = ROOT / "experiments" / "results" / "client_resize-sroie_train"
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
