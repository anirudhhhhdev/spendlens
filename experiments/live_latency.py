"""Measure POST /api/receipts/scan on the deployed app, as a user would feel it (B5).

    python -m experiments.live_latency --api https://spendlens-api-kcqz.onrender.com --label before --runs 5

Signs in to the public demo account, scans the three sample receipts in turn and discards every scan again, so
nothing is left behind. The first health request tells whether the server was asleep. Writes
experiments/results/live_latency-<label>/metrics.json. Do not run it often: Render's free hours are shared.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime

import httpx

from . import ROOT

SAMPLES = sorted((ROOT / "samples").glob("*.jpg"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--runs", type=int, default=5)
    a = ap.parse_args()
    with httpx.Client(base_url=a.api, timeout=180) as c:
        t = time.perf_counter()
        c.get("/api/health").raise_for_status()
        wake = time.perf_counter() - t
        r = c.post("/api/auth/login", json={"email": "demo@spendlens.app", "password": "demo1234"})
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        rows = []
        for i in range(a.runs):
            f = SAMPLES[i % len(SAMPLES)]
            data = f.read_bytes()
            t = time.perf_counter()
            r = c.post("/api/receipts/scan", files={"file": (f.name, data, "image/jpeg")})
            total = time.perf_counter() - t
            r.raise_for_status()
            body = r.json()
            rows.append({"file": f.name, "upload_kb": round(len(data) / 1024), "total_s": round(total, 2),
                         "server_ocr_s": round(body["ocr"]["ms"] / 1000, 2), "timing_ms": body["ocr"].get("timing_ms"),
                         "reads": body["ocr"].get("reads")})
            print(rows[-1], flush=True)
            if body.get("receipt_id"):
                c.delete(f"/api/receipts/{body['receipt_id']}")
    totals = sorted(r["total_s"] for r in rows)
    out = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "api": a.api,
           "first_request_s": round(wake, 1), "server_was_asleep": wake > 5, "runs": rows,
           "scan_total_s": {"min": totals[0], "median": totals[len(totals) // 2], "max": totals[-1]}}
    d = ROOT / "experiments" / "results" / f"live_latency-{a.label}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(out["first_request_s"], out["scan_total_s"])


if __name__ == "__main__":
    main()
