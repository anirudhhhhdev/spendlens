# How SpendLens works

For someone who knows a little programming. The second half has questions an interviewer may ask.

## From a photo to a saved expense

1. **The browser shrinks the photo** to at most 2000 pixels on the long side, so a phone upload is small.
2. **The server checks the file.** It looks at the first bytes, not the file name, and refuses huge images.
3. **Clean-up (OpenCV).** Find the paper, flatten it, turn it grey, remove noise, straighten the lines.
4. **Reading (Tesseract).** Words come back with a position and a confidence. If the average confidence is
   below 75, a black-and-white version is read too and the better one is kept.
5. **Repairs.** Typical misreads inside numbers are fixed: `4S.00` → `45.00`. Every change is shown.
6. **Finding fields (rules).** The total is the best "Grand total / Net payable / Total" line. The date is a
   day-first date, preferably on a line that says "Date". The shop is one you saved before, a known chain, or
   the best header line. GST is CGST + SGST and so on.
7. **Checking.** Does subtotal + GST + round-off equal the total? If one misread digit explains the gap, the
   total is corrected and marked. If not, the app says so.
8. **Confidence.** Every field gets a score. Below 0.6 it is marked for you to check.
9. **Category.** A small text model looks at the shop and the items. Below 50% it says "not sure" and
   shows its two best guesses.
10. **You check and save.** Nothing is saved before that.

Bank SMS and statement imports skip steps 1–5: they are already text. Nothing from them is saved until you confirm.

## Words worth knowing

| word | meaning here |
|---|---|
| OCR | turning a picture of text into text |
| TF-IDF | turning words into numbers: rare words count more than common ones |
| Logistic regression | a simple model that adds up word weights and turns the sum into a probability per category |
| Calibration | making "70% sure" mean right about 70 times in 100 |
| Abstaining | answering "not sure" when the probability is low |
| Median / MAD | the middle value and the typical distance from it; one huge purchase hardly moves them |
| JWT | a signed text the browser sends to prove who is logged in |
| CER | character error rate: the share of characters read wrongly |

## Interview questions

### The project

**1. What problem does it solve?** Typing bills into a tracker is boring, so people stop. This reads the bill,
marks what it is unsure about and lets you confirm in seconds.

**2. What was the hardest part?** Knowing whether it works. Computer-generated bills gave 100% and real foreign
receipts 60% for the total. That gap taught me not to trust a test made with the same assumptions as the code.

**3. What is the weakest part today?** There is no accuracy figure for real Indian bills, because no public labelled
set exists. The measuring tool is ready; the photos are missing.

**4. What would you do next?** Label 50 real bills, split them into development and test before looking, then fix
the largest error group.

### Reading bills

**5. Why Tesseract and not a paid OCR service or a large model?** It is free, runs in the container and keeps bills on
our server. A cloud service would likely read better, but costs money and sends private bills to another company.

**6. Why rules and not a trained extraction model?** Training needs labelled bills I do not have, and the server has
512 MB of memory. Rules can be read, tested and fixed one line at a time. The price is that unusual layouts fail.

**7. How is the total chosen?** Lines are ranked by keyword, "grand total" above "total" above "amount". Lines about
subtotal, tax, quantity or change are left out. Without any such line the largest amount is used, with low confidence.

**8. How do you catch a wrong total?** With the bill's own arithmetic. It can also fail: if the subtotal is misread in the
same way, the sums agree on a wrong number.

**9. Is a confidence of 0.7 a 70% chance?** No. It is a hand-made score that orders the evidence. On the SROIE test,
totals not marked for review were right 77.5% of the time and marked ones 28.6%, so it separates, but it is no
probability.

**10. Why read the image a second time only sometimes?** Reading is the slow part. On 120 development receipts the
accuracy was the same, and on one CPU core the time fell from 2.18 to 1.93 s per receipt.

**11. What hurts accuracy most?** Blur, above all motion blur. Clean-up cannot restore it, so the app asks for a new photo.

**12. Why shrink photos in the browser?** On 40 receipts the upload went from 1838 to 163 kB, and totals did not suffer
(57.5% → 67.5%, small sample). Shop names got slightly worse (92.5% → 87.5% recognisable).

**13. How are PDFs handled?** Most contain real text, which goes straight to the rules without OCR. A scanned PDF is
drawn as an image and read like a photo.

### The category model

**14. Why such a simple model?** The input is a few words. The file is about 4 MB, answers fast on a slow CPU, and shows
which words led to the answer.

**15. What was it trained on?** Made-up examples built from lists of Indian shops and products. No real transactions.
That is written on the Models page.

**16. How do you avoid fooling yourself?** Shops and item words in the test never appear in training. When they were
shared, the same kind of model scored 0.848 macro-F1 instead of 0.562: it had memorised the words.

**17. Why say "not sure"?** A wrong category that looks certain is worse than a question. The threshold was picked on
validation data so that at least 80% of the suggestions there are right.

**18. What is macro-F1 and why use it?** The average quality over all categories, each counting the same. Plain accuracy can
look good while small categories fail.

**19. How does it learn from corrections?** For you at once: the shop and your category are remembered. For everyone only
offline: at least three people must mostly agree, and a model that scores worse is refused.

**20. Why remove the "retrain" button?** One person could change the model for everybody by repeating a correction, nobody
checked the new model, and it vanished when the free server restarted.

### Data and backend

**21. Why store money as whole paise?** Computers cannot store 0.1 exactly, so adding decimals drifts:
`0.1 + 0.2` is not `0.3`. Whole numbers add up exactly.

**22. How do you change the format of live data safely?** The new code reads both formats. A script shows what it would do,
converts one document at a time, can be repeated, and compares the totals before and after.

**23. Why MongoDB?** A bill is a natural document with a list of items, the free plan is enough, and it stores the
photos too. SQL would also work well; the monthly sums would be simple queries there.

**24. How do you make sure I cannot see your expenses?** Every query includes the user id from the signed token. Asking for
somebody else's expense gives "not found", and tests check it.

**25. How do sessions end when you change your password?** Each user has a number that is copied into the token. Changing the
password raises the number, so older tokens stop matching.

**26. Why does the health check return 200 when the database is down?** Render restarts servers whose check fails. A restart
does not repair a database; it only makes the outage longer. The body says `degraded`.

**27. What is CSV formula injection?** A shop called `=HYPERLINK(...)` would run as a formula when the export is opened in
Excel. Such cells get a leading apostrophe.

**28. How does the demo stay clean?** It is rebuilt when someone enters and it is older than 12 hours, with dates around
today. New rows are written before old ones are removed, so nobody sees an empty screen.

### Security and limits

**29. How do you stop password guessing?** See [Rate limits](#rate-limits) below: a limit per email and address, plus a short
growing delay per email.

**30. Why not lock the account after ten wrong tries?** Then anyone could lock *you* out by typing your email. A delay of at
most a minute slows a guesser without locking the owner out.

**31. What was wrong with reading the visitor's address?** `X-Forwarded-For` is a list, and the first entry is whatever the
caller typed. The app now uses only the entry added by the hosting provider.

**32. What happens with a hostile upload?** Type by content, 8 MB, 40 megapixels, a time limit for reading, and photos are
saved again as plain JPEG.

**How does a password reset stay safe?** The email holds a random token; the database keeps only its SHA-256, for 30 minutes
and one use. The answer on the page is the same whether or not the account exists. The token stands after `#` in the link, which
browsers never send to a server, so it is in no log. A reset signs out every device.

**How is rent added when the server sleeps?** On the next visit, with its real date. The earliest due date is stored on the user,
which every request reads anyway, so it costs no extra query. Each added expense has an id computed from the rule and the date:
if several requests arrive together, MongoDB refuses the second copy.

### Hosting and quality

**33. What happens after 15 quiet minutes?** The free server sleeps. The site is separate and opens at once, wakes the
server, explains the wait after 3 seconds and retries by itself. Only reading and signing in are repeated, never saving,
so nothing is stored twice.

**34. How would it handle 10,000 users?** Move reading to a queue with separate workers, photos to file storage and limits to
Redis. The API itself is mostly waiting for the database.

**35. What do your tests cover?** 367 backend tests with a real MongoDB, 42 frontend tests and 8 browser journeys. CI also
builds the production image and starts it without a database.

**36. Tell me about a change that made something worse.** Reader version 1.4 raised exact shop names from 23.5% to 45.5%, but the
date fell from 78.5% to 77.0% and GST on synthetic bills from 96% to 88%. I kept it and wrote both down.

## Rate limits

Counters live in the server's memory, with a maximum size and an expiry.

| what | limit |
|---|---|
| wrong passwords, same email and address | 10 in 5 minutes |
| wrong passwords, same email from anywhere | after 5, a delay of 1, 2, 4 … up to 60 seconds |
| new accounts per address | 5 an hour |
| password reset links | 3 an hour per email, 30 per address, 120 a day in total |
| scans | 30 an hour per user, 60 per address |
| suggestions and imports | 300 an hour per user |
| demo account | 30 new expenses or scans an hour, all visitors together |

**The trade-off.** Visitors reach the API through Vercel, so many people can share one address. A tight limit per address
would block innocent people; therefore those limits are loose and the tight ones are per user or email. The price is that
someone with many addresses can create more accounts. The counters also restart with the server and are not shared
between two servers; that would need Redis, which is not worth it on one free instance.
