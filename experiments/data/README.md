# Hand-written evaluation data

`category_handwritten.csv`: 150 realistic expenses (15 per category) typed by hand on 2026-12-26 to check the
category model on text that looks like real Indian spending. **Hand-written, not real transactions.** It was
committed before the word lists and the model were changed for item B2, and it is never used for training.
The same author later extended the lexicon, so read the result as a sanity check, not as real-world accuracy.
Rows whose merchant is in the lexicon are reported separately from rows with an unknown merchant.
