"""Stage 4b - bill details: what is printed on the bill besides merchant, date, total, tax and items.

    shop      address, gstin, phone
    bill      bill_no, time, currency
    amounts   subtotal, cgst, sgst, igst, other_tax (cess, VAT), service_charge, discount, round_off

Every detail is a Field (value, confidence, source, line) and is None when it is not printed or cannot be read.
Nothing here is guessed or worked out from other numbers. The details are kept apart from the five main fields:
they never change the total, and the user can correct or empty each of them before saving.

GSTIN: 15 characters, 2-digit state code + PAN (5 letters, 4 digits, 1 letter) + entity + "Z" + check character.
The check character catches a misread, so a GSTIN that passes it is trusted and one that fails is marked unsure.
"""
from __future__ import annotations

import re

from .extract import COMPANY, TRADE_WORD, Field, q
from .normalise import decimal_amounts

ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
TO_DIGIT = str.maketrans("OQDILZSGB", "000112568")
TO_LETTER = str.maketrans("0125688", "OIZSGBB")
GSTIN_SHAPE = "DDLLLLLDDDDLAZA"  # D digit, L letter, A either, Z the letter Z
AMOUNT_KEYS = ("subtotal", "cgst", "sgst", "igst", "other_tax", "service_charge", "discount", "round_off")
TEXT_KEYS = ("address", "gstin", "phone", "bill_no", "time", "currency")
DETAIL_KEYS = TEXT_KEYS + AMOUNT_KEYS

CUSTOMER = re.compile(r"\b(customer|cust|buyer|bill(ed)?\s*to|ship\s*to|guest|member|deliver(y|ed)?\s*to|name)\b", re.I)


def gstin_check_char(first14: str) -> str:
    """The official modulus-36 check character over the first 14 characters."""
    total = 0
    for i, c in enumerate(first14):
        p = ALNUM.index(c) * (2 if i % 2 else 1)
        total += p // 36 + p % 36
    return ALNUM[(36 - total % 36) % 36]


def repair_gstin(raw: str) -> str | None:
    """Letters and digits have fixed places in a GSTIN, so 0/O, 1/I, 5/S and similar misreads can be put right."""
    if len(raw) != 15:
        return None
    place = {"D": lambda c: c.translate(TO_DIGIT), "L": lambda c: c.translate(TO_LETTER),
             "Z": lambda c: "Z" if c == "2" else c, "A": lambda c: c}
    out = "".join(place[s](c) for c, s in zip(raw, GSTIN_SHAPE))
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", out):
        return None
    return out if 1 <= int(out[:2]) <= 38 or out[:2] in ("97", "99") else None  # state and territory codes


def extract_gstin(lines) -> Field:
    best: Field | None = None
    for i, ln in enumerate(lines):
        if CUSTOMER.search(ln.text):
            continue
        labelled = re.search(r"gst\s*(in|no|num|reg|id|#|[:.])", ln.text, re.I)
        # Tesseract reads the slashed zero of thermal print as "@"
        after = ln.text[labelled.end():] if labelled else ln.text
        text = re.sub(r"[^A-Z0-9 ]", " ", after.upper().replace("@", "0"))
        words = text.split()
        tries = words + (["".join(words[a:b]) for a in range(len(words)) for b in range(a + 2, min(a + 5, len(words) + 1))]
                         if labelled else [])  # "29 AABCU 9603R1ZM"
        for w in tries:
            g = repair_gstin(w)
            if not g:
                continue
            valid = gstin_check_char(g[:14]) == g[14]
            f = Field(g, 0.95 if valid else 0.45, "check character ok" if valid else "check character wrong", i)
            if best is None or f.confidence > best.confidence:
                best = f
    return best or Field(None, 0.0, "none")


PHONE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?(0?\d{2,4}[\s\-]\d{6,8}|[6-9]\d{4}[\s\-]?\d{5}|"
                   r"1800[\s\-]?\d{2,4}[\s\-]?\d{3,4})(?!\d)")
PHONE_LABEL = re.compile(r"\b(ph|phone|tel|telephone|mob|mobile|contact|call|customer\s*care)\b\s*(no)?\s*[.:#]?", re.I)


def extract_phone(lines) -> Field:
    """The shop's number only. Lines about the customer are skipped: that number is nobody else's business."""
    for i, ln in enumerate(lines):
        label = PHONE_LABEL.search(ln.text)
        care = re.search(r"customer\s*care", ln.text, re.I)
        if not label or (CUSTOMER.search(ln.text) and not care):
            continue
        # a number below the shop's header usually belongs to the customer
        if not care and i > 9:
            continue
        m = PHONE.search(ln.text, label.end())
        if m:
            return Field(" ".join(m.group(0).split()), min(0.9, 0.5 + 0.4 * q(ln)), "labelled", i)
    return Field(None, 0.0, "none")


BILL_NO = re.compile(r"\b(?:bill|invoice|inv|receipt|rcpt|memo|voucher|order|token|doc(?:ument)?)\s*"
                     r"(?:(?:no|num|number|id)\b|#)\s*[.:#\-]*\s*([A-Z0-9][A-Z0-9/\-]{0,24})", re.I)


def extract_bill_no(lines) -> Field:
    for i, ln in enumerate(lines):
        for m in BILL_NO.finditer(ln.text):
            value = m.group(1).strip("-/")
            if any(c.isdigit() for c in value):
                return Field(value.upper(), min(0.9, 0.35 + 0.55 * q(ln)), "labelled", i)
    return Field(None, 0.0, "none")


TIME = re.compile(r"(?<![\d:.])([01]?\d|2[0-3])\s?[:.]\s?([0-5]\d)(?:\s?[:.]\s?([0-5]\d))?\s*([ap]\.?m\.?)?(?![\d:%])", re.I)


def extract_time(lines) -> Field:
    for i, ln in enumerate(lines):
        labelled = re.search(r"\btime\b", ln.text, re.I)
        dated = re.search(r"\d[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\- ][A-Za-z]{3}[\- ]\d{2,4}", ln.text)
        for m in TIME.finditer(ln.text, labelled.end() if labelled else dated.end() if dated else 0):
            colon, half = ":" in m.group(0), (m.group(4) or "").lower().replace(".", "")
            if not (labelled or half or (dated and colon)) or (not colon and not labelled):
                continue
            hour = int(m.group(1))
            if half and hour > 12:
                half = ""
            hour = hour % 12 + (12 if half == "pm" else 0) if half else hour
            return Field(f"{hour:02d}:{m.group(2)}", min(0.9, (0.5 if labelled else 0.4) + 0.4 * q(ln)),
                         "labelled" if labelled else "next to the date" if dated else "am/pm", i)
    return Field(None, 0.0, "none")


CURRENCIES = [("INR", r"₹|\brs\b\.?|\binr\b|rupees?"), ("MYR", r"\brm\s*\d|\bmyr\b"), ("USD", r"\busd\b|(?<![A-Z])\$\s*\d"),
              ("EUR", r"€|\beur\b"), ("GBP", r"£|\bgbp\b"), ("AED", r"\baed\b"), ("SGD", r"\bsgd\b|\bs\$\s*\d")]


def extract_currency(lines) -> Field:
    counts: dict[str, list[int]] = {}
    for i, ln in enumerate(lines):
        for code, rx in CURRENCIES:
            if re.search(rx, ln.text, re.I):
                counts.setdefault(code, []).append(i)
    if any(re.search(r"\b(cgst|sgst|gstin)\b", ln.text, re.I) for ln in lines):
        counts.setdefault("INR", []).extend([0, 0])  # only Indian bills have these
    # one stray "$" or "€" is usually a misread character, so a foreign currency has to be printed twice
    counts = {c: at for c, at in counts.items() if c == "INR" or len(at) >= 2}
    if not counts:
        return Field(None, 0.0, "none")
    code = max(counts, key=lambda c: len(counts[c]))
    return Field(code, 0.9 if len(counts) == 1 else 0.6, "printed", counts[code][0])


ADDRESS_WORD = re.compile(
    r"\b(road|rd|street|st|nagar|sector|phase|floor|shop\s*no|plot|near|opp|opposite|main|cross|layout|colony|complex|mall|marg|"
    r"lane|chowk|bazaar|bazar|building|bldg|block|tower|village|dist|district|taluk|jalan|jln|taman|lot|lorong|"
    r"kawasan|bandar|persiaran|avenue|ave|highway|extn|extension|enclave|vihar|puram|bagh|gali)\b", re.I)
CITY = re.compile(
    r"\b(mumbai|delhi|bengaluru|bangalore|hyderabad|chennai|kolkata|pune|ahmedabad|jaipur|lucknow|noida|gurgaon|gurugram|kochi|"
    r"cochin|indore|bhopal|nagpur|surat|vadodara|coimbatore|mysuru|mysore|visakhapatnam|vijayawada|chandigarh|patna|goa|thane|"
    r"karnataka|maharashtra|kerala|tamil\s*nadu|telangana|andhra|gujarat|rajasthan|punjab|haryana|west\s*bengal|"
    r"selangor|johor|kuala\s*lumpur|penang|perak|melaka|kedah|pahang|sabah|sarawak)\b", re.I)
PINCODE = re.compile(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)|(?<!\d)\d{5}(?!\d)")
ADDRESS_STOP = re.compile(r"gstin|gst\s*(no|id|reg)|\b(inv|bill)\s*no|\b(ph|phone|tel|mob|fax|email|www|date|cashier|"
                          r"invoice|receipt|qty|fssai|cin|total|table|time|welcome|thank)\b|@", re.I)


REG_NO = re.compile(r"\b(co|company|reg|site)\b\.?\s*(no|reg)?|\d{4,7}\s?-\s?[A-Z]\b|formerly|licen[sc]ee", re.I)


def extract_address(lines, merchant_line: int | None = None) -> Field:
    """The run of lines near the top that looks most like an address: street words, a known city, a PIN code."""
    blocks: list[list[tuple[int, int]]] = [[]]  # runs of (line index, score); one plain line may sit inside a run
    for i, ln in enumerate(lines[:14]):
        text = ln.text.strip(" -,.|")
        if ADDRESS_STOP.search(text) or i == merchant_line or REG_NO.search(text) or sum(c.isalpha() for c in text) < 3:
            blocks.append([])
            continue
        score = (2 * bool(CITY.search(text)) + 2 * bool(PINCODE.search(text)) + bool(ADDRESS_WORD.search(text))
                 + (text.count(",") > 1))
        if not blocks[-1] and score < 2 and (COMPANY.search(text) or TRADE_WORD.search(text)):
            continue  # "AVENUE SUPERMARTS LTD" is the company, not the street
        if blocks[-1] and i - blocks[-1][-1][0] > 2:
            blocks.append([])
        if score:
            blocks[-1].append((i, score))
    best = max(blocks, key=lambda b: sum(s for _, s in b))
    points = sum(s for _, s in best)
    if points < 2:
        return Field(None, 0.0, "none")
    first, last = best[0][0], best[-1][0]
    block = lines[first:last + 1][:6]
    text = ", ".join(ln.text.strip(" -,.|") for ln in block)
    conf = min(0.85, 0.3 + 0.08 * min(4, points) + 0.25 * sum(q(ln) for ln in block) / len(block))
    return Field(re.sub(r"\s+", " ", text)[:200], conf, "header", first)


def _amount(lines, rx: str, skip: str = "", add_up: bool = False) -> Field:
    """The last amount with paise on the lines that match; percentages are taken off first."""
    found, confs, at = [], [], None
    for i, ln in enumerate(lines):
        if not re.search(rx, ln.text, re.I) or (skip and re.search(skip, ln.text, re.I)):
            continue
        vals = decimal_amounts(re.sub(r"@?\s*\d+(\.\d+)?\s*%", " ", ln.text))
        if vals:
            found.append(vals[-1])
            confs.append(q(ln))
            at = i if at is None else at
            if not add_up:
                break
    if not found or sum(found) == 0:  # "Discount 0.00" is on many bills and says nothing
        return Field(None, 0.0, "none")
    return Field(round(sum(found), 2), min(0.9, 0.35 + 0.55 * sum(confs) / len(confs)), "keyword", at)


GST_ID = r"gstin|gst\s*(no|reg|id)"


def extract_amounts(lines) -> dict[str, Field]:
    from .validate import round_off, subtotal
    out = {
        "cgst": _amount(lines, r"\bc\s*gst\b", GST_ID, add_up=True),
        "sgst": _amount(lines, r"\b(s|ut)\s*gst\b", GST_ID, add_up=True),
        "igst": _amount(lines, r"\bi\s*gst\b", GST_ID, add_up=True),
        "other_tax": _amount(lines, r"\bcess\b|\bvat\b", GST_ID, add_up=True),
        "service_charge": service_charge(lines),
        "discount": discount(lines),
    }
    sub, off = subtotal(lines), round_off(lines)
    at = next((i for i, ln in enumerate(lines) if re.search(r"sub\s*-?\s*tota", ln.text, re.I)), None)
    out["subtotal"] = Field(sub, min(0.9, 0.35 + 0.55 * q(lines[at])), "keyword", at) if sub is not None and at is not None \
        else Field(None, 0.0, "none")
    out["round_off"] = Field(off, 0.7, "keyword") if off else Field(None, 0.0, "none")
    return out


def discount(lines) -> Field:
    # "You saved" compares with the MRP; it was never part of this bill's sum
    return _amount(lines, r"\b(discount|disc|less|coupon|promo)\b", r"saved|saving|mrp|before|after|total\s*disc.*item")


def service_charge(lines) -> Field:
    return _amount(lines, r"\b(service|svc|serv|delivery|packing|packaging|handling)\s*(charges?|chg|chrg|fee)\b",
                   GST_ID + "|gst|tax")


def extract_details(lines, merchant_line: int | None = None) -> dict[str, dict]:
    fields = {
        "address": extract_address(lines, merchant_line), "gstin": extract_gstin(lines), "phone": extract_phone(lines),
        "bill_no": extract_bill_no(lines), "time": extract_time(lines), "currency": extract_currency(lines),
    } | extract_amounts(lines)
    return {k: fields[k].as_dict() for k in DETAIL_KEYS}


def detail_checks(details: dict[str, dict]) -> list[dict]:
    """Two things worth telling the user about the details; the arithmetic checks are in validate.py."""
    out, value = [], {k: d["value"] for k, d in details.items()}
    if value["currency"] not in (None, "INR"):
        out.append({"id": "currency", "status": "warn", "field": "total",
                    "message": f"This bill looks like it is in {value['currency']}. SpendLens keeps rupees and does not convert, "
                               "so enter the amount in rupees."})
    c, s = value["cgst"], value["sgst"]
    if (c is None) != (s is None) or (c is not None and s is not None and abs(c - s) > 0.05):
        out.append({"id": "gst_split", "status": "warn", "field": "tax",
                    "message": "CGST and SGST are always equal, but they were not read as equal here. Check the tax amounts."})
    return out
