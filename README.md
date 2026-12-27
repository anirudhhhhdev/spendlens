# SpendLens

Photograph a printed Indian bill, check what was read, and see where the month's money went.

**[Open the app](https://spendlens-anirudh-ed2c.vercel.app)** · one-click demo, no account needed · the free server sleeps, so the first load can take about a minute

![Scanning a computer-generated bill: the photo, the fields that were read, and the saved expense](frontend/public/demo.gif)

*The bill in the animation is computer-generated. The demo account holds made-up expenses.*

## What it does

- **Reads the bill:** shop, date, total, GST and items from a photo or PDF. Fields it is unsure about are
  marked, and you can tap a word on the bill to fill a field.
- **Works without a bill:** paste a bank or UPI SMS, import a bank statement (CSV), or type "120 chai".
- **Sorts into categories**, shows why, and says "not sure" instead of guessing.
- **Shows the month:** pace against last month, budgets with a projection, amounts unusual *for you*.
- **Your data stays yours:** export everything, stop storing photos, or delete the account.

## How accurate is it?

Honest answer: good enough to save typing, not good enough to skip checking.

| measured on | shop name | date | total |
|---|---|---|---|
| 200 **real** Malaysian receipts (SROIE test) | 45.5% exact, 75.5% recognisable | 77.0% | 60.5% |
| 100 **real** Indonesian receipts (CORD test) | not labelled | not labelled | 25.3% |
| 60 **computer-generated** Indian bills | 100% | 100% | 100% |

- **Accuracy on real Indian bills is not known yet.** No public labelled set exists. The computer-generated
  bills only show that the reader and the generator agree. [How to measure it](docs/REAL_RECEIPTS.md)
- Totals the app does not ask you to check were right 70.6% of the time on SROIE; the ones it flags, 27.7%.
- The category model is trained on made-up examples. On a hand-written list of 60 shops it had not seen it
  suggested a category for 91.7%, and 93.3% of all its first choices were right. An unknown shop name with
  no items is still hard: 42.9% on the synthetic test.

Before-and-after numbers, including what got worse: [docs/EVALUATION.md](docs/EVALUATION.md). Every figure
comes from a saved run in [`experiments/results/`](experiments/results).

## How it works

```mermaid
flowchart LR
  P[Photo or PDF] --> C[Clean up<br/>OpenCV] --> O[Read text<br/>Tesseract] --> X[Find fields<br/>rules] --> V[Check the sums<br/>and score each field]
  V --> K[Suggest a category<br/>TF-IDF + logistic regression] --> U[You check and save] --> M[(MongoDB)]
```

React on Vercel, FastAPI in Docker on Render, MongoDB Atlas, all on free plans.
[Architecture and design choices](docs/ARCHITECTURE.md) · [How it works, with interview questions](docs/HOW_IT_WORKS.md) · [API](docs/API.md)

## Run it on your computer

Needs Python 3.11+, Node 22, MongoDB and Tesseract. Full steps for Windows: [docs/SETUP.md](docs/SETUP.md)

```powershell
cd backend; pip install -r requirements-dev.txt; copy .env.example .env; uvicorn app.main:app --port 8002
cd frontend; npm install; npm run dev        # second terminal, then open http://localhost:5174
```

## Limits

- Printed bills in **English** and amounts in **rupees** only. No Hindi or regional scripts, no handwriting.
- Blurred photos fail: motion blur takes correct totals from 60% to 37% when mild and 0% when severe
  (30 real receipts, measured with parser 1.3).
- There is **no password reset**: a forgotten password cannot be recovered. Sending email needs a provider.
- Field confidence is a hand-made score, not a probability.
- Free hosting: the server sleeps after about 15 minutes without visitors, and reading a bill is slow on a
  fraction of a CPU. Rate limits are kept in memory, so they restart with the server.

## Screens

| Check a scan | Overview (demo data) | Phone |
|---|---|---|
| ![Bill beside the fields that were read](docs/screenshots/scan-review.png) | ![Monthly overview](docs/screenshots/overview.png) | ![Overview at 375 px](docs/screenshots/mobile-overview.png) |

## Tests

256 backend tests, 27 frontend tests and 5 browser journeys. CI runs the first two on every push, plus the
linters, a dependency audit and a start of the production Docker image. Commands: [docs/SETUP.md](docs/SETUP.md#tests)

## More

[Deployment](docs/DEPLOYMENT.md) · [Experiments](experiments/README.md) · [Security audit](docs/AUDIT.md) · [December 2026 clean-up](docs/CLEANUP_2026-12.md)

MIT licence, see [LICENSE](LICENSE). The evaluation datasets keep their own licences ([data/README.md](data/README.md)) and are not included.
