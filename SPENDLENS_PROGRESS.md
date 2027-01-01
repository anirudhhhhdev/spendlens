# SpendLens progress

New session: read this file, then `PROJECT_AUDIT.md`, then `git status` and `git log`, then continue at "Next".

- **Stage:** 10 of 11 finished (roadmap in `PROJECT_AUDIT.md`). Stage 11, going live, waits for the owner.
- **Merged:** pull requests [2](https://github.com/anirudhhhhdev/spendlens/pull/2) and [3](https://github.com/anirudhhhhdev/spendlens/pull/3) are in `main` since 2026-12-31, on the owner's word.
- **Deployment:** Render runs the new code (`c961b98`), but `/api/health` says `degraded`: Atlas refuses the password. A new password worked twice on
  2026-12-31 (20:22 and 20:53 UTC) and was refused again within the hour. Probable cause: the owner's other apps use the same database user, and each
  new password for one of them locks out the rest. Remedy: a database user only for SpendLens (`docs/DEPLOYMENT.md`).
- **Open branch:** `claude/keen-gates-abrugh`: a clear 503 when the database refuses the login. Merging needs the owner's go-ahead.

## Finished
Bill details · duplicate check · unusual purchases and patterns · analytics and insights · date and shop filters, Excel export · dashboard and
analytics page · classifier comparison · turned photos · noise-removal measurement · tests and testing report · documents

## Pending
| what | needs |
|---|---|
| live API, live tests, live speed | owner: a database user only for SpendLens (`docs/DEPLOYMENT.md`) |
| accuracy on real Indian bills | 30-50 photos from the owner (`docs/REAL_RECEIPTS.md`) |
| converting live amounts to paise | owner's go-ahead, after the release |
| password reset by email | owner chooses a provider |

## Tests, 2026-12-30
Backend 322 passed, frontend 35 passed, browser 7 passed, accessibility check 0 problems, scenarios 41 of 42 (`TESTING_REPORT.md`).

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
1. Owner creates the database user `spendlens-app` and puts it into Render's `MONGO_URI`. 2. Check `/api/health`, demo, one scan, one import, analytics.
3. `python -m experiments.live_latency --api https://spendlens-api-kcqz.onrender.com --label after`.
