# Testing status

Current results: `TESTING_REPORT.md` (written by `python -m experiments.acceptance`) and `SPENDLENS_PROGRESS.md`.

| when (UTC) | suite | result |
|---|---|---|
| 2027-01-01 | backend, frontend, browser on `claude/keen-gates-abrugh` | 331, 36 and 7 passed |
| 2027-01-01 | browser journeys on the live site (`5b85318`) | 7 of 7 passed |
| 2027-01-01 | browser journeys on the live site (`46dfae8`) | 6 of 7 passed; the seventh found the filter bug, fixed in pull request 7 |
| 2026-12-30 | backend, frontend, browser on `claude/keen-gates-abrugh` | 322, 35 and 7 passed |
| 2026-12-30 | CI on `3e6ae65`: backend (Python 3.11), frontend, docker | passed |
| 2026-12-27 | the same on `cleanup-2026-12` | 257, 27 and 5 passed; CI passed |
