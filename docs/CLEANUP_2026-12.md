# Clean-up December 2026

Branch `cleanup-2026-12`, started from `main` at `8ebe8ad` on 2026-12-19.

## Baseline (measured 2026-12-19, before any change)

| check | command | result |
|---|---|---|
| backend tests (local MongoDB 8.0.4, Tesseract 5.3.4, Python 3.13) | `cd backend && python -m pytest -q` | 129 passed, 1 warning (DecompressionBombWarning, expected by the test) |
| frontend unit tests | `cd frontend && npx vitest run` | 16 passed (4 files) |
| frontend build | `npm run build` | passes, main bundle 336.79 kB (104.26 kB gzip) |
| oxlint | `npx oxlint` | 6 warnings (5 `react(set-state-in-effect)`, 1 `react(only-export-components)`) |
| npm audit | `npm audit` | 7 vulnerabilities: 1 critical (vite / launch-editor), 4 high, 2 moderate |
| live API cold start | `curl https://spendlens-api-kcqz.onrender.com/api/health` after idle | 200 in 37.7 s |
| live API via Vercel, warm | `curl https://spendlens-anirudh-ed2c.vercel.app/api/health` | 200 in 0.75 s |
| live health body | same | exposes `ocr.cmd` = `/usr/bin/tesseract`, `dev_secret`, model error field; live Tesseract is 5.5.0 |

The GitHub names `anirudhhhhdev/spendlens` and `anirudhleetcode-max/spendlens` resolve to the same
repository (`git ls-remote` returns identical refs), i.e. GitHub redirects one to the other.

## Result, 2026-12-27

Everything below is on branch `cleanup-2026-12`. It is **not merged and not live yet**, and the money conversion has not been
run on the live database.

| ID | state | what changed | checked by |
|---|---|---|---|
| A1 | done | Demo data is made around today and rebuilt when older than 12 hours | `tests/test_demo.py` |
| A2 | done | 30 demo writes an hour, 10 demo photos, banner "Demo account – resets automatically" | `test_demo.py`, browser journey |
| A3 | done | Wakes the server on load, explains after 3 s, retries reads and sign-ins only | `api.test.ts`, `WakeBanner.test.tsx` |
| A4 | done | Public landing page, one-click demo, app under `/app`, old links redirect | browser journey |
| A5 | done | Visitor address taken from the entry the host adds, not from the caller | `test_rate_limits.py` |
| A6 | done | Growing delay of at most 60 s instead of locking the account | `test_rate_limits.py` |
| A7 | done | Limit counters have a maximum size and expire | `test_rate_limits.py` |
| A8 | done | Limits on sign-up, scans and suggestions, with a message and "type it in instead" | backend tests, unit test |
| A9 | done | Passwords from 8 characters to 72 bytes, no more server error | backend tests |
| A10 | partly | Change password, sign out everywhere, delete, export, privacy page. **No reset by email**: needs a provider | backend tests, browser journey |
| A11 | done | Health check shows only ok/degraded; the server starts without a database | backend tests, CI Docker job |
| A12 | done | Every Python package pinned in lock files | CI |
| A13 | done | `npm audit`: 7 problems → 0; Dependabot | CI |
| A14 | done | CI: ruff, oxlint without warnings (6 → 0), tests, build, audit, Docker start | CI |
| A15 | owner | Steps for a least-privilege database user in [DEPLOYMENT.md](DEPLOYMENT.md) | not checked: needs Atlas |
| A16 | done | All links point to `anirudhhhhdev/spendlens`; steps to check Vercel and Render | link check |
| A17 | partly | GIF, screenshots, link preview, installable app, short README. **No real bill photo** | axe-core on every page at 1280 and 375 px: 3 kinds of problem → 0 |
| A18 | done | [HOW_IT_WORKS.md](HOW_IT_WORKS.md) with 36 questions | read against the code |
| B1 | partly | Shop names 23.5% → 45.5% exact, tap a word to fill, other totals. **No real Indian test set**: [REAL_RECEIPTS.md](REAL_RECEIPTS.md) | `sroie_main_parser14-20261227` |
| B2 | done | Suggestions for 34.3% → 70.3% of the synthetic test, 89.9% → 93.9% of them right; two best guesses when unsure | `category_b2-20261226` |
| B3 | partly | Quick add, bank SMS, statement CSV, PDF bills. Recurring expenses (optional) not built | backend tests, browser journey |
| B4 | done | Smaller stored photos, 50 MB per account, meter and switch, storage report | backend tests |
| B5 | partly | Photo shrunk in the browser, second read only when unsure. **Live time not measured**: the API is down | `scan_speed-one-core`, `client_resize-sroie_train` |
| B6 | done | Online retraining removed; offline script that refuses a worse model | `test_retrain.py` |
| B7 | code done | Amounts stored as whole paise, script ready. **Not run on live data** | backend tests |
| B8 | done | Dates from 2000 to tomorrow (India) | backend tests |
| B9 | done | Exported cells cannot run as spreadsheet formulas | backend tests |
| B10 | done | CORS, start-up clean-up, labels, "not enough history" note, Models page shows its scores online | backend tests |
| B11 | done | Accuracy and its limits near the top of the README | – |

## Before → after

| | before | after | source |
|---|---|---|---|
| Backend tests | 129 | 257 | `pytest` |
| Frontend unit tests | 16 | 27 | `vitest` |
| Browser journeys | 3 | 5 | `e2e/` |
| oxlint warnings | 6 | 0 | `npx oxlint` |
| npm audit | 7 (1 critical) | 0 | `npm audit` |
| Seconds per receipt, one core | 2.18 | 1.93 | `scan_speed-one-core` |

Accuracy: [MODEL_EVALUATION.md](../MODEL_EVALUATION.md).

**What got worse:** date on the SROIE test 78.5% → 77.0%; GST on synthetic bills 96% → 88%; with shrunk photos, recognisable
shop names 92.5% → 87.5% on 40 receipts.
