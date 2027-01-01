# Testing report

Written by `python -m experiments.acceptance` on 2027-01-01; do not edit by hand. Raw results:
[`experiments/results/acceptance/results.json`](experiments/results/acceptance/results.json).

**42 of 43 scenarios passed.** The bills here are **computer-generated**: these scenarios show that each feature
works, not how accurate it is on real bills. For that see [MODEL_EVALUATION.md](MODEL_EVALUATION.md).
These scenarios run on a local server. What was tested on the live site is in [SPENDLENS_PROGRESS.md](SPENDLENS_PROGRESS.md).

## Image processing

| test | expected | actual | result |
|---|---|---|---|
| Clear photo | total 378.0 | total 378.0, OCR confidence 92 | PASS |
| Tilted by 8° | total 378.0 | total 378.0, OCR confidence 89 | PASS |
| Taken sideways (90°) | total 378.0 | total 378.0, OCR confidence 93 | PASS |
| Upside down (180°) | total 378.0 | total 378.0, OCR confidence 92 | PASS |
| Low light (35% brightness) | total 378.0 | total 378.0, OCR confidence 93 | PASS |
| Shadow across the bill | total 378.0 | total 378.0, OCR confidence 85 | PASS |
| Small photo (half size) | total 378.0 | total 378.0, OCR confidence 92 | PASS |
| Very blurred photo | a warning; no silent guess | total None; the user is told: The photo looks blurred. Hold the phone steady and tap to focus. | PASS |
| Unsupported file (text named .jpg) | HTTP 415 or 422 with a reason | HTTP 415: That file isn't a JPG, PNG or WebP image or a PDF | PASS |
| Corrupted JPEG | HTTP 415 or 422 with a reason, no crash | HTTP 422: Could not read the image. Upload a JPG, PNG or WebP photo. | PASS |

## OCR

| test | expected | actual | result |
|---|---|---|---|
| English text | at least 90% of the printed words | 33 of 33 printed words read | PASS |
| GST bill | tax 18.0 | tax 18.0 | PASS |
| Date formats | 7 of 7 formats read as 5 November 2026 | 7 of 7 formats read | PASS |
| Currency formats | 5 of 5 formats read as 1,23,456.50 | 5 of 5 formats read | PASS |
| Missing date and total | left empty and pointed out, never invented | total None, date None; told: No amount found on the bill. Enter the total. No date found - defaulted to today. | PASS |
| A date that Tesseract misreads (27.12.26) | 2026-12-27 | None | FAIL |

## Extraction

| test | expected | actual | result |
|---|---|---|---|
| Merchant | DMart | DMart | PASS |
| Date | 2026-12-29 | 2026-12-29 | PASS |
| Total | 378.0 | 378.0 | PASS |
| GST split | CGST = SGST = half of 18.0 | CGST 9.0, SGST 9.0 | PASS |
| Items | 4 items with quantity and amount | 4 items | PASS |
| Ten more bills from different shops | each field right on at least 9 of 10 | merchant 10 of 10, date 10 of 10, total 10 of 10 | PASS |
| Several totals | 45 (the final one), not the 40 or 5 beside it | 45.0 | PASS |
| Two totals that disagree | one chosen, the other named in a warning | 45.0; Two amounts look like the total: ₹45.00 and ₹33.00. Picked ₹45.00. Check it against the bill. No date found - defaulted to today. | PASS |
| Misread characters | 1,204.50 from “T0TAL 1,2O4.5O” | 1204.5 | PASS |
| Unreadable text | no total, no invented fields | None | PASS |

## Classification

| test | expected | actual | result |
|---|---|---|---|
| Clear shop | Groceries | Groceries (100%, confident) | PASS |
| Ambiguous shop, items decide | Health | Health (95%, confident) | PASS |
| Unknown name | “not sure”, saved as Uncategorised | Food & Dining (25%, low_confidence) | PASS |
| Wrong suggestion corrected by the user | remembered for that user only | next time: Education (100%, override); for others: Entertainment (56%, confident) | PASS |
| Low confidence | alternatives offered instead of a guess | Food & Dining, Education, Shopping | PASS |

## Unusual spending

| test | expected | actual | result |
|---|---|---|---|
| Ordinary purchase | not flagged | not flagged | PASS |
| 10× the usual amount | flagged with the reason | 10.2× what you usually pay here | PASS |
| Same payment twice in a day | one alert naming both | ['Croma ₹1,999, 2 times on the same day'] | PASS |
| Sudden increase in one category | an alert for that category | ['Food & Dining spending is up in January'] | PASS |
| New user, no history | nothing flagged; says what is missing | Comparing months needs 3 earlier months of expenses; you have 0. 3 more to go. Spotting an unusually large purchase needs 6 expenses in a category. | PASS |

## Application

| test | expected | actual | result |
|---|---|---|---|
| Upload a photo | HTTP 201 and a stored receipt | HTTP 201 | PASS |
| Correct the fields, save, open again | the corrected values and the photo | My Shop, 100.5, Shopping, 20067; photo HTTP 200 | PASS |
| Same photo again | a warning about the saved expense | It has the same photo or file. | PASS |
| Analytics equal the expense list | every chart adds up to the same total | list 20044.0; charts [20044.0] | PASS |
| CSV and Excel equal the app | the same total | app 20044.0, CSV 20044.0, Excel 20044 | PASS |
| Another person's data | HTTP 404 | HTTP 404 | PASS |
| Delete an expense | its photo is deleted too | photo afterwards: HTTP 404 | PASS |

## Automated test suites

| suite | tests | passed | failed | skipped |
|---|---|---|---|---|
| backend | 367 | 367 | 0 | 0 |
| frontend | 42 | 42 | 0 | 0 |

Per file (every single test is listed in `results.json`):

| suite | file | tests | passed |
|---|---|---|---|
| backend | test_account | 8 | 8 |
| backend | test_api | 13 | 13 |
| backend | test_auth | 2 | 2 |
| backend | test_correct | 15 | 15 |
| backend | test_cors | 1 | 1 |
| backend | test_csv_export | 7 | 7 |
| backend | test_dates | 5 | 5 |
| backend | test_demo | 13 | 13 |
| backend | test_details | 25 | 25 |
| backend | test_duplicates_and_export | 13 | 13 |
| backend | test_eval_metrics | 3 | 3 |
| backend | test_evaluations | 2 | 2 |
| backend | test_forecast | 8 | 8 |
| backend | test_health | 12 | 12 |
| backend | test_imports | 33 | 33 |
| backend | test_insights | 21 | 21 |
| backend | test_ml | 19 | 19 |
| backend | test_money | 13 | 13 |
| backend | test_ocr_pipeline | 13 | 13 |
| backend | test_parser | 29 | 29 |
| backend | test_password_reset | 9 | 9 |
| backend | test_passwords | 5 | 5 |
| backend | test_quality_and_metrics | 31 | 31 |
| backend | test_rate_limits | 13 | 13 |
| backend | test_recurring | 23 | 23 |
| backend | test_retrain | 6 | 6 |
| backend | test_robustness | 18 | 18 |
| backend | test_storage | 7 | 7 |
| frontend | src/components/Checks.test.tsx | 3 | 3 |
| frontend | src/components/Columns.test.tsx | 4 | 4 |
| frontend | src/components/DuplicateGuard.test.tsx | 4 | 4 |
| frontend | src/components/ExpenseForm.test.tsx | 5 | 5 |
| frontend | src/components/SuggestionNote.test.tsx | 5 | 5 |
| frontend | src/components/WakeBanner.test.tsx | 1 | 1 |
| frontend | src/lib/api.test.ts | 5 | 5 |
| frontend | src/lib/format.test.ts | 4 | 4 |
| frontend | src/lib/pick.test.ts | 4 | 4 |
| frontend | src/pages/Expenses.test.tsx | 1 | 1 |
| frontend | src/pages/PasswordReset.test.tsx | 4 | 4 |
| frontend | src/pages/Recurring.test.tsx | 2 | 2 |

## Problems found while testing, and what was done (December 2026)

| found | cause | fix |
|---|---|---|
| Totals taken from the GST summary table or from "TOTAL INCLUDES 6% GST" | those rows contain the word "total" | such rows are skipped (parser 1.5) |
| Photos taken sideways or upside down were unreadable (0 of 25 real receipts) | the reader assumed an upright photo | very unsure reads are turned and read again |
| One photo could be attached to two expenses; deleting one removed the other's photo | no check when saving | the second save is refused |
| The unusual-amount rule flagged ordinary purchases, about 8 a month per simulated user | one plain-amount limit per category | the shop is looked at first, on a log scale: 0.4 a month |
| Pattern alerts fired in ordinary months, 0.88 per simulated user | a few large purchases swing a month by chance | an increase must exceed the usual swings: 0.34 |
| A monthly bill charged twice was not noticed | the same amount on four days counted as a habit | only payments less than a week apart count as a habit |
| "You spent 534% more" for someone who began half-way through the earlier period | the earlier period was only partly recorded | no comparison unless recording had begun |
| Search text appeared in the server's access log | Uvicorn logs full addresses | that log is off; the app's own log has no query strings |
| Bill numbers after "Invoice # :" were missed | a word-boundary slip in the pattern | pattern fixed, with a test |
| The "download everything" file listed CGST in paise under an internal name | bill details were not converted for that file | converted, with a test |
| Sign-in said only "Something went wrong" when the database refused the login (seen live on 2026-12-31) | the 503 answer covered signed-in requests only | every request gets 503 with a reason, and the log names the cause |
| Week and month buttons were cut off on phones | the heading did not wrap | it wraps; every page is checked at 375 px |
| A filter came back after "Clear filters" when another filter was changed at once (found on the live site) | the router's copy of the address was old until the page had redrawn | changes start from the real address |
| On the 1st of a month almost every budget warned "On pace to exceed" (found on the live site) | one day of spending was multiplied by 31 | the forecast starts on day 5 |

**Open:** on the first bill Tesseract reads the date `27.12.26` as `27712.26`, so the scenario "A date that Tesseract misreads" fails. It is not repaired,
because the misread text looks exactly like an amount. The app leaves the date open, says so, and starts from today.
