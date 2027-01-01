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
