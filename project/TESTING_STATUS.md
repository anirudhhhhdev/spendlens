# Testing status (branch `cleanup-2026-12`)

| when (UTC) | suite | result |
|---|---|---|
| 2026-12-27 | backend, `python -m pytest -q` (MongoDB 8.0.4, Tesseract, Python 3.13) | 257 passed |
| 2026-12-27 | frontend, `npx vitest run`; `npx oxlint --deny-warnings`; build | 27 passed; 0 warnings; ok |
| 2026-12-27 | browser journeys, `e2e/test_e2e.py` | 5 passed |
| 2026-12-27 | CI on `84ad505`: backend (Python 3.11), frontend, docker | passed |
| – | live site | not possible: API down |
