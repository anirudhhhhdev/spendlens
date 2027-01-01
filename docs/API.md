# API

Interactive version on your own computer: <http://127.0.0.1:8002/docs>. Errors look like
`{"detail": "text" | [{"loc", "msg"}], "status": 422}`. Everything except the lines marked *public* needs
`Authorization: Bearer <token>`. Amounts are rupees with two decimals; they are stored as whole paise.

| method | path | purpose |
|---|---|---|
| GET | `/api/health` | *public.* `{"status": "ok" or "degraded"}`, always HTTP 200. Details only in development or for `ADMIN_EMAILS` |
| GET | `/api/model` | *public.* Category model card, reader versions and the saved evaluation figures |
| GET | `/api/categories` | *public.* Categories and payment modes |
| POST | `/api/auth/register`, `/api/auth/login` | *public.* `{token, user}`. 429 with `Retry-After` after too many tries |
| POST | `/api/auth/demo` | *public.* Enter the shared demo account; it is rebuilt when older than 12 hours |
| GET, PATCH | `/api/auth/me` | the user; change settings such as storing photos |
| POST | `/api/auth/change-password`, `/api/auth/logout-all` | both end every other session |
| GET | `/api/auth/options` | public: `{"password_reset": true}` when the emails are set up |
| POST | `/api/auth/forgot-password`, `/api/auth/reset-password` | public: email a link (same answer for unknown emails), then `{token, new_password}` |
| GET | `/api/auth/export` | everything stored about the user, as JSON |
| DELETE | `/api/auth/me` | delete the account and all its data; needs the password |
| GET | `/api/status` | is text reading available |
| POST | `/api/receipts/scan` | photo or PDF → fields and bill details with confidence, items, checks, possible duplicates, category, words with boxes. 413 too large, 415 wrong type, 422 unreadable, 503 timeout |
| GET | `/api/receipts/usage` | stored photos in bytes and the limit |
| GET, DELETE | `/api/receipts/{id}`, image at `/api/receipts/{id}/image` | own photos only; an attached one cannot be discarded (409) |
| GET, POST | `/api/expenses` | list with `month, start, end, category, merchant, q, page, limit`; create. With `check_duplicates: true` a probable duplicate is refused with 409, `code: "possible_duplicate"` and the matches |
| POST | `/api/expenses/duplicates` | saved expenses that look like this one |
| GET | `/api/expenses/merchants` | the user's shops, for the filter |
| POST | `/api/expenses/bulk` | save up to 300 checked rows from an import |
| GET, PATCH, DELETE | `/api/expenses/{id}` | one expense; a changed category is remembered for that shop |
| GET | `/api/expenses/recent-merchants` | for quick add |
| GET | `/api/expenses/export` | the listed expenses: same filters as the list, `format=csv` or `xlsx` (with a summary sheet), `all_time=true` for everything; cells that a spreadsheet would run as a formula are neutralised |
| POST | `/api/import/sms`, `/api/import/csv` | drafts from bank messages or a statement. Nothing is saved; likely duplicates are marked |
| GET, POST, PATCH, DELETE | `/api/recurring`, `/api/recurring/{id}` | rules: `every` week, month or year, `next_date`, `active`. Due ones are added on the next request |
| GET, PUT, DELETE | `/api/budgets` | monthly limits with status and projection |
| GET | `/api/insights/overview` | one month: totals, average, comparison, pace, categories, recent, insights, unusual amounts and patterns, missing history |
| GET | `/api/insights/analytics` | `start, end` (at most two years): per day, week, month, category and shop, comparison, regular payments, insights with their purchases |
| POST | `/api/categories/suggest` | shop and items → category, confidence, reasons, or "not sure" |
| GET | `/api/categories/overrides` | the shops whose category you chose |
