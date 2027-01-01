# SpendLens progress

New session: read this file, then `PROJECT_AUDIT.md`, then `git status` and `git log`, then continue at "Next".

- **Stage:** all 11 stages finished (roadmap in `PROJECT_AUDIT.md`). The app is live.
- **Merged:** pull requests [2](https://github.com/anirudhhhhdev/spendlens/pull/2), [3](https://github.com/anirudhhhhdev/spendlens/pull/3),
  [6](https://github.com/anirudhhhhdev/spendlens/pull/6) and [7](https://github.com/anirudhhhhdev/spendlens/pull/7) are in `main`, on the owner's word.
- **Deployment:** Render runs `5b85318` since 2027-01-01 10:30 UTC and `/api/health` says `ok`. The app has its own Atlas user `spendlens-app`
  (`readWrite` on the database `spendlens` only), so a new password for another app no longer locks it out.
- **Live test, 2027-01-01:** all 7 browser journeys pass on the live site: scan, budgets, import, settings, account deletion, demo, analytics, exports.
- **Library updates, 2027-01-01:** Dependabot's pull requests 4 and 5 merged (13 website packages, among them TypeScript 7 and the fonts; GitHub's
  actions). Tested together before the merge, and all 7 browser journeys pass on the live site afterwards.
- **Password reset by email and recurring expenses, 2027-01-01:** merged ([10](https://github.com/anirudhhhhdev/spendlens/pull/10)) and live since
  11:35 UTC (`c7e9d72`). All 8 browser journeys pass on the live site. Password reset is switched off there until the email service is set;
  it was tried in a browser with a stand-in for that service, and no real email has been sent yet.
- **Open work:** the owner sets up the email service (`docs/DEPLOYMENT.md`, "Password reset emails"), then one real reset on the live site.

## Finished
Bill details · duplicate check · unusual purchases and patterns · analytics and insights · date and shop filters, Excel export · dashboard and
analytics page · classifier comparison · turned photos · noise-removal measurement · tests and testing report · documents

## Pending
| what | needs |
|---|---|
| accuracy on real Indian bills | 30-50 photos from the owner (`docs/REAL_RECEIPTS.md`) |
| converting live amounts to paise | owner's go-ahead, after the release |
| password reset emails | owner: a free Brevo account and its key in Render |

## Tests, 2027-01-01
Backend 367 passed, frontend 42 passed, browser 8 passed, scenarios 42 of 43 (`TESTING_REPORT.md`). Accessibility check 0 problems (2026-12-30).
Live scan: median 14.15 s before, 10.66 s now (`live_latency-before`, `live_latency-after`).

## Known problems
- One scenario fails: Tesseract misreads the date on one generated bill. The app leaves it open and says so.
- Trying other directions makes unsure upright scans slower: 1.82 -> 2.15 s on average.

## Decisions
| decision | why |
|---|---|
| logistic regression stays, not Complement Naive Bayes | better on validation: macro-F1 0.651 against 0.602 |
| robust z-score on logarithms, shop before category | F1 0.762 against 0.711 for an Isolation Forest (simulated), and it can explain itself |
| noise removal always on | skipping it on clean photos lost 5 points of correct totals |
| Uvicorn's access log off | it printed search words |
| duplicates are a question, never a block | two equal payments can be real |

## Files of this work
`backend/app/pipeline/{details,extract,ocr}.py`, `backend/app/services/{ledger,anomaly,alerts,insights,duplicates,export}.py`,
`backend/app/routers/{expenses,insights,receipts}.py`, `frontend/src/pages/{Overview,Expenses,Scan,Analytics}.tsx`,
`frontend/src/components/{DuplicateGuard,BillDetailsFields,Purchases,Columns}.tsx`, `experiments/{acceptance,anomaly_compare,pattern_alerts,turned_photos,skip_denoise}.py`

## Next
1. Real bills for an honest accuracy figure (`docs/REAL_RECEIPTS.md`). 2. Paise conversion, dry run first, on the owner's go-ahead.
