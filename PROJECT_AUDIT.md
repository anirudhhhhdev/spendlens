# SpendLens project audit

Audited on 2026-12-30, on commit `a6207cb` (branch `cleanup-2026-12`), by reading the source, running every
test suite and calling the live site. The first table shows the state on that day; the roadmap at the
end shows what has been finished since.

## Where the project stood

Baseline on the day of the audit: backend 257 tests passed, frontend 27 passed, lint and build clean, 0 known
npm vulnerabilities, CI green. The app was already usable end to end on a local machine. The live API was not.

| Component | Actual Status | Problems | Required Work |
|---|---|---|---|
| Frontend | PARTIALLY COMPLETED | No analytics page. Dashboard has no average, no recent transactions and no written insights | Analytics page, dashboard additions |
| Backend | PARTIALLY COMPLETED | No date range or merchant filter, no insights endpoint, no Excel export | New endpoints and filters |
| Receipt Upload | COMPLETED | JPG, PNG, WebP and PDF, camera, preview, progress, size and pixel limits all work. No warning when the same bill is scanned twice | Duplicate check |
| Image Processing | COMPLETED | Boundary, perspective, deskew, contrast, denoise and threshold exist. Denoising always runs, even on a clean image | Measure whether it can be skipped on clean images |
| OCR | COMPLETED | Tesseract with a second read when unsure; CER and WER measured. English only | None needed; keep the measured limits visible |
| Field Extraction | PARTIALLY COMPLETED | Merchant, date, total, tax sum, payment and items only. No GSTIN, address, phone, bill number, time, subtotal, CGST/SGST/IGST split, discount, currency or unit price | Extract and show these details |
| NLP | COMPLETED | OCR text repair, amount and date normalising, known-merchant matching | None |
| Expense Classification | COMPLETED | TF-IDF with logistic regression, compared only with Complement NB and rules | Add Multinomial NB and Linear SVM to the comparison |
| Anomaly Detection | PARTIALLY COMPLETED | Only unusually large amounts per category | Repeated payments, category jumps, merchant activity, history messages |
| Analytics | PARTIALLY COMPLETED | One-month overview only. No weekly view, recurring payments or insights with their transactions | Analytics and insights endpoints |
| Database | COMPLETED | Whole paise, indexes, per-user data. Duplicates found on import but not on scan or manual entry | Duplicate check on every way in |
| Testing | COMPLETED | 257 + 27 + 5 browser tests. No single report that lists them against requirements | `TESTING_REPORT.md` |
| Deployment | BROKEN | The live API cannot sign in to its database (`bad auth`) since at least 2026-12-26 | The owner has to set a new `MONGO_URI` in Render |

## The eight questions

1. **What works?** Sign-up, demo account, scanning photos and PDFs, correction before saving, SMS and bank statement
   import, categories that learn from corrections, budgets, monthly overview, CSV export, account and photo deletion.
2. **What is partial?** Receipt details, unusual-spending alerts, analytics, dashboard, filters, export.
3. **What is missing?** Analytics page, written insights, recurring payments, duplicate warning on scans, Excel export,
   the wider model comparison, and the documents named in the brief.
4. **What is broken?** Only the live API's database sign-in. No broken feature was found in the code.
5. **What is experimental?** `experiments/` (OCR engine, model and preprocessing studies). None of it runs in the app.
6. **What needs optimising?** Free-server scan time is dominated by Tesseract. Preprocessing on clean images is the
   only step left that might be skipped; that needs a measurement first.
7. **What prevents running?** Nothing locally: `docs/SETUP.md` works. Live: the database password.
8. **What prevents deployment?** The same password, and the owner's go-ahead to merge, because merging to `main`
   redeploys the live app.

## Roadmap

| # | Work | Status |
|---|---|---|
| 1 | Receipt details: address, GSTIN, phone, bill number, time, subtotal, CGST/SGST/IGST, discount, currency, unit price | done: `pipeline/details.py` |
| 2 | Duplicate check for scans and manual entry | done: `services/duplicates.py` |
| 3 | Wider unusual-spending checks | done: `services/anomaly.py`, `services/alerts.py` |
| 4 | Analytics and insights, each with the transactions behind it | done: `services/insights.py`, `/api/insights/analytics` |
| 5 | Filters by date range and merchant; Excel export with a summary | done: shared filters, `services/export.py` |
| 6 | Dashboard additions and analytics page | done: `pages/Overview.tsx`, `pages/Analytics.tsx` |
| 7 | Classifier comparison with Multinomial NB and Linear SVM | done: logistic regression kept, see `MODEL_EVALUATION.md` |
| 8 | Preprocessing: measure skipping steps on clean images | done: measured, noise removal stays on |
| 9 | Tests for all of it and `TESTING_REPORT.md` | done: `experiments/acceptance.py` writes `TESTING_REPORT.md` |
| 10 | Documentation set, CI, draft pull request | done: draft pull request 3 |
| 11 | Deployment: needs the new database password and the owner's go-ahead | waiting for the owner |
