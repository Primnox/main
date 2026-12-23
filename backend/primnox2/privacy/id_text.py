"""Phone numbers, and the numbers a state or a bank gives a person, found by their shape.

The model calls ten digits an amount or a postcode as readily as a phone number, and
splits a PAN over three labels. Of 40 phone numbers written as people write them the
patterns before this caught 3, and those only because dots made them look like an
IP address (docs/PII_REDTEAM.md). A number with a fixed form needs no guessing.

`find` gives (start, end, label). Every pattern is bounded (tests/test_stuck_text.py).
"""
from __future__ import annotations

import re

_PHONE_WORD = re.compile(
    r"(?i)\b(?:phone|ph|mob(?:ile)?|cell|tel|telephone|call|ring|text|sms|whats ?app|wa|number|no|num|contact|dial|fax|gpay|paytm"
    r"|phonepe|nambar|numbar)\b|नंबर|फ़?ोन|నంబర్|ఫోన్|எண்|নম্বর|ਨੰਬਰ|નંબર|ಸಂಖ್ಯೆ|നമ്പർ|☎|📞|📱")
_ABROAD = re.compile(r"(?<![\w+])\+\d[\d ().\-]{6,24}\d(?!\d)")
_INDIAN = re.compile(r"(?<![\w.+\-/])(?<!\d,)(?P<code>\(?\+?91\)?[ \-]{0,2}|0)?(?P<number>[6-9]\d?(?:[ .\-]?\d){8,9})(?!\d|[.,]\d)")
_AMERICAN = re.compile(r"(?<![\w.\-])(?:\+?1[ .\-]?)?(?:\(\d{3}\) ?|\d{3}[-.])\d{3}[-.]\d{4}(?!\d|[-.]\d)")
_LANDLINE = re.compile(r"(?<![\w.\-])0\d{2,4}[ \-]\d{3,4}[ \-]?\d{4}(?![\d\-])")
_IN_A_LINK = re.compile(r"(?i)(?:\bwa\.me/|\btel:|whatsapp\.com/send\?phone=)\+?(\d{8,15})(?!\d)")
# How ten digits are split up. In twos, or one by one, they are as likely a list of scores.
_SPLITS = {(10,), (5, 5), (3, 3, 4), (4, 3, 3), (3, 4, 3), (4, 6), (6, 4), (2, 4, 4), (2, 8), (2, 3, 3, 2), (3, 7), (4, 2, 4)}
_SAID = {w: str(i) for i, words in enumerate((
    "zero shunya sunya oh", "one ek", "two do", "three teen", "four chaar char", "five paanch panch", "six chhe chhah chah",
    "seven saat", "eight aath", "nine nau")) for w in words.split()}
_DIGIT_WORDS = re.compile(
    r"(?i)(?<!\w)(?:(?:" + "|".join(sorted(_SAID, key=len, reverse=True)) + r"|\d{1,5})[ ,\-]{1,3}){5,14}(?:"
    + "|".join(sorted(_SAID, key=len, reverse=True)) + r"|\d{1,5})(?!\w)")

_STATES = "AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|TN|TR|TS|TG|UK|UP|WB"
_PLATE = re.compile(r"(?<![A-Za-z0-9])(?:" + _STATES + r")[ \-]?\d{1,2}[ \-]?[A-Z]{1,3}[ \-]?\d{4}(?![A-Za-z0-9])")
_LICENCE = re.compile(r"(?<![A-Za-z0-9])(?:" + _STATES + r")[ \-]?\d{2}[ \-]?(?:19|20)\d{2}[ \-]?\d{7}(?!\d)")
_AADHAAR = re.compile(r"(?<![\d\-])(?<!\d )[2-9]\d{3}([ \-])\d{4}\1\d{4}(?![ \-]?\d)")
# The fourth letter says what kind of holder it is; after the word "PAN" any will do.
_PAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z](?![A-Za-z0-9])")
_PAN_SAID = re.compile(r"(?i)\bpan\b[^\n]{0,30}?(?<![A-Za-z0-9])([A-Z]{5}\d{4}[A-Z])(?![A-Za-z0-9])")
_GSTIN = re.compile(r"(?<![A-Za-z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])")
_CARD = re.compile(r"(?<![\d.\-])\d{4}([ .\-]?)\d{4}\1\d{4}\1\d{4}(?![\d\-]|\.\d)")
_SSN = re.compile(r"(?<![\d\-])\d{3}-\d{2}-\d{4}(?![\d\-])")
_UPI = re.compile(
    r"(?i)(?<![\w.\-])[\w.\-]{2,64}@(?:ok(?:axis|hdfcbank|icici|sbi)|ybl|ibl|axl|paytm|pt(?:yes|axis|hdfc|sbi)|upi|apl|yapl|rapl"
    r"|wa(?:icici|axis|hdfcbank|sbi)|sbi|icici|hdfcbank|axis(?:bank|b)|kotak|kmbl|freecharge|airtel|jio|postbank|fam|slc|ikwik"
    r"|naviaxis|superyes|cnrb|barodampay|unionbank(?:ofindia)?|uboi|idfc(?:bank|first)|federal|fbl|indus|yesbank|rbl|pnb|boi|cboi)(?![\w\-]|\.\w)")
# A number that is said to be one. Long enough that "account 2" and "policy 2024-25" are not.
_LABELLED = re.compile(
    r"(?i)(?<![A-Za-z])(?:passport|voter(?: ?id)?|epic|driving licen[cs]e|driver'?s? licen[cs]e|licen[cs]e|dl|uan|ration card|pf|esic?|aadh?aar"
    r"|(?:bank |savings |current )?account|a/c|acct|ac|customer id|cust id|crn|folio|roll|enrol?ment|employee id|emp id|mrn|abha|ssn"
    r"|national insurance|nino|tax id|tin)(?![A-Za-z])(?: ?(?:no|num|number|id|card)\b\.?| ?#){0,2}[ \t]{0,3}(?:is|was|hai|[:=#\-])?[ \t]{0,3}"
    r"(?P<value>(?=(?:[A-Z\-/]{0,8}\d){6})[A-Z0-9][A-Z0-9\-/]{5,24})(?![A-Z0-9])")
# Whose computer it is: C:\\Users\\priya, /home/priya.
_HOME = re.compile(r"(?i)(?:/home/|/Users/|[A-Z]:[\\/]{1,2}Users[\\/]{1,2})(?P<who>[^\s\\/:*?\"'<>|$%{}()\[\],;]{2,40})(?=[\\/]|\s|$|[\"'),;])")
_NOBODY = frozenset("""user users username name you me your-name yourname someone default public shared all runner root admin administrator
    ubuntu debian ec2-user pi vscode node app deploy build runneradmin guest test linuxbrew codespace gitpod jovyan""".split())
_A_YEAR = re.compile(r"(?:19|20)\d{2}[-/]\d{2,4}(?:[-/]\d{1,2})?")


def _digits(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _phones(text: str):
    for m in _ABROAD.finditer(text):
        if 8 <= len(_digits(m.group(0))) <= 15:
            yield m.start(), m.end()
    for m in _INDIAN.finditer(text):
        number = m.group("number")
        if len(_digits(number)) != 10:
            continue
        near = text[max(0, m.start() - 40):m.end() + 12]
        if tuple(len(g) for g in re.split(r"[ .\-]", number)) not in _SPLITS and not _PHONE_WORD.search(near):
            continue
        # 8589934592 is 2 to the 33rd: ten bare digits after an operator are arithmetic.
        if number.isdigit() and not m.group("code") and re.search(r"[=*/<>+%&|^\[]\s?$", text[max(0, m.start() - 2):m.start()]) \
                and not _PHONE_WORD.search(near):
            continue
        yield m.start(), m.end()
    for pattern in (_AMERICAN, _LANDLINE):
        for m in pattern.finditer(text):
            yield m.start(), m.end()
    for m in _IN_A_LINK.finditer(text):
        yield m.start(1), m.end(1)
    for m in _DIGIT_WORDS.finditer(text):
        said = "".join(_SAID.get(w, w) for w in re.split(r"[ ,\-]+", m.group(0).lower()))
        # Not "one two three four five six seven eight", which is counting.
        if 8 <= len(said) <= 13 and said not in "0123456789012" and not m.group(0).replace(" ", "").isdigit():
            yield m.start(), m.end()


def find(text: str) -> list[tuple[int, int, str]]:
    found = [(s, e, "PHONENUMBER") for s, e in _phones(text)]
    for pattern in (_PLATE, _LICENCE, _AADHAAR, _PAN, _GSTIN, _SSN, _UPI):
        found += ((m.start(), m.end(), "IDNUMBER") for m in pattern.finditer(text))
    found += ((m.start(1), m.end(1), "IDNUMBER") for m in _PAN_SAID.finditer(text))
    found += ((m.start("value"), m.end("value"), "IDNUMBER") for m in _LABELLED.finditer(text)
              if not _A_YEAR.fullmatch(m.group("value")))
    found += ((m.start(), m.end(), "CREDITCARDNUMBER") for m in _CARD.finditer(text) if _luhn(_digits(m.group(0))))
    found += ((m.start("who"), m.end("who"), "USERNAME") for m in _HOME.finditer(text)
              if m.group("who").lower() not in _NOBODY and m.group("who") != "…")
    return found
