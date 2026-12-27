# Evaluation

Every number here comes from a run saved in `experiments/results/<name>/`. [`experiments/reports/summary.md`](../experiments/reports/summary.md) is generated from those files.

## Current results (parser 1.4, category model of 2026-12-26)

Real and synthetic results are kept apart on purpose. The rules were tuned on the SROIE *train* receipts,
frozen, and then scored **once** on the 200 test receipts. One older rule for totals (parser 1.2) was
added after looking at mistakes on those test receipts, so the total there is slightly flattered.

### Reading receipts, before → after (exact match)

| test set | receipts | merchant | merchant, close enough* | date | total | character errors (CER) |
|---|---|---|---|---|---|---|
| SROIE test (real, Malaysia) `sroie_main_parser13` → `parser14` | 200 | 23.5% → **45.5%** | 35.0% → **75.5%** | 78.5% → 77.0% (worse) | 60.5% → 60.5% | 0.197 → 0.198 |
| SROIE development receipts (rules were tuned here) | 150 | 28.0% → 44.0% | 44.7% → 76.0% | 82.0% → 82.0% | 62.4% → 62.4% | 0.165 → 0.167 |
| CORD test (real, Indonesia; only totals are labelled) | 100 | — | — | — | 25.3% → 25.3% | 0.535 → 0.532 |
| **Synthetic** Indian bills, held-out seed | 60 | 100% → 100% | — | 100% → 100% | 96.7% → 100% | 0.005 (after) |

\* at least 80% similar to the label, i.e. a person would recognise the shop.
On the synthetic bills GST got worse: 96% → 88%.
Totals the app does not ask you to check are right 70.6% of the time on the SROIE test; the ones it flags, 27.7%.
The date dropped by 3 receipts out of 200 and the totals did not move: the gain of 1.4 is the shop name.

No labelled set of real **Indian** bills exists yet, so accuracy on Indian bills is unknown. See
[REAL_RECEIPTS.md](REAL_RECEIPTS.md) for how to measure it.

### Speed and upload size

- **Second read only when unsure**, one CPU core, 20 receipts: 2.18 → 1.93 s per receipt
  (`scan_speed-one-core`), same accuracy on 120 development receipts (`second_read-sroie_train`).
- **Photo shrunk in the browser**, 40 development receipts (`client_resize-sroie_train`): upload 1838 → 163 kB;
  total 57.5% → 67.5%; date 95% both; merchant (close enough) 92.5% → 87.5% (worse); CER 0.193 → 0.198 (worse).
  Forty receipts is a small sample: 5 points are 2 receipts.
- Live latency after these changes has not been measured.

### Category model (**synthetic and hand-written** data, no real transactions)

| test set | before (2026-09-16) | after (2026-12-26) |
|---|---|---|
| Held-out synthetic, 1,245 rows: accuracy | 58.2% | **75.4%** |
| … macro-F1 | 0.575 | **0.760** |
| … share of rows that get a suggestion | 34.3% | **70.3%** |
| … accuracy of those suggestions | 89.9% | **93.9%** |
| … shop name only, never seen before: accuracy | 31.9% | 42.9% |
| Hand-written list, 150 shops: accuracy | 90.0% | 95.3% |
| … share that get a suggestion | 87.3% | 98.0% |
| Hand-written blind list, 60 shops: accuracy | 75.0% | **93.3%** |
| … share that get a suggestion | 68.3% | 91.7% |

"After" on the hand-written lists is measured with every overlapping shop **removed from the training
words first** (`category_handwritten-*-without-overlap`); with them left in the score is higher and
means nothing. An unknown shop name on its own is still hard: 43%.

Models compared on the synthetic test (`category_b2-20261226`): majority class 12.0%, keyword rules 45.9%,
ComplementNB 73.6%, **logistic regression 75.4%** (chosen on validation macro-F1, 0.651 against 0.602).
Temperature 0.86 brings the calibration error (ECE) from 0.074 to 0.041; suggestions need 50% confidence.

## How it is measured

Your own receipts, with manually checked ground truth:

```powershell
python -m experiments.annotations draft --images C:\path\to\bills --set mybills   # OCR pre-fills drafts
# correct every field and line in data/annotations/mybills/*.json against the photo, set "verified": true
python -m experiments.annotations check --set mybills
# copy experiments/configs/annotated_samples.yaml, set dataset: annotated:mybills, then run it
```

Public datasets:

```powershell
# from the project root
python -m experiments.datasets download sroie
python -m experiments.datasets download sroie_train
python -m experiments.datasets download cord
python -m experiments.run --config experiments/configs/sroie_main.yaml
python -m experiments.summarise
```

**Metrics and why these:**
- Receipt fields use exact match. A total that is off by a paisa is wrong. There is also a
  normalised match (separators ignored) and fuzzy merchant match to see *how* things fail.
- OCR quality is character error rate (CER), word error rate (WER: word-level edit distance, so a
  wrong word *order* also counts) and word recall against the datasets' text labels.
- Every field gets precision (correct / filled in), recall (correct / labelled) and F1, plus the
  same three counting only values the UI accepts without asking (confidence ≥ 0.6): what a user
  who never opens the review screen would get.
- Amounts also report "within 1%" and the median error of wrong amounts. Dates also count
  day/month swaps.
- Latency is measured per receipt and per stage (decode, preprocess, Tesseract, parse) on the first,
  uncached OCR run: mean, p50 and p95.
- For field confidence, the question is whether it is useful, so each run reports the accuracy of
  totals the UI would flag vs not flag.
- The classifier reports accuracy and macro-F1 (every category matters to a user), log-loss and
  Brier (probability quality), ECE with a reliability table (the probability is shown to users),
  and a risk-coverage table for the abstention threshold.
- Thresholds and model selection use validation only.

## Training the category model

```powershell
cd backend
python -m ml.train_classifier       # = python -m experiments.run --config experiments/configs/category_main.yaml
```

This generates the synthetic splits, fits the four models, selects one on validation macro-F1, fits
the temperature and abstention threshold on validation, evaluates on test once, refits on all
synthetic merchants, and writes `ml/artifacts/category_model.joblib` plus `category_model.card.json`
(version, date, data hash and size, **synthetic: true**, hyper-parameters, seed, library versions,
metric summary). The whole run took 5.0 s on the 2-CPU build machine (`seconds` in its `metrics.json`).

User corrections are folded in **offline** with `python -m ml.retrain --from-db` (or `--file`). One vote per
user and merchant, at least 3 people who mostly agree, and the new model is refused if its held-out
macro-F1 is lower. There is no endpoint for it: online retraining changed the model for everybody
without a check. Review the new files and commit them; rolling back is a `git revert`.

## Experiment runs

See [`experiments/README.md`](../experiments/README.md) for the run list and how to add one. Every run
folder stores the config, git commit, library and Tesseract versions, dataset hash and subset hash,
metrics and error files. [`experiments/reports/summary.md`](../experiments/reports/summary.md) is
generated from them. [`receipts.md`](../experiments/reports/receipts.md) and
[`classifier.md`](../experiments/reports/classifier.md) are the written analyses.

# Earlier results (kept for comparison)

## Parsers 1.1 to 1.3 and the first category model

All numbers below were measured on 2026-09-16 with Tesseract 5.3.4 on a shared 2-CPU machine, and
are stored under `experiments/results/`. Real and synthetic results are kept apart on purpose.

### Receipt extraction on real receipts (exact match)

| test set | parser | receipts | merchant | date | total | OCR CER | s / receipt |
|---|---|---|---|---|---|---|---|
| SROIE test subset (Malaysia), scored blind — `sroie_main` | 1.1 | 200 | 23.5% | 78.5% | 48.5% | 0.197 | 1.8 |
| SROIE train split as a dev set — `sroie_dev_parser` | 1.1 | 150 | 26.0% | 78.7% | 56.0% | 0.189 | 1.9 |
| same, after the total-line fix | **1.2** | 150 | 26.0% | 78.7% | **68.7%** | 0.189 | 1.9 |
| SROIE test subset re-scored with 1.2 (**post-hoc**, the fix came from its errors) | 1.2 | 200 | 23.5% | 78.5% | 57.5% | 0.197 | — |
| CORD test (Indonesia; no merchant/date labels) — `cord_main-r2` | 1.2 | 100 (95 with total) | — | — | 24.2% | 0.534 | 1.1 |
| SROIE train / dev — `sroie_dev_correction` (seed 0 subset) | 1.2 → **1.3** | 150 | 28.0% | 82.0% | 58.4% → **62.4%** | 0.165 | 1.0 |
| SROIE test, blind (1.3 frozen on dev first) — `sroie_main_parser13` (timing from `-r2`) | 1.2 → **1.3** | 200 | 23.5% | 78.5% | 57.5% → **60.5%** | 0.197 | 0.8 |
| CORD test — `cord_main_parser13` | 1.2 → **1.3** | 100 (95 with total) | — | — | 24.2% → 25.3% | 0.535 | 0.7 |

Parser 1.3 adds OCR-error correction and stops the total fallback from picking cash-tendered lines
(details and the dev-split check in [`experiments/reports/ocr_quality.md`](../experiments/reports/ocr_quality.md)).
The 1.3 rows were measured on 2026-11-26 on a 4-CPU container.

**Field-level precision / recall (parser 1.3, SROIE test, 200 receipts).** Precision = correct / filled
in, recall = correct / labelled. "Auto" counts only values the app accepts without asking (confidence ≥ 0.6).

| field | precision | recall | F1 | auto precision | auto recall |
|---|---|---|---|---|---|
| merchant | 26.4% | 23.5% | 0.249 | 0% (1 accepted) | 0% |
| date | 89.2% | 78.5% | 0.835 | 89.4% | 72.0% |
| total | 62.7% | 60.5% | 0.616 | 70.8% | 54.5% |

Total within 1% of the label: 69.0%. OCR word error rate (WER): 0.442 on SROIE, 1.06 on CORD (WER
counts insertions, so it can exceed 1 when OCR reads background clutter as words).

**OCR configurations** (one change at a time; full table and discussion in `ocr_quality.md`). On CORD's
phone photos, preprocessing cuts CER from 0.926 to 0.403; NL-means denoising is the step that matters
most (median filtering costs 13 points of SROIE totals); local thresholds beat Otsu on photos; page
segmentation is the biggest lever (PSM 3/4 split label and amount columns, dropping synthetic totals
from 95% to 20%). Production settings were kept: no alternative was better on all three sets.

**Processing latency** (200 SROIE receipts, sequential, uncached, 4-CPU container): mean 816 ms per
receipt, p50 767 ms, p95 1.22 s. Tesseract 476 ms, preprocessing 271 ms, decode 56 ms, parsing 14 ms.

**Image quality vs accuracy.** Each receipt was damaged one way at four severities (`quality_synthetic`,
30 synthetic; `quality_sroie`, 30 real SROIE scans). Totals correct on the real scans, production
preprocessing (clean: 60%):

| damage | mild | → | → | severe |
|---|---|---|---|---|
| Gaussian blur | 47% | 30% | 10% | 3% |
| motion blur | 37% | 13% | 7% | 0% |
| noise | 63% | 57% | 43% | 13% |
| JPEG | 60% | 63% | 50% | 43% |
| downscale | 57% | 50% | 53% | 30% |
| faded | 53% | 53% | 30% | 13% |
| dark | 53% | 53% | 50% | 27% |
| shadow | 47% | 43% | 27% | 20% |
| rotation | 63% | 47% | 53% | 47% |

- Blur (above all motion blur) is the main threat; preprocessing cannot recover it.
- Preprocessing protects against rotation (25°: 47% vs 0% without it), shadows, noise and small images,
  but loses to raw grayscale on faded and dark scans (worst fading 13% vs 60%). A contrast stretch fixed
  that on synthetic receipts but raised CER on real SROIE and CORD, so it was not adopted.
- Tesseract's mean confidence predicts errors far better than any image measure (Spearman with CER
  −0.72 to −0.83, vs −0.32 to −0.39 for sharpness). The retake hints were recalibrated on this: they now
  flag 7% of real SROIE receipts (totals right 21% vs 63%) instead of firing on most of them.

Full tables, the failed fix and the hint calibration: [`experiments/reports/ocr_quality.md`](../experiments/reports/ocr_quality.md).

These are receipts from other countries. SROIE merchants are Malaysian companies whose headers
often start with a person's name, and CORD writes `40.000` for forty thousand. Low merchant and CORD
total scores are expected; see Error Analysis. No labelled Indian receipt dataset was available.
Dataset required before evaluation.

**Does the field confidence help?** On `sroie_main`, 38.5% of totals were flagged for review.
Unflagged totals were right 64.2% of the time, flagged ones 23.4%. With parser 1.2 on the dev
split: 17.3% flagged, 79.8% vs 15.4%.

**OCR ablation (SROIE, same 60 receipts, parser 1.1)**

| setting | merchant | date | total | CER |
|---|---|---|---|---|
| preprocessing + read both images, PSM 6 (production) | 46.7% | 80.0% | 48.3% | **0.173** |
| raw grayscale, PSM 6 | 41.7% | 75.0% | 53.3% | 0.208 |
| preprocessing, thresholded image only | 36.7% | 75.0% | 48.3% | 0.199 |
| preprocessing + both, PSM 4 | 41.7% | 75.0% | 53.3% | 0.210 |
| preprocessing + both, PSM 11 | 43.3% | 81.7% | 48.3% | 0.314 |

On CORD's photographed receipts, preprocessing matters more: CER 0.534 vs 0.926 raw, total 24.2%
vs 19.1% (50 receipts). On SROIE's flat scans it lowers CER but doesn't improve totals, and a
5-point difference on 60 receipts is 3 receipts.

### Receipt extraction on synthetic Indian bills (**synthetic**)

| set | receipts | merchant | date | total |
|---|---|---|---|---|
| development seed (the parser was built looking at these) — `synthetic_dev-r2` | 30 | 100% | 100% | 100% |
| held-out seed — `synthetic_test-r2` | 60 | 100% | 100% | 96.7% |

These mainly show that the parser and the generator agree. They are not evidence of real-world accuracy.

### Category classifier (**synthetic** data, merchants and item words held out)

| model | test accuracy | test macro-F1 | log-loss | ECE |
|---|---|---|---|---|
| majority class | 12.0% | 0.021 | 24.30 | 0.879 |
| keyword rules | 45.9% | 0.470 | 13.57 | 0.526 |
| TF-IDF + LogReg | 57.3% | 0.562 | 1.366 | 0.107 |
| **TF-IDF + ComplementNB** (selected on validation) | **58.1%** | **0.575** | 1.365 | 0.101 |

- Test set: 1,245 examples. Unseen merchant name only: 31.9%.
- Temperature scaling (T = 1.96): ECE 0.101 → 0.091, log-loss 1.365 → 1.333.
- Abstention threshold 0.65 (validation target 80%): the model suggests for **34.3%** of test
  examples and is right **89.9%** of the time; the rest become "Uncategorised".
- With item words shared across splits (the phase-1 setup), LogReg scored 0.848 macro-F1, so that
  earlier number mostly reflected memorised item words.

## Error analysis of the first runs (parser 1.1)

These errors led to parsers 1.2 to 1.4.

From `experiments/results/sroie_main-20260916/errors.md` and `errors_breakdown.json` (276 field
errors on 200 SROIE receipts), plus the classifier's `errors.md`. The full write-up is in
`experiments/reports/`.

- **Totals:**
  - 45 of 103 errors fell back to the largest amount. Reading them showed 32 had a line like
    `TOTAL (GST INCL) 22.45` that the "skip GST lines" rule threw away. That rule was wrong for
    Indian bills too, so parser 1.2 accepts tax-inclusive total lines. Checked on different receipts
    (the SROIE train split): 56.0% → 68.7%.
  - 34 errors picked a different total-like line (`Total 0% supplies`, `GST payable (6%)`).
  - 16 were one- or two-digit OCR misreads on the right line.
  - 44 wrong totals still had confidence ≥ 0.6. The arithmetic check sometimes "confirms" a wrong
    total when the subtotal was also misread (e.g. `X51006311714`).
- **Merchant:** 92 of 130 errors took the wrong header line (a person's name, "COPY", "POSTED", logo
  noise). The first-name-like-line rule is an Indian-bill assumption. Another 22 names carried a
  registration number (`GARDENIA BAKERIES (KL) SDN BHD (139386 X)`) and failed the letters-only test.
  Only 2 were false matches against the Indian lexicon.
- **Date:**
  - 24 had no parseable date (OCR broke the digits).
  - 14 were off by one digit (`2015` for `2018`). A few printed dates disagree with the label, which
    looks like label noise.
  - 5 picked another date (card expiry).
- **CORD:** 44 of 72 errors found no total at all, and 8 had the right digits in the wrong format
  (`40.000`, `40 ,000`). This is mainly a locale gap.
- **Classifier:** most confident mistakes come from name collisions inside the hand-written lexicon:
  - "Sapna Book House" (Education) vs "Sapna Book House Stationery" (Shopping);
  - "Amazon Prime" vs "Amazon"; "Swiggy" vs "Swiggy Instamart";
  - "Delhi Jal Board" pulled toward "Delhi Metro".
  - Entertainment is most often confused with Bills (35) and Groceries (34), because held-out words
    like "monthly plan" read like recharge plans.
