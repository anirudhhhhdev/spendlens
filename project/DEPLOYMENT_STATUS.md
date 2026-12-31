# Deployment status (no secret values here)

| piece | where | state |
|---|---|---|
| Repository | `github.com/anirudhhhhdev/spendlens` (old name `anirudhleetcode-max/spendlens` redirects) | work branch `cleanup-2026-12`, production branch `main` |
| Backend | Render web service `spendlens-api`, id `srv-dalfup67bikc7386hmdg`, Oregon, free, Docker, root `backend` | live at https://spendlens-api-kcqz.onrender.com ; auto-deploys `main` when `backend/` changes |
| Frontend | Vercel project `spendlens`, team `anirudh-ed2c`, root `frontend` | live at https://spendlens-anirudh-ed2c.vercel.app ; connected to GitHub (it reports on commits since 2026-12-26) |
| Database | MongoDB Atlas M0, database `spendlens` | **login refused since some time after 2026-12-19: `bad auth`**, still so on 2026-12-27 06:15 UTC (see BLOCKERS.md) |

Environment variable names on Render: `ENV`, `MONGO_URI`, `MONGO_DB`, `JWT_SECRET`, `CORS_ORIGINS`, `ADMIN_EMAILS`
(optional), `OCR_TIMEOUT_S` (optional). The frontend needs none; `frontend/vercel.json` rewrites `/api` to Render.

Last successful backend deploy: `b116ddb`, 2026-11-27.
