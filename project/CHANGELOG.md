# Changelog

## Unreleased (`claude/keen-gates-abrugh`, on top of the clean-up)
- Bill details, parser 1.5, turned photos
- Unusual purchases by shop, repeated payments, busy months and shops, regular payments, insights
- Analytics page, filters, Excel export, duplicate question, `TESTING_REPORT.md`

## Unreleased (`cleanup-2026-12`)
- A9 passwords: 8 characters to 72 bytes, no more 500
- A5-A8 rate limits: spoof-proof IP, no lockout of the owner, bounded memory, sign-up / scan / suggest limits
- A11 health check says only ok/degraded, tolerant startup, 503 on database errors
- B8 expense dates limited to 2000-01-01 .. tomorrow (IST)
- B9 CSV export neutralises spreadsheet formulas
- B10 CORS without credentials
- A10 change password, log out everywhere, delete account, JSON export (API)
- A1-A2 demo data around today, automatic reset, write limits
- B7 amounts stored as whole paise, conversion script
- A12-A14 lock files, clean npm audit, CI with linters and Docker start
- B1, B5 parser 1.4 (shop names), second read only when unsure, photos shrunk in the browser
- B2, B6 better category model, offline retraining only
- B3 quick add, bank SMS, statement CSV, PDF bills
- B4 photo quota
- A3, A4, A10, A17 landing page, wake-up banner, settings, privacy page, installable app
- `OCR_TIMEOUT_S` in `backend/.env` works; text files are always read and written as UTF-8 (Windows)
- Documents rewritten: short README, setup, architecture, evaluation, API, how it works, real bills
