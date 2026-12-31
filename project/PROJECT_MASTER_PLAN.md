# Master plan (December 2026 brief)

Phases, in order. An item is done when its test passes and the commit is pushed.

1. Auth and security: A5-A11, B8-B10
2. Demo account: A1, A2
3. Money as integer paise: B7 (code + migration script; the live migration needs the owner's approval)
4. Builds and CI: A12-A14
5. Storage, speed, retraining: B4, B5, B6
6. ML and parsing, measured before -> after: B2, B1
7. Frontend: A3, A4, A10 screens, B1 tap-to-fill, B2 chips, B3, B4/B5 screens, A17
8. Docs: A15, A16, A18, B11, README restructure
9. Merge, deploy, live verification (after the owner's go-ahead)

Rules from the brief: one commit per fix with a test; never invent a metric (every README number comes from
`experiments/results/`); label synthetic and hand-written data; no history rewriting; explain changes simply.
