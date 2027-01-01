# SpendLens

Photograph a printed Indian bill, check what was read, and see where the month's money went.

**[Open the app](https://spendlens-anirudh-ed2c.vercel.app)** · one-click demo, no account needed · the free server sleeps, so the first load can take about a minute

![Scanning a computer-generated bill: the photo, the fields that were read, and the saved expense](frontend/public/demo.gif)

*The bill in the animation is computer-generated. The demo account holds made-up expenses.*

## The problem

Paper bills are the part of spending that nobody types in. SpendLens reads the bill, shows what it is unsure about, and turns the saved
expenses into a clear picture of the month.

## What it does

- **Reads the bill:** shop, date, total, GST and items from a photo or PDF, plus address, GSTIN, bill number, CGST/SGST/IGST and
  discount. Unsure fields are marked, and you can tap a word on the bill to fill a field. Sideways and upside-down photos work too.
- **Works without a bill:** paste a bank or UPI SMS, import a bank statement (CSV), or type "120 chai".
- **Sorts into categories**, shows why, and says "not sure" instead of guessing.
- **Notices duplicates:** the same photo, bill number or amount is pointed out before it is saved twice.
- **Shows the month and the year:** budgets, pace, charts by day, week, month, category and shop, regular payments.
- **Adds rent and subscriptions by itself:** every week, month or year. The budget forecast counts them once instead of daily.
- **Points out the unusual, for *you*:** a large purchase, the same payment twice, a category or shop that jumped. Each alert lists its
  purchases. Unusual does not mean wrong, and with too little history it says so.
- **Your data stays yours:** export to CSV or Excel, download everything, stop storing photos, or delete the account.

## How accurate is it?

Honest answer: good enough to save typing, not good enough to skip checking.

| measured on | shop name | date | total |
|---|---|---|---|
| 200 **real** Malaysian receipts (SROIE test) | 45.5% exact, 75.5% recognisable | 77.0% | 65.5% |
| 100 **real** Indonesian receipts (CORD test) | not labelled | not labelled | 25.3% |
| 60 **computer-generated** Indian bills | 100% | 100% | 100% |

- **Accuracy on real Indian bills is not known yet.** No public labelled set exists. The computer-generated
  bills only show that the reader and the generator agree. [How to measure it](docs/REAL_RECEIPTS.md)
- Totals the app does not ask you to check were right 77.5% of the time on SROIE; the ones it flags, 28.6%.
- The category model is trained on made-up examples: 75.4% accuracy on shops and items it had never seen, and 93.9% for the 70.3% of
  cases where it is sure enough to suggest. An unknown shop name with no items is still hard: 42.9%.
- The unusual-purchase check was tested on simulated spending only: it found 85% of planted cases with 0.38 false alarms per month.

Everything measured, including what got worse: [MODEL_EVALUATION.md](MODEL_EVALUATION.md). Every figure
comes from a saved run in [`experiments/results/`](experiments/results).

## How it works

```mermaid
flowchart LR
  P[Photo or PDF] --> C[Clean up<br/>OpenCV] --> O[Read text<br/>Tesseract] --> X[Find fields<br/>rules] --> V[Check the sums<br/>and score each field]
  V --> K[Suggest a category<br/>TF-IDF + logistic regression] --> U[You check and save] --> M[(MongoDB)]
  M --> I[Alerts, insights, charts<br/>median / MAD rules]
```

- **Image processing:** resize, find and flatten the paper, grayscale, remove noise, straighten, adaptive threshold.
- **OCR:** Tesseract 5 on the app's own server; a second read or another direction only when the first is unsure.
- **Extraction:** readable rules, then the bill's own arithmetic as a check. What is not found stays empty.
- **Categories:** TF-IDF features of words and letter groups. **Complement Naive Bayes**, Multinomial Naive Bayes, a linear SVM and
  logistic regression were compared; logistic regression did best on the validation data and is the one in use.
- **Unusual spending:** a robust z-score (median and MAD) of your own amounts at that shop or in that category. IQR rules and an
  Isolation Forest were compared and did worse.

React 19 and TypeScript on Vercel, FastAPI in Docker on Render, MongoDB Atlas, all on free plans. No paid API, and no AI service sees a bill.

| document | what is in it |
|---|---|
| [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) | parts, folders and why it is built this way |
| [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md) | every field and rule, the database, what is stored and when it is deleted |
| [MODEL_EVALUATION.md](MODEL_EVALUATION.md) | all measurements |
| [TESTING_REPORT.md](TESTING_REPORT.md) | every scenario: expected, actual, pass or fail |
| [PROJECT_AUDIT.md](PROJECT_AUDIT.md), [SPENDLENS_PROGRESS.md](SPENDLENS_PROGRESS.md) | state of the project |
| [docs/API.md](docs/API.md), [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) | endpoints; explanation with interview questions |

## Run it on your computer

Needs Python 3.11+, Node 22, MongoDB and Tesseract. Full steps for Windows: [docs/SETUP.md](docs/SETUP.md)

```powershell
cd backend; pip install -r requirements-dev.txt; copy .env.example .env; uvicorn app.main:app --port 8002
cd frontend; npm install; npm run dev        # second terminal, then open http://localhost:5174
```

To put it online: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)

## Limits

- Printed bills in **English** and amounts in **rupees** only. No Hindi or regional scripts, no handwriting.
- Blurred photos fail: motion blur takes correct totals from 60% to 37% when mild and 0% when severe
  (30 real receipts, measured with parser 1.3).
- **Password reset by email** is built but needs a free email service. Until its key is set, the sign-in page says that there is no reset
  ([docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#password-reset-emails)).
- Recurring expenses are added when you next use the app, with their real dates: the free server sleeps and has no timer.
- Field confidence is a hand-made score, not a probability.
- Free hosting: the server sleeps after about 15 minutes without visitors, and reading a bill is slow on a
  fraction of a CPU. Rate limits are kept in memory, so they restart with the server.

## Screens

| Check a scan | Overview (demo data) | Analytics (demo data) | Phone |
|---|---|---|---|
| ![Bill beside the fields that were read](docs/screenshots/scan-review.png) | ![Monthly overview](docs/screenshots/overview.png) | ![Charts by month, category and shop](docs/screenshots/analytics.png) | ![Overview at 375 px](docs/screenshots/mobile-overview.png) |

## Tests

367 backend tests, 42 frontend tests, 8 browser journeys and 43 scenarios with expected and actual results
([TESTING_REPORT.md](TESTING_REPORT.md)). CI runs the first two on every push, plus the linters, a dependency audit and a start of the
production Docker image. Commands: [docs/SETUP.md](docs/SETUP.md#tests)

## Next

Accuracy on 30–50 real Indian bills, Hindi and regional scripts, and a queue so that several scans can run at once.

## More

[Experiments](experiments/README.md) · [Security audit](docs/AUDIT.md) · [December 2026 clean-up](docs/CLEANUP_2026-12.md)

MIT licence, see [LICENSE](LICENSE). The evaluation datasets keep their own licences ([data/README.md](data/README.md)) and are not included.
