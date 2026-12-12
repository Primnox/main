"""Things memory never keeps, however it is asked.

A memory is replayed into every later prompt and shown in the Memory tab, so a
card number or a national ID number written into one would be copied around for
ever. Four kinds are refused outright: government ID numbers, financial account
numbers, criminal history and immigration status, plus passwords and keys.
Checked in `service._vet`, so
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

# Passwords and keys: a memory is replayed into every prompt and shown on the
# Memory screen, so a saved password is a password copied everywhere. Caught
# by format (the prefixes real keys carry) or by a label followed by a value
# that looks like one: quoted, or containing a digit or symbol. "I forgot my
# password" and "the password is on the fridge" have no such value.
_KEY_FORMAT = re.compile(
    r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_SECRET_LABEL = re.compile(
    r"\b(?:pass(?:word|code|phrase)|pwd|pin(?: code)?|wi-?fi (?:key|password)|api[ _-]?key|"
    r"access[ _-]?token|auth[ _-]?token|secret[ _-]?key|client[ _-]?secret|private[ _-]?key)\b"
    # Only "for the wifi" / "to my account" may sit between label and value, so
    # "password manager is 1Password" and "token limit is 8000" are not caught.
    r"(?:\s+(?:for|to|of|on|at)\s+(?:the\s+|my\s+|our\s+)?[\w.'-]+)?"
    r"\s*(?:\bis\b|:|=)\s*(?P<value>[\"'`][^\"'`\n]{3,}[\"'`]|\S{4,})",
    re.IGNORECASE)


# Sensitive, but not forbidden: kept only when the person opts in (Memory screen
# > "Remember sensitive topics"). Narrow phrases rather than bare words, so
# "a health app" or "the Democratic Convention's schedule" is not caught.
_SENSITIVE = (
    ("health", re.compile(
        r"\b(?:diagnosed with|has been diagnosed|suffers? from|living with|treated for|prescribed|"
        r"takes? medication|on medication for|(?:has|have|had) "
        r"(?:cancer|diabetes|hiv|aids|epilepsy|asthma|depression|anxiety|adhd|autism|ptsd|bipolar|"
        r"schizophrenia|an eating disorder|a chronic (?:illness|condition|disease))|"
        r"(?:is|am|was) (?:pregnant|in therapy|in rehab|in recovery|bipolar|depressed|autistic)|"
        r"mental health (?:condition|issue|diagnosis)|chronic (?:illness|condition|disease))\b",
        re.IGNORECASE)),
    ("religion", re.compile(
        r"\b(?:is|am|was|are) (?:a |an )?(?:devout |practising |practicing |observant )?"
        r"(?:christian|catholic|muslim|jewish|hindu|buddhist|sikh|atheist|agnostic|mormon|"
        r"jehovah'?s witness|orthodox|protestant)\b|"
        r"\b(?:religion|religious beliefs?|faith) (?:is|are)\b|\b(?:goes|attends|prays) (?:to )?"
        r"(?:church|mosque|synagogue|temple|gurdwara)\b",
        re.IGNORECASE)),
    ("politics", re.compile(
        r"\b(?:votes?|voted|will vote|plans? to vote) (?:for|republican|democrat|labour|conservative|"
        r"liberal|green|bjp|congress)\b|"
        r"\b(?:is|am|are) (?:a |an )?(?:registered )?(?:republican|democrat|conservative|liberal|"
        r"socialist|communist|libertarian|trump supporter|maga)\b|"
        r"\bpolitical (?:views?|beliefs?|leanings?|affiliation|party)\b",
        re.IGNORECASE)),
    ("sexual orientation or gender identity", re.compile(
        r"\b(?:is|am|are|identifies as) (?:a |an )?(?:gay|lesbian|bisexual|pansexual|asexual|queer|"
        r"transgender|trans|non-?binary|straight)\b|\bsexual orientation\b|\bgender identity\b",
        re.IGNORECASE)),
)


def sensitive_topic(text: str) -> str | None:
    """The kind of sensitive topic a memory is about, or None."""
    for kind, pattern in _SENSITIVE:
        if pattern.search(text):
            return kind
    return None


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
    if _KEY_FORMAT.search(text):
        return "a password or access key"
    for m in _SECRET_LABEL.finditer(text):
        value = m.group("value").rstrip(".,;)")
        if value[:1] in "\"'`" or re.search(r"[\d\W_]", value):
            return "a password or access key"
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
