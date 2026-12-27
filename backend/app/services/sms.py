"""Read an Indian bank / UPI message (B3): amount, debit or credit, who, when.

Rules only, no model and no storage: the user pastes a message, checks the draft and saves it. Messages that are
not completed payments (OTP, reminders, offers, declined or future debits) are ignored. The formats are covered
by hand-written examples in tests/sms_fixtures.py; banks change their wording, so the user always confirms.
"""
from __future__ import annotations

import re

from ..pipeline.normalise import find_dates

NOT_A_PAYMENT = re.compile(
    r"\botp\b|one.?time password|\bis due\b|\bdue (on|date|by)\b|will be (debited|charged|deducted)|declined|\bfailed\b|"
    r"unsuccessful|insufficient|\bapply now\b|\bclaim\b|cashback|\bmandate\b|has requested|requesting|\bloan of\b", re.I)
DEBIT = re.compile(r"\b(debited|spent|sent|paid|withdrawn|purchase)\b", re.I)
CREDIT = re.compile(r"\b(credited|received|has credit|deposited|refunded)\b", re.I)
CURRENCY_AMOUNT = re.compile(r"(?:\brs\.?|\binr\b|₹)\s*(\d[\d,]*(?:\.\d{1,2})?)", re.I)
BARE_AMOUNT = re.compile(r"\b(?:debited|credited) (?:by|with|for) (\d[\d,]*(?:\.\d{1,2})?)", re.I)
END = r"(?=\s+(?:on|using|via|from|ref(?:no)?|upi)\b|\.\s|\.?\s*$|\.UPI|\n|;)"
WHO_DEBIT = [re.compile(p, re.I | re.M) for p in (
    rf"\btrf to (.+?){END}",                              # SBI UPI
    r";\s*(.+?) credited\b",                              # ICICI UPI
    r"\bUPI/P2[MA]/\d+/([^/\n]+)",                        # Axis UPI
    r"\bat (.+?) on \d",                                  # HDFC card
    r"\bon \d{1,2}-[a-z]{3}-\d{2,4} (?:on|at) (.+?)(?:\.\s|\.?$)",  # ICICI card
    r"\bIST\n(.+)$",                                      # Axis card: merchant on its own line
    rf"\bto (?!your\b|a/c\b)(.+?){END}",                  # HDFC / Kotak UPI, GPay, PhonePe, Paytm
    rf"\bat (.+?){END}",
)]
WHO_CREDIT = [re.compile(p, re.I | re.M) for p in (
    r"\bVPA (\S+)", rf"\bfrom (?!your\b|a/c\b)(.+?){END}", rf"\bby (?!a/c\b)(.+?){END}")]


def tidy_name(name: str) -> str:
    name = " ".join(name.split()).strip(" .-:*/")
    if "@" in name:
        return name  # a UPI address
    return " ".join(w.capitalize() if w.isupper() or w.islower() else w for w in name.split())


def _mode(text: str) -> str:
    if re.search(r"\b(credit |debit )?card\b", text, re.I):
        return "Card"
    if re.search(r"\b(neft|imps|rtgs)\b|net ?banking", text, re.I):
        return "Net Banking"
    if re.search(r"\bupi\b|google pay|phonepe|paytm|@\w+|^sent rs", text, re.I):
        return "UPI"
    return "Unknown"


def parse_sms(text: str) -> dict | None:
    """None when the text is not a completed payment."""
    text = text.replace("\r", "").strip()
    if NOT_A_PAYMENT.search(text):
        return None
    direction = "debit" if DEBIT.search(text) else "credit" if CREDIT.search(text) else None
    amount = BARE_AMOUNT.search(text) or CURRENCY_AMOUNT.search(text)
    if not direction or not amount:
        return None
    value = float(amount.group(1).replace(",", ""))
    if not 0 < value <= 10_000_000:
        return None
    who = next((m.group(1) for p in (WHO_DEBIT if direction == "debit" else WHO_CREDIT) if (m := p.search(text))), "")
    dates = find_dates(text)
    return {"amount": value, "direction": direction, "merchant": tidy_name(who)[:80],
            "date": dates[0].isoformat() if dates else None, "payment_mode": _mode(text)}


def split_messages(text: str) -> list[str]:
    """Several messages can be pasted at once, separated by an empty line."""
    return [m.strip() for m in re.split(r"\n\s*\n", text.replace("\r", "")) if m.strip()]
