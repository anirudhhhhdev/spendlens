# Hand-written evaluation data

`category_handwritten.csv`: 150 realistic expenses (15 per category) typed by hand on 2026-12-26 to check the
category model on text that looks like real Indian spending. **Hand-written, not real transactions.** It was
committed before the word lists and the model were changed for item B2, and it is never used for training.
The same author later extended the lexicon, so read the result as a sanity check, not as real-world accuracy.
Rows whose merchant is in the lexicon are reported separately from rows with an unknown merchant.

`category_handwritten_blind.csv`: 60 more rows (6 per category), also hand-written. The errors on the first set
were looked at while extending the word lists, so that set is no longer neutral. This one was written before the
lists were extended and scored only once they were final.
