# SpendLens progress

New session: read this file, then `PROJECT_AUDIT.md`, then `git status` and `git log`, then continue at "Next".

- **Stage:** 10 of 11 finished (roadmap in `PROJECT_AUDIT.md`). Stage 11, going live, waits for the owner.
- **Branch:** `claude/keen-gates-abrugh`, draft [pull request 3](https://github.com/anirudhhhhdev/spendlens/pull/3), stacked on
  `cleanup-2026-12` ([pull request 2](https://github.com/anirudhhhhdev/spendlens/pull/2)). Neither is merged.
- **Deployment:** live API down since at least 2026-12-26 (`bad auth` from Atlas). Nothing of this branch is live.

## Finished
Bill details · duplicate check · unusual purchases and patterns · analytics and insights · date and shop filters, Excel export · dashboard and
analytics page · classifier comparison · turned photos · noise-removal measurement · tests and testing report · documents

## Pending
| what | needs |
|---|---|
| live API, live tests, live speed | owner: new `MONGO_URI` in Render (`docs/DEPLOYMENT.md`), then the go-ahead to merge |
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
1. Owner sets the password, says "merge". 2. Merge pull request 2, then 3. 3. Check the Render deploy, `/api/health`, demo, one scan,
one import. 4. `experiments/live_latency.py`.
