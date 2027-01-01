# Technical documentation

How the parts behave in detail. Overview and reasons: [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) · Endpoints: [docs/API.md](docs/API.md) ·
Setup: [docs/SETUP.md](docs/SETUP.md) · Accuracy: [MODEL_EVALUATION.md](MODEL_EVALUATION.md)

## Reading a bill

1. **Upload.** JPG, PNG, WebP or PDF up to 8 MB. The browser shrinks photos first. The type is decided by content, not by name.
2. **Clean up** (OpenCV): turn by the camera's note, resize, find the paper and flatten it, grayscale, remove noise, straighten. An adaptive
   black-and-white version is made too. Nothing replaces the original while this runs.
3. **Read** (Tesseract 5, English, one uniform block of text). A second read of the black-and-white version happens only when the first has a mean
   confidence below 75. Below 55 the other directions are tried.
4. **Repair** typical misreads, such as `T0TAL` or `1,2O4.5O`. Every change is shown to the user.
5. **Find fields** with rules, then check the sums. A field below 0.6 confidence is marked for checking.
6. **Suggest a category**, or say "not sure" below 50%.
7. **The user checks and saves.** Nothing is stored as an expense before that.

If a value is not found it stays empty. When two amounts could both be the total, one is chosen and the other is named in a warning.

| field | how it is found |
|---|---|
| shop | a shop this user saved before, else a known chain, else the header line that looks most like a name |
| date, time | a labelled line wins; day first; future or impossible dates are refused |
| total | lines ranked by wording ("grand total" above "total" above "amount"); subtotals, tax, cash, change and the GST table are excluded |
| tax | CGST + SGST + IGST + cess, compared with subtotal and total |
| GSTIN | 15 characters with a valid state code **and check character**; one confusable character may be repaired |
| address, phone | the lines between the shop name and the bill's own data |
| bill number, discount, service charge, currency | labelled lines |
| items | name, quantity, unit price, amount; quantity × price is checked |

## Categories

Ten categories: Groceries, Food & Dining, Transport & Fuel, Shopping, Health, Bills & Utilities, Entertainment, Travel, Education, Other.
Text of the shop and items becomes TF-IDF features: whole words (1–2 at a time) and pieces of 2–4 characters, which survive OCR errors.
A logistic regression with class weights gives the probabilities, and temperature scaling corrects them. A category the user chose for a
shop always wins for that user. **Complement Naive Bayes** is trained and compared in every evaluation, but logistic regression did better
on the validation data, so that is what the app uses.

The model learns from corrections for everyone only offline (`python -m ml.retrain`), and only when its score does not fall.

## Unusual spending and insights

| what | rule |
|---|---|
| unusually large | z > 2.5 on the logarithm and at least 2.5 × the median, against 6 or more earlier purchases at the shop or in the category |
| same payment twice | same shop and amount (₹100 or more) within a day, unless that is a habit |
| category or month up | above every earlier month, at least 1.5 × and ₹500 more than usual, and beyond normal swings; needs 3 earlier months |
| busy shop | at least 2 × the usual visits and 6 more |
| regular payment | at least 3 payments at an even distance (weekly to yearly) with similar amounts |

With too little history nothing is flagged, and the page says how much is missing. Each alert and insight lists the purchases behind it. None of
this is advice, and unusual does not mean fraud. Two periods are compared only if recording had begun before the earlier one.

## Database

MongoDB. Every query contains the user's id from the signed token. Money is stored as whole paise.

| collection | holds | indexes |
|---|---|---|
| `users` | name, email, bcrypt password hash, settings | email (unique) |
| `expenses` | shop, `amount_paise`, date, category, payment method, items, bill details, fingerprint of the photo | user + date, user + category + date, user + shop |
| `budgets` | monthly limits | user + category (unique) |
| `merchant_overrides` | the category a user chose for a shop | user + shop (unique) |
| `category_feedback` | corrections, for offline training | date |
| `receipts.*` (GridFS) | photos of at most 250 kB | user |

## What is stored, and when it is deleted

| data | kept where | deleted |
|---|---|---|
| photo as uploaded | memory of the server while it is read | when the answer is sent; only a smaller copy is stored |
| smaller copy | database, unless switched off in Settings | with its expense, on "Remove", or after about 24 hours if never saved |
| text read from the bill | sent to the browser, not stored | with the request |
| fields, items, shop's address, phone and GSTIN, bill number | on the expense, only after the user presses Save | with the expense |
| fingerprint of the photo (SHA-256) | with the stored copy and on the expense, to notice the same photo again | with them |
| bank SMS and statements | memory only | with the request; only chosen rows are saved |
| everything of one user | | "Delete account" removes it from the database at once |

- Receipts are read on the app's own server. No OCR service, AI service or analytics company receives them.
- Logs contain the method, path, status and duration of a request: no query strings, no receipt text, no amounts. The web server's own access log
  is off because it would include search words.
- A card number is not looked for and not stored as a field. A bill's photo can show one, so photos can be switched off.
- MongoDB Atlas, Render and Vercel keep their own technical logs, and what they keep in backups is outside the app's control.

## Security

Bcrypt passwords; tokens that end when the password changes; limits on sign-in, sign-up, scans and suggestions; uploads checked by content, size and
pixels; exports that cannot run as spreadsheet formulas; settings and secrets only in environment variables. Production refuses to start
with a placeholder secret. Details and past findings: [docs/AUDIT.md](docs/AUDIT.md).

## Speed

Everything runs on a CPU. Reading takes most of the time: on 200 real receipts 2.15 s on average, three at a time on a 4-CPU machine. The free server has a tenth of
one CPU and is much slower: the old version took 14 s per scan, the new one has not been measured there yet. Photos are shrunk before upload, the second read happens
only when needed, and the category model loads once.

## Limits

See [README.md](README.md#limits). Settings: [`backend/app/config.py`](backend/app/config.py) and `backend/.env.example`.
