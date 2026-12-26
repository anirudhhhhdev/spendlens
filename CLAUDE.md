# SpendLens: notes for Claude Code sessions

Start here: read `project/SESSION_HANDOFF.md`, then `project/TASK_TRACKER.md`. Compare them with
`git status`, `git log` and the remote before trusting them, then resume the next task.

- Push after every commit. Update `project/` after each milestone.
- Ask the owner before merging to `main` (it redeploys the live API), running migrations on the live
  database, or anything paid or irreversible.
- Every number in the docs must come from a file in `experiments/results/`. Label synthetic data.

Commands:
- Backend tests (needs MongoDB on 27017 and Tesseract): `cd backend && python -m pytest -q -n 4`
- Frontend: `cd frontend && npm run build && npx vitest run && npx oxlint`
- Experiments: `python -m experiments.run --config experiments/configs/<name>.yaml` from the root
