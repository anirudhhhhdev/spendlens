# Blockers (need the owner)

| item | what is needed | what continues without it |
|---|---|---|
| **P0: live API is down** (seen 2026-12-26 20:57 UTC) | Atlas answers `bad auth : authentication failed`: the password in Render's `MONGO_URI` no longer matches the Atlas database user. The owner must put the right connection string into Render > spendlens-api > Environment | All development; live latency (B5) waits |
| B1 | Photos of 30-50 real Indian bills, personal details blurred | Everything else; the protocol and tools are prepared |
| A17 | One real bill photo for the main screenshot | Other screenshots |
| A10 | Email provider key, only if password reset is wanted | All other account features |
| Deploy | Go-ahead to merge `cleanup-2026-12` into `main` | All development |
| B7 | Go-ahead to run the paise migration on Atlas | Code, tests, dry run |
| GitHub PR | The session is attached under the repo's old name, so the API refuses to open a PR; pushing works | CI can run on branch pushes instead |
