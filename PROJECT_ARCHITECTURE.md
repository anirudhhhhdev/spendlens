# Architecture

```mermaid
flowchart LR
  subgraph Browser["React + Vite (5174)"]
    UI[Landing · Overview · Scan · Expenses · Import · Budgets · Models · Settings]
  end
  subgraph API["FastAPI (8002)"]
    R[routers/*] --> P[app/pipeline<br/>preprocess → ocr → normalise → extract → validate → confidence]
    R --> C[services/classifier.py<br/>override → TF-IDF + LogReg → calibrate → abstain → explain]
    R --> A[services/anomaly.py<br/>median / MAD rule]
    R --> U[services/uploads.py<br/>magic bytes, size, pixel limit, PDF]
    CL[orphan-scan clean-up<br/>at start and on use] --> G
  end
  subgraph Mongo["MongoDB"]
    E[(expenses)] --- B[(budgets)] --- O[(merchant_overrides)]
    F[(category_feedback)] --- G[(GridFS receipts.*)] --- US[(users)]
  end
  subgraph Offline["experiments/ + backend/ml (offline)"]
    D[datasets.py<br/>SROIE · CORD · synthetic] --> EV[run.py → results/&lt;run&gt;/]
    EV --> MA[ml/artifacts/category_model.joblib<br/>+ model card JSON]
  end
  UI -- "/api (JWT)" --> R
  R -- Motor async --> Mongo
  MA -. loaded at startup .-> C
```

## From photo to expense

| stage | code | what happens |
|---|---|---|
| input | `routers/receipts.py`, `services/uploads.py` | JPG/PNG/WebP/PDF up to 8 MB; the browser shrinks photos first. Type decided by magic bytes; images over 40 MP refused. A PDF's own text is used when it has any, otherwise its first page is drawn and read. |
| 1. preprocess | `app/pipeline/preprocess.py` | EXIF rotation → resize (long side ≤ 2000 px, short side ≥ 900 px) → find the paper (largest convex 4-point contour) and warp it flat → grayscale → non-local-means denoise → deskew (text lines smeared into blobs, `minAreaRect` long-edge angle, Hough fallback) → adaptive Gaussian threshold. Median / bilateral / Gaussian denoising and Otsu / Sauvola / mean thresholding are selectable for experiments. `image_quality()` measures sharpness (Laplacian variance), contrast, brightness and noise (Immerkær) and turns values outside fixed limits into retake hints. |
| 2. OCR | `app/pipeline/ocr.py` | Tesseract 5 (LSTM, PSM 6) on the denoised grayscale image; only if its mean word confidence is below 75 also on the thresholded image, keeping the better read. Words, boxes and confidences are kept for the preview. PSM, engine mode, threshold, denoise and deskew are parameters; per-stage timings are returned. |
| 2b. correct | `app/pipeline/correct.py` | repairs typical misreads before extraction: letters inside numbers (`1,2O4.5O` → `1,204.50`, `4S.00` → `45.00`, `1O/O3/2O18`), spaced decimals (`12 . 50`), and keywords one confusable character off (`T0TAL`, `TOTA1`, `CGS7`). Never touches units (`500g`) or names (`Grano`). Every change is logged and shown on the review screen. |
| 3. normalise | `app/pipeline/normalise.py` | amounts (`1,23,456.00`, `473,00`, `Rs .497.00`, `1,2O4.00`), day-first dates in about ten formats (future/impossible rejected), merchant keys |
| 4. extract | `app/pipeline/extract.py` | merchant (a shop this user saved before, else a known chain, else the header line that scores best on position, print size and company or trade words), date (labelled line wins), total (ranked keywords; subtotal/tax/qty lines excluded; tax-inclusive total lines allowed; largest-amount fallback), GST (CGST+SGST+IGST+cess), payment mode, line items |
| 5. validate | `app/pipeline/validate.py` | subtotal + tax + round-off = total (or rate × litres); digit-swap repair when one confusable digit explains the gap; missing total/date; items vs subtotal. Returned as `checks` with a message. |
| 6. confidence | `app/pipeline/confidence.py` | documented formula (see Technical Deep Dive); fields below 0.6 are flagged |
| 7. category | `services/classifier.py` | per-user override → TF-IDF (word 1–2 + char 2–4 grams) → logistic regression → temperature T → abstain below τ → top contributing tokens |
| 8. record | `routers/expenses.py` | expense saved with suggested vs chosen category (a difference is logged as a correction); receipt marked attached |
| insights | `services/anomaly.py`, `routers/insights.py` | per-category robust z-score; `$facet` aggregations |

## Tech stack

| layer | tools |
|---|---|
| Frontend | React 19, TypeScript, Vite, react-router, plain CSS, Fraunces + Public Sans (self-hosted), lucide icons, hand-drawn SVG chart; vitest + Testing Library |
| Backend | FastAPI, Pydantic v2, Motor (async MongoDB), GridFS, bcrypt, PyJWT |
| ML / vision | OpenCV, Tesseract 5 via pytesseract, scikit-learn, NumPy, Pillow |
| Evaluation | pyarrow (dataset parquet), rapidfuzz (CER / fuzzy match), PyYAML configs |
| Testing | pytest, Playwright (Python, headless Chromium), GitHub Actions |

## Folders

```
backend/
  app/
    pipeline/        preprocess, ocr, correct, normalise, extract, validate, confidence, receipt, lexicon
    services/        classifier (serving), anomaly, demo, sms, statements, pdf, account, uploads, images
    routers/         receipts, expenses, imports, budgets, insights, categories (+ /api/model)
    main.py config.py db.py security.py auth.py ratelimit.py money.py schemas.py categories.py utils.py
  ml/
    dataset.py            synthetic merchant/item text + strict splits
    pipeline.py           TF-IDF feature union, LogReg / ComplementNB factories
    baselines.py          majority (DummyClassifier), hand-written keyword rules
    calibration.py        temperature scaling, ECE / reliability, Brier, threshold selection
    evaluate_classifier.py  experiment + production artifact + model card
    train_classifier.py   `python -m ml.train_classifier`
    retrain.py            offline: fold user corrections in, refuse a worse model
    receipts_synth.py     synthetic Indian receipt photos with ground truth
    artifacts/            category_model.joblib + category_model.card.json
  scripts/           seed.py (reset the demo), migrate_money.py, storage_report.py
  tests/             pytest: API, parser, OCR pipeline, ML, robustness, eval metrics
frontend/src/        pages/, components/ (+ *.test.tsx), lib/
experiments/         datasets.py, receipts_eval.py, run.py, analyse_errors.py, summarise.py,
                     quality.py (degradation study), annotations.py (manual ground truth),
                     configs/, results/<run>/, reports/
data/annotations/    manually annotated receipts (one JSON per receipt: fields + full transcription)
data/                README.md (sources, licences), manifest.json (hashes); raw/ and cache/ are git-ignored
e2e/                 test_e2e.py, run_e2e.sh, make_assets.py (screenshots, GIF, icons)
docs/                AUDIT.md, screenshots/
samples/             3 synthetic receipts to try (with ground-truth JSON)
```

## Why it is built this way

**Why rules + OCR rather than an end-to-end document model.** A layout model (Donut, LayoutLMv3)
needs a GPU or a slow CPU pass and labelled Indian receipts, which I don't have. Receipt layouts
follow strong conventions, and rules can be read, unit-tested and debugged line by line; the error
analysis above found a real bug in an afternoon. The cost is brittleness outside those conventions,
which the SROIE merchant numbers show.

**Why this preprocessing.**
- Phone photos have background, perspective, tilt, uneven light and sensor noise. Each step targets
  one of those.
- Adaptive thresholding handles shadows but erases faint thermal print, so a second version is
  read when the first is unsure, and Tesseract's own mean confidence picks one.
- An early median blur after thresholding filled in slashed zeros (`0` read as `6`). The synthetic
  evaluation caught it, and the blur was removed.
- The ablation shows the steps help photos (CORD) much more than flat scans (SROIE).

**Baselines.**
- For extraction: raw Tesseract without preprocessing, and other page-segmentation modes.
- For categories: majority class and hand-written keyword rules. The learned model beats the rules (macro-F1
  0.760 against 0.470) and gives usable probabilities; the rules don't.

**Features.** Word 1–2-gram TF-IDF captures "petrol pump", "movie ticket". Character 2–4-gram
TF-IDF (word-boundary aware) copes with OCR typos and unseen brand names that share pieces with
known ones ("…medicals", "…mart"). Both use sublinear TF.

**Inference.**
- The classifier and the Tesseract probe load once at startup.
- OCR runs in the thread pool with a time limit (`OCR_TIMEOUT_S`).
- If the model file is missing or incompatible, the API stays up: `/api/health` says `degraded`,
  suggestions return `status: unavailable`, expenses are saved as Uncategorised, and a background
  rebuild runs.

**Field confidence** (`app/pipeline/confidence.py`). `q` is Tesseract's mean word confidence for
the source line.

| field | how it's scored |
|---|---|
| merchant | `similarity × (0.6 + 0.4q)` for a lexicon match, else `0.55q` |
| date | `(0.95 if the line says Date/Dt else 0.75) × (0.5 + 0.5q)` |
| total | `keyword strength (1.0 "grand total" … 0.6 "amount") × (0.55 + 0.4q) × (0.9 + 0.1·position)`, or `0.35` for the largest-amount fallback |

Validation then adjusts the total:
- arithmetic agrees → at least 0.95;
- repaired by a digit swap → 0.70;
- disagrees → at most 0.60.

Fields below 0.6 are flagged. These are hand-set **scores**, not probabilities; the evaluation checks
whether they separate right from wrong (70.6% vs 27.7% on SROIE with parser 1.4), not whether 0.7 means 70%.

**Category confidence.** Temperature scaling fits one number on validation, so accuracy doesn't
change. The abstention threshold is the lowest confidence at which validation accuracy reaches 80%.
Explanations are exact for linear models: the contribution of a feature is `tfidf × weight`
(relative to the class average). The UI shows the top word features, or character pieces
when no word contributes.

**Anomalies.** Modified z-score `0.6745·(x − median)/MAD` per category over the user's last 180
days, flagged when z > 3.5 **and** x ≥ 2× the median, with at least 6 past expenses. Median/MAD
because a single large purchase inflates a standard deviation and hides itself. There's no
IsolationForest: new users have a handful of rows per category, and a rule produces a sentence the
user can check. Boundary cases are unit-tested.

**Failure modes.**
- Headers that don't start with the shop name.
- Totals printed on a line the rules exclude.
- Non-Indian amount formats.
- The arithmetic check agreeing with a misread subtotal.
- Handwritten or very faded bills.
- Ambiguous merchant names (the model abstains; the user decides once and the override remembers).

**Metrics that matter for users.** "How often is a total I didn't check wrong?" (accuracy of
unflagged fields) and "How often is a shown category wrong?" (accuracy at the threshold), more
than overall accuracy.

**Data needed next.** 100–300 labelled Indian receipts (merchant, date, total, GST) to measure the
real target domain, and real merchant strings (UPI payee names) with categories for the classifier.

**Scaling.**
- OCR is the cost: about 2 s of one CPU core per scan. A real deployment would move scans to a worker queue
  (Celery/RQ), store images in object storage instead of GridFS, and keep the rate limiter and
  cleanup state in Redis.
- MongoDB queries already use `user_id`-first indexes and single-round-trip `$facet` aggregations.

**What changes for production.**
- Secrets and CORS set per environment (the app already refuses a placeholder secret when `ENV=production`).
- A malware scan on uploads.
- Monitoring of the flag rate and abstention rate as drift signals.
