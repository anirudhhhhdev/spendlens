# Category classifier - most confident mistakes (test, logreg, calibrated)

306 wrong of 1245. Abstention threshold 0.5: 53 of these mistakes would still be shown as a suggestion.

| text | true | predicted | conf | kind |
|---|---|---|---|---|
| Sapna Book House | Education | Shopping | 0.99 | merchant_only |
| Sapna Book House | Education | Shopping | 0.99 | merchant_only |
| Sapna Bok House | Education | Shopping | 0.96 | merchant_only |
| porklng fee rte/l | Transport & Fuel | Education | 0.95 | items_only |
| Sapna Boo Hose | Education | Shopping | 0.90 | merchant_only |
| MTR jeera rice | Food & Dining | Groceries | 0.82 | merchant_items |
| Amazon Prime | Entertainment | Shopping | 0.82 | merchant_only |
| Amazon Prime | Entertainment | Shopping | 0.82 | merchant_only |
| Amazon Prime | Entertainment | Shopping | 0.82 | merchant_only |
| RELANCE JIO-BP | Transport & Fuel | Bills & Utilities | 0.80 | merchant_only |
| Relance Jio-bp | Transport & Fuel | Bills & Utilities | 0.80 | merchant_only |
| TATA CLIQ | Shopping | Health | 0.77 | merchant_only |
| Tata CLiQ | Shopping | Health | 0.77 | merchant_only |
| Tata CLiQ | Shopping | Health | 0.77 | merchant_only |
| SapnBook House | Education | Shopping | 0.75 | merchant_only |
| Blue Dart | Other | Food & Dining | 0.72 | merchant_only |
| Blue Dart | Other | Food & Dining | 0.72 | merchant_only |
| Blue Dart | Other | Food & Dining | 0.72 | merchant_only |
| brownie lassi cheesecake jeera rice | Food & Dining | Groceries | 0.71 | items_only |
| Mainland China jeer rice cheesecake mc aloo tiki | Food & Dining | Groceries | 0.69 | merchant_items |
| Tata CLiQ bedsheet | Shopping | Health | 0.67 | merchant_items |
| Cult.fit bandage consultation fee | Health | Education | 0.66 | merchant_items |
| lue Dart sitching charges | Other | Bills & Utilities | 0.66 | merchant_items |
| Tata CLiQ earphones | Shopping | Health | 0.66 | merchant_items |
| Blue Dart misc | Other | Food & Dining | 0.65 | merchant_items |
| Blue Dart msc | Other | Food & Dining | 0.65 | merchant_items |
| Amazon Prime water park | Entertainment | Shopping | 0.65 | merchant_items |
| VITMIN D3 OINTMENT DNTAL CLEANING BANDAE LIPID PROFILE | Health | Other | 0.63 | items_only |
| MTR jeera rice brownie cheesecake mc aloo tikki | Food & Dining | Groceries | 0.62 | merchant_items |
| SpiceJet tatkal pnr room charges | Travel | Bills & Utilities | 0.62 | merchant_items |

## Top confusions

| true | predicted | count |
|---|---|---|
| Other | Food & Dining | 23 |
| Shopping | Groceries | 22 |
| Food & Dining | Shopping | 19 |
| Shopping | Health | 15 |
| Entertainment | Shopping | 15 |
| Shopping | Food & Dining | 13 |
| Education | Shopping | 11 |
| Groceries | Food & Dining | 10 |
