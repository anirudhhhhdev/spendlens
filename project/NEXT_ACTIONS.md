# Next actions, in order

1. A1/A2: move the seeding from `backend/scripts/seed.py` into `backend/app/services/demo.py`, dates relative to today, auto-reset when older than 12 h, write caps.
2. B7: amounts as integer paise + `backend/scripts/migrate_money.py` (dry run by default).
3. A12-A14: lock file, npm audit, CI.
4. B4-B6, then B2, B1, then the frontend phase.
