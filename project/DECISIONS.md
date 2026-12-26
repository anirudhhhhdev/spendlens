# Decisions

| date | decision | why |
|---|---|---|
| 2026-12-19 | Client IP = right-most `X-Forwarded-For` entry (`TRUSTED_PROXY_HOPS`, 1 in production) | Measured live: the left-most entry is whatever the caller sends. Render's docs do not describe the header |
| 2026-12-19 | Per-IP limits generous, tight limits per email or user | Browser traffic reaches Render through Vercel's shared addresses |
| 2026-12-19 | `/api/health` always answers 200 | A database outage must not make Render restart a healthy server |
| 2026-12-26 | Continuity files live in `project/`, only `CLAUDE.md` at the root | Keeps the public repo's front page tidy |
| 2026-12-26 | No keep-alive pinger | Render gives 750 free hours a month per workspace, shared by four APIs |
