# Clean-up December 2026: baseline and progress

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
