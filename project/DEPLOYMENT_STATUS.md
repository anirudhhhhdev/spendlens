# Deployment status (no secret values here)

| piece | where | state |
|---|---|---|
| Repository | `github.com/anirudhhhhdev/spendlens` (old name `anirudhleetcode-max/spendlens` redirects) | work branch `claude/keen-gates-abrugh`, production branch `main` |
| Backend | Render web service `spendlens-api`, id `srv-dalfup67bikc7386hmdg`, Oregon, free, Docker, root `backend` | live at https://spendlens-api-kcqz.onrender.com ; auto-deploys `main` when `backend/` changes |
| Frontend | Vercel project `spendlens`, team `anirudh-ed2c`, root `frontend` | live at https://spendlens-anirudh-ed2c.vercel.app ; connected to GitHub (it reports on commits since 2026-12-26) |
| Database | MongoDB Atlas M0, cluster `aiml-production`, database `spendlens` | connected since 2027-01-01 with its own user `spendlens-app` (`readWrite` on `spendlens` only) |

Environment variable names on Render: `ENV`, `MONGO_URI`, `MONGO_DB`, `JWT_SECRET`, `CORS_ORIGINS`, `ADMIN_EMAILS`
(optional), `OCR_TIMEOUT_S` (optional). The frontend needs none; `frontend/vercel.json` rewrites `/api` to Render.

Last successful backend deploy: `5b85318`, 2027-01-01 10:30 UTC.
