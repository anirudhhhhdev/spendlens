# Next actions, in order

1. Owner: put a working `MONGO_URI` into Render (docs/DEPLOYMENT.md, first section).
2. Measure the live scan time of the old version: `python -m experiments.live_latency --api https://spendlens-api-kcqz.onrender.com --label before`.
3. Owner's go-ahead: merge pull request 2 (`cleanup-2026-12`) into `main`, then pull request 3. Watch the Render deploy and check `/api/health`, the demo, one scan, one import.
4. `live_latency ... --label after`; put both numbers into MODEL_EVALUATION.md.
5. Owner's go-ahead: `scripts/migrate_money.py`, dry run first.
6. Real bills (docs/REAL_RECEIPTS.md), then improve the largest error group on the development half.
