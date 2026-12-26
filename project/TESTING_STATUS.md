# Testing status

| when (UTC) | suite | result |
|---|---|---|
| 2026-12-26 | backend, `python -m pytest -q -n 4` (MongoDB 8.0.4, Tesseract, Python 3.13) | 176 passed |
| 2026-12-19 | frontend, `npx vitest run` | 16 passed |
| 2026-12-19 | `npx oxlint` | 6 warnings (A14) |
| 2026-12-19 | `npm audit` | 7 issues, 1 critical (A13) |
