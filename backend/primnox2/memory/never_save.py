"""Things memory never keeps, however it is asked.

A memory is replayed into every later prompt and shown in the Memory tab, so a
card number or a national ID number written into one would be copied around for
ever. Four kinds are refused outright: government ID numbers, financial account
numbers, criminal history and immigration status. Checked in `service._vet`, so
an explicit "remember this", an import and an edit all meet it.

The checks are deliberately narrow. A number is refused only when its own
arithmetic says it is that kind of number (a card passes the Luhn check, an IBAN
passes mod 97) or a label says so ("account number: 123456"), so an order
number or a phone number is not caught.
"""
from __future__ import annotations

import re

_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[ -]\d{4}[ -]\d{4}(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
_LABELLED_NUMBER = re.compile(
    r"\b(?:bank |savings |checking |current )?account (?:number|no\.?|#)|routing (?:number|no\.?)|"
    r"\bifsc\b|\bsort code\b|\bswift\b|\bcvv\b|\bcard (?:number|no\.?)|"
    r"\bssn\b|social security (?:number|no\.?)|\baadhaar\b|\baadhar\b|\bpan (?:number|card number|no\.?)|"
    r"passport (?:number|no\.?)|driver'?s? licen[cs]e (?:number|no\.?)|national (?:id|insurance)(?: number| no\.?)?|"
    r"tax (?:id|identification number)|\bnino\b",
    re.IGNORECASE)
_HAS_LONG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{5,}")
_CRIMINAL = re.compile(
    r"\b(?:criminal (?:history|record)|criminal conviction|convicted of|has a record for|arrest record|"
    r"served time|was in prison|sentenced to)\b", re.IGNORECASE)
_IMMIGRATION = re.compile(
    r"\b(?:immigration status|visa status|citizenship status|undocumented|asylum (?:seeker|claim|case)|"
    r"green card (?:status|application)|work permit status|overstayed (?:a |their |his |her )?visa)\b",
    re.IGNORECASE)


def _luhn(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        flip = not flip
    return total % 10 == 0


def _iban_ok(raw: str) -> bool:
    s = raw.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    number = "".join(str(int(ch, 36)) for ch in moved)
    return int(number) % 97 == 1


def reason(text: str) -> str | None:
    """Why this text may not be stored, or None when it may."""
    for m in _CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn(digits):
            return "a payment card number"
    for m in _IBAN.finditer(text):
        if _iban_ok(m.group()):
            return "a bank account number"
    if _SSN.search(text) or _AADHAAR.search(text):
        return "a government ID number"
    for label in _LABELLED_NUMBER.finditer(text):
        # A label alone ("I have an Aadhaar card") is fine; the label followed
        # by something that is written like the number is not.
        tail = text[label.end():label.end() + 40]
        digits = re.sub(r"\D", "", tail)
        if len(digits) >= 6 and _HAS_LONG_ID.search(tail.lstrip(" :#-=is")):
            return "an account or ID number"
    if _CRIMINAL.search(text):
        return "criminal history"
    if _IMMIGRATION.search(text):
        return "immigration status"
    return None
