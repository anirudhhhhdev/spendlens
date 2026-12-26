# Changelog

## Unreleased (`cleanup-2026-12`)
- A9 passwords: 8 characters to 72 bytes, no more 500
- A5-A8 rate limits: spoof-proof IP, no lockout of the owner, bounded memory, sign-up / scan / suggest limits
- A11 health check says only ok/degraded, tolerant startup, 503 on database errors
- B8 expense dates limited to 2000-01-01 .. tomorrow (IST)
- B9 CSV export neutralises spreadsheet formulas
- B10 CORS without credentials
- A10 change password, log out everywhere, delete account, JSON export (API)
