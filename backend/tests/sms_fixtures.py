"""HAND-WRITTEN examples in the style of Indian bank and UPI messages. Not real transactions: the names, VPAs,
account endings and reference numbers are made up. (text, amount, direction, merchant, date or None)"""
SMS = [
    # HDFC
    ("Sent Rs.250.00\nFrom HDFC Bank A/C x1234\nTo CHAI POINT\nOn 05/11/26\nRef 612345678901\nNot You? Call 18002586161",
     250.0, "debit", "Chai Point", "2026-11-05"),
    ("Rs 1,499.00 spent on HDFC Bank Card x4321 at DECATHLON SPORTS on 2026-11-07:19:22:10. Not you? Call 18002586161",
     1499.0, "debit", "Decathlon Sports", "2026-11-07"),
    ("HDFC Bank: Rs. 25000.00 credited to a/c XX1234 on 01-11-26 by a/c linked to VPA employer@okhdfcbank (UPI Ref No 6123)",
     25000.0, "credit", "employer@okhdfcbank", "2026-11-01"),
    # SBI
    ("Dear UPI user A/C X5678 debited by 85.0 on date 03Nov26 trf to RAMESH KIRANA Refno 630712345678. If not u? call 1800111109. -SBI",
     85.0, "debit", "Ramesh Kirana", "2026-11-03"),
    ("Your A/C XXXXX5678 has credit of Rs 1200.00 on 02/11/26 by NEFT from ACME TRADERS. -SBI",
     1200.0, "credit", "Acme Traders", "2026-11-02"),
    # ICICI
    ("ICICI Bank Acct XX901 debited for Rs 640.00 on 06-Nov-26; SWIGGY credited. UPI:631122334455. Call 18002662 for dispute.",
     640.0, "debit", "Swiggy", "2026-11-06"),
    ("INR 2,350.75 spent using ICICI Bank Card XX3007 on 09-Nov-26 on AMAZON PAY IN E. Avl Limit: INR 1,20,000.00.",
     2350.75, "debit", "Amazon Pay In E", "2026-11-09"),
    # Axis
    ("INR 180.00 debited\nA/c no. XX2468\n08-11-26, 21:14:05\nUPI/P2M/631300112233/RAPIDO\nNot you? SMS BLOCKUPI",
     180.0, "debit", "Rapido", "2026-11-08"),
    ("Spent INR 799\nAxis Bank Card no. XX1357\n10-11-26 11:20:44 IST\nNETFLIX COM\nAvl Limit: INR 90000",
     799.0, "debit", "Netflix Com", "2026-11-10"),
    # Kotak
    ("Sent Rs.60.00 from Kotak Bank AC X7788 to auto.driver22@ybl on 11-11-26.UPI Ref 631500998877. Not you, https://kotak.com/KBANKT/Fraud",
     60.0, "debit", "auto.driver22@ybl", "2026-11-11"),
    ("Received Rs.500.00 in your Kotak Bank AC X7788 from priya.friend@okaxis on 12-11-26.UPI Ref:631600112211.",
     500.0, "credit", "priya.friend@okaxis", "2026-11-12"),
    # UPI apps
    ("You paid ₹320.00 to MedPlus Pharmacy using Google Pay on 13 Nov 2026. UPI transaction ID: 631700554433",
     320.0, "debit", "MedPlus Pharmacy", "2026-11-13"),
    ("Paid Rs. 45 to Balaji Tea Stall via PhonePe on 14/11/2026. Txn ID T2611141234",
     45.0, "debit", "Balaji Tea Stall", "2026-11-14"),
    ("Paid Rs.999 to Airtel Prepaid from Paytm. UPI Ref: 631900001111; Order ID: 7788. 15 Nov 2026, 10:05 AM",
     999.0, "debit", "Airtel Prepaid", "2026-11-15"),
    ("₹1,000 received from Suresh K on Google Pay. 16 Nov 2026", 1000.0, "credit", "Suresh K", "2026-11-16"),
    # no date in the message
    ("Rs 130.00 debited from A/c XX1111 for UPI to zomato@hdfcbank. Ref 1234567890", 130.0, "debit", "zomato@hdfcbank", None),
]
NOT_TRANSACTIONS = [
    "123456 is your OTP for txn of Rs 500.00 at FLIPKART. Do not share it with anyone.",
    "Your electricity bill of Rs 1,860 is due on 05/11/26. Pay now at example.in",
    "Get a personal loan of Rs 5,00,000 at 10.5%! Apply now.",
    "Your a/c XX1234 balance is Rs 12,345.67 as on 05/11/26.",
    "Rs 500 cashback is waiting for you, claim today!",
    "UPI mandate: Rs 199 will be debited on 20/11/26 for NETFLIX.",
    "Txn of Rs 899.00 at MYNTRA declined on card XX4321 due to insufficient balance.",
]
