"""Privacy Mirror — PII redaction layer, ported from V1's backend/privacy_mirror.py.

Primary: ai4privacy/deberta-v3-base-pii  (50+ entity types, local inference)
Fallback: regex patterns (instant, used until the model finishes loading)

The model is lazy-loaded in a background thread on first use so startup is
never blocked. `redact_text()` is always safe to call — it uses whichever
engine is ready at the time. Everything below this docstring is logic-for-logic
the same as V1: the gazetteer, the regex patterns and the per-label confidence
gates all came from measuring real leaks against the model (see the comments
inline), not from a spec, so they are ported rather than re-derived.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import sys
import threading
import unicodedata
from pathlib import Path
from typing import Optional

log = logging.getLogger("primnox2.privacy")

# ── Regex fallback ─────────────────────────────────────────────────────────────

# Gazetteer backstop for place names the NER model does not detect.
#
# Measured 2026-08-06: the DeBERTa model reliably tags US locations
# ("San Francisco" 0.999) but produces no span at all for Mumbai, Delhi,
# Chennai or Tokyo, so those leaked verbatim at every confidence threshold.
# That is the worst possible failure for this user base — the model's blind spot
# is exactly the set of cities most likely to appear in their text.
#
# Deliberately excludes names that are also ordinary English words (Reading,
# Nice, Mobile, Bath, Cork), which would over-redact normal prose. Requires an
# exact capitalised match on a word boundary.
_CITY_GAZETTEER = [
    # India
    "Mumbai", "Delhi", "New Delhi", "Bengaluru", "Bangalore", "Hyderabad",
    "Chennai", "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Surat", "Lucknow",
    "Kanpur", "Nagpur", "Indore", "Bhopal", "Patna", "Vadodara", "Coimbatore",
    "Kochi", "Visakhapatnam", "Bhubaneswar", "Chandigarh", "Guwahati", "Mysuru",
    "Thiruvananthapuram", "Noida", "Gurugram", "Gurgaon",
    # Rest of world
    "Tokyo", "Osaka", "Kyoto", "Beijing", "Shanghai", "Shenzhen", "Guangzhou",
    "Seoul", "Singapore", "Bangkok", "Jakarta", "Manila", "Hanoi", "Dubai",
    "Abu Dhabi", "Doha", "Riyadh", "Karachi", "Lahore", "Islamabad", "Dhaka",
    "Colombo", "Kathmandu", "Tehran", "Istanbul", "Cairo", "Nairobi", "Lagos",
    "Johannesburg", "Cape Town", "Casablanca",
    "Berlin", "Munich", "Hamburg", "Frankfurt", "Vienna", "Zurich", "Geneva",
    "Amsterdam", "Rotterdam", "Brussels", "Copenhagen", "Stockholm", "Oslo",
    "Helsinki", "Warsaw", "Prague", "Budapest", "Bucharest", "Athens",
    "Lisbon", "Porto", "Madrid", "Barcelona", "Valencia", "Seville",
    "Rome", "Milan", "Naples", "Turin", "Venice", "Florence",
    "Paris", "Lyon", "Marseille", "Toulouse", "Bordeaux",
    "London", "Manchester", "Birmingham", "Liverpool", "Leeds", "Glasgow",
    "Edinburgh", "Bristol", "Belfast", "Dublin", "Cardiff",
    "Moscow", "Kyiv", "Kiev", "Minsk", "Tbilisi",
    "Toronto", "Vancouver", "Montreal", "Ottawa", "Calgary",
    "Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Auckland",
    "Wellington", "Mexico City", "Guadalajara", "Bogota", "Lima", "Santiago",
    "Buenos Aires", "Montevideo", "Sao Paulo", "Rio de Janeiro", "Brasilia",
]

# ── Pattern backstop ───────────────────────────────────────────────────────────
#
# Deterministic rules that run beside the model, and alone when it is absent
# (beta.1 ships without one). Each rule is (label, pattern, validator):
#   * a pattern with a named group `v` redacts only that group (the value after
#     "password is", not the word "password");
#   * a validator gets the match and returns the (start, end) to redact, or None
#     to drop it. Checksums live there (IBAN mod-97, Luhn for IMEI), and so do
#     the shape checks that keep code, versions and hashes in clear.
#
# Measured against scripts/pii_redteam.py (held out): before these rules the
# patterns caught 0 of 40 phone layouts, 0 of 18 Indian IDs and 2 of 24
# credentials. Labels avoid underscores so a placeholder is always
# §LETTERS_n§ (see _LEFTOVER_PLACEHOLDER_RE).

_INDIAN_STATE_CODES = (
    "AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP"
    "|MZ|NL|OD|OR|PB|PY|RJ|SK|TN|TR|TS|UK|UP|WB"
)
# UPI handles of the large apps and banks. A list, not "anything@word": an
# @word with no dot is also an npm version, a mention or a local hostname.
_UPI_HANDLES = (
    "okaxis|okhdfcbank|okicici|oksbi|ybl|ibl|axl|paytm|ptyes|ptaxis|pthdfc|ptsbi"
    "|upi|apl|yapl|rapl|abfspay|axisbank|axisb|hdfcbank|icici|sbi|kotak|indus"
    "|federal|pnb|barodampay|boi|cnrb|unionbank|idfcbank|idfcfirst|aubank|rbl"
    "|yesbank|yesbankltd|jupiteraxis|fam|slice|freecharge|airtel|jio|waaxis"
    "|wahdfcbank|wasbi|waicici|ikwik|mahb|kvb|equitas|dbs|hsbc|citi|sc|timecosmos"
)
_IN_MOBILE = (
    r"[6-9]\d{9}"
    r"|[6-9]\d{4}[ .\-]\d{5}"
    r"|[6-9]\d(?:[ .\-]\d{2}){4}"
    r"|\(?[6-9]\d{2}\)?[ .\-]?\d{3}[ .\-]?\d{4}"
    r"|[6-9]\d\.\d{3}\.\d{3}\.\d{2}"
    r"|[6-9](?:[ .\-]\d){9}"
)
_PHONE_RE = (
    r"(?<![\w+.\-])(?:"
    r"(?:\(\+?91\)|\+?91)[ .\-]?(?:" + _IN_MOBILE + r")"
    r"|0(?:" + _IN_MOBILE + r")"
    r"|(?:" + _IN_MOBILE + r")"
    r"|\+[1-9]\d{0,2}(?:[ .\-]?\(?\d{1,5}\)?){1,5}"
    r"|\(\d{3}\) ?\d{3}-\d{4}"
    r"|\d{3}-\d{3}-\d{4}"
    r"|0\d{2,4}[ \-]\d{3,4}[ \-]?\d{4}"
    r")(?!\w|[.\-]\d)"
)
# A number said out loud, as people type it to dodge a filter or dictate it:
# "nine eight seven six…", "nau aath saat chhe…", "98765 four three two one".
# Claimed only at eight digits or more in an unbroken run, because "ek", "do"
# and "one" are also ordinary words.
_DIGIT_WORDS = {
    "zero": 1, "oh": 1, "one": 1, "two": 1, "three": 1, "four": 1, "five": 1,
    "six": 1, "seven": 1, "eight": 1, "nine": 1, "double": 0, "triple": 0,
    "shunya": 1, "shoonya": 1, "sunya": 1, "ek": 1, "do": 1, "teen": 1, "char": 1,
    "chaar": 1, "paanch": 1, "panch": 1, "chhe": 1, "chhah": 1, "che": 1, "saat": 1,
    "aath": 1, "nau": 1, "nao": 1,
}
_NUMBER_TOKEN = r"(?:\d+|" + "|".join(sorted(_DIGIT_WORDS, key=len, reverse=True)) + r")"
_SPOKEN_NUMBER_RE = (r"(?i)(?<![\w])" + _NUMBER_TOKEN + r"(?:[ ,\-]+" + _NUMBER_TOKEN + r"){4,}(?![\w])")


def _v_spoken_number(text: str, m: "re.Match"):
    tokens = re.split(r"[ ,\-]+", m.group(0).lower())
    if not any(not t.isdigit() for t in tokens):
        return None                                   # all numerals: the phone rule's job
    digits = sum(len(t) if t.isdigit() else _DIGIT_WORDS.get(t, 0) for t in tokens)
    return (m.start(), m.end()) if digits >= 8 else None


_HASH_CONTEXT_RE = re.compile(
    r"(?i)\b(?:git|commit|sha\d*|md5|hash|checksum|digest|checkout|revert|cherry-pick|rebase|blob|tree)\b\W{0,12}$")
_TRAILING_PUNCT = ".,;:)]}>'\""


def _digit_count(s: str) -> int:
    return sum(ch.isdigit() for ch in s)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _whole(text: str, m: "re.Match") -> "tuple[int, int] | None":
    return (m.start("v"), m.end("v")) if "v" in m.re.groupindex else (m.start(), m.end())


def _v_phone(text: str, m: "re.Match"):
    return (m.start(), m.end()) if 8 <= _digit_count(m.group(0)) <= 15 else None


def _v_secret_value(text: str, m: "re.Match"):
    """The value after `password is` / `API_KEY=`. A secret has a digit or a
    symbol in it; `tokenizer.encode(text)` and `created_at_desc` are code."""
    s, e = m.start("v"), m.end("v")
    while e > s and text[e - 1] in _TRAILING_PUNCT:
        e -= 1
    value = text[s:e]
    if len(value) < 4 or "(" in value or value.lower() in {"is", "hai", "none", "null", "true", "false"}:
        return None
    if re.fullmatch(r"[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)+", value):
        return None                                   # module.attr
    if not re.search(r"[\d\W_]", value) or re.fullmatch(r"[a-z]+(?:_[a-z]+)+", value):
        return None                                   # a plain word or snake_case name
    return s, e


def _v_api_key(text: str, m: "re.Match"):
    s, e = m.start("v"), m.end("v")
    value = text[s:e]
    if not any(ch.isdigit() for ch in value) or text[e:e + 1] == "(":
        return None                                   # `cache_key = build_cache_key_for_user(...)`
    return s, e


def _v_generic_key(text: str, m: "re.Match"):
    value = m.group(0)
    if re.fullmatch(r"[0-9a-fA-F]+", value) and _HASH_CONTEXT_RE.search(text[max(0, m.start() - 40):m.start()]):
        return None                                   # a git SHA or a checksum someone was given
    return m.start(), m.end()


def _v_ipv4(text: str, m: "re.Match"):
    if _VERSION_CONTEXT_RE.search(text[max(0, m.start() - 24):m.start()]):
        return None                                   # "version 4.2.1.0"
    return m.start(), m.end()


def _v_id_value(text: str, m: "re.Match"):
    """An ID after its keyword (`a/c 3123…`, `passport K12…`): at least four
    digits, and a trailing word of letters only (`SBI`) is not part of it."""
    s, e = m.start("v"), m.end("v")
    value = text[s:e]
    trimmed = re.sub(r"(?:[ \-/][A-Z]+)+$", "", value)
    e = s + len(trimmed)
    return (s, e) if _digit_count(trimmed) >= 4 else None


def _v_iban(text: str, m: "re.Match"):
    raw = re.sub(r"\s", "", m.group(0))
    if not 15 <= len(raw) <= 34:
        return None
    moved = raw[4:] + raw[:4]
    number = "".join(str(int(ch, 36)) for ch in moved)
    return (m.start(), m.end()) if int(number) % 97 == 1 else None


def _v_ipv6(text: str, m: "re.Match"):
    value = m.group(0)
    if value.count(":") < 2 or len(value) < 6:
        return None
    try:
        ipaddress.IPv6Address(value)
    except ValueError:
        return None
    return m.start(), m.end()


def _v_imei(text: str, m: "re.Match"):
    digits = re.sub(r"\D", "", m.group(0))
    return (m.start(), m.end()) if len(digits) == 15 and _luhn_ok(digits) else None


# Order matters where two rules claim the same characters with the same start:
# the earlier one wins the merge. A dotted phone number is also IPv4-shaped
# ('98.765.432.10'), and a UPI id begins with a phone number.
_REGEX_RULES: list[tuple[str, "re.Pattern", object]] = [
    ("EMAIL", re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"), None),
    ("UPI", re.compile(r"(?<![\w.@\-])[A-Za-z0-9][\w.\-]{1,255}@(?i:" + _UPI_HANDLES + r")(?![\w.@\-])"), None),
    ("SECRET", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*(?P<v>[\s\S]+?)\s*-----END [A-Z ]*PRIVATE KEY-----"), None),
    ("SECRET", re.compile(
        r"(?<![\w\-])(?:sk-(?:proj-|ant-[a-z0-9]+-)?[A-Za-z0-9_\-]{20,}"
        r"|[sr]k_(?:live|test)_[A-Za-z0-9]{16,}"
        r"|xox[abprs]-[A-Za-z0-9\-]{10,}"
        r"|(?:AKIA|ASIA)[0-9A-Z]{16}"
        r"|gh[pousr]_[A-Za-z0-9]{30,}"
        r"|github_pat_[A-Za-z0-9_]{30,}"
        r"|glpat-[A-Za-z0-9_\-]{20,}"
        r"|AIza[0-9A-Za-z_\-]{35}"
        r"|eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})(?![\w\-])"), None),
    # An assignment whose NAME says it holds a secret, in any case:
    # OPENAI_API_KEY=…, aws_secret_access_key = …, DATABASE_PASSWORD=…
    ("SECRET", re.compile(
        r"(?<![A-Za-z0-9])[A-Za-z0-9_]*(?i:api_?key|secret|token|passw(?:or)?d|pwd|access_?key|private_?key)"
        r"[A-Za-z0-9_]*[\"']?\s*[:=]\s*[\"']?(?P<v>[^\s\"',;]{4,})"), _v_secret_value),
    ("PASSWORD", re.compile(
        r"(?i:\b(?:password|passwd|pwd|passcode|pass\s?word)\b)(?:\s+(?i:is|hai|was|=)\b)?\s*[:=]?\s*[\"']?"
        r"(?P<v>[^\s\"']{4,64})"), _v_secret_value),
    ("PASSWORD", re.compile(r"(?i:\blogin\b)\s+\S+\s*/\s*(?P<v>\S{4,64})"), _v_secret_value),
    ("API_KEY", re.compile(
        r"(?:api_key|secret|password|token|key)[\"']?\s*[:=]\s*[\"']?(?P<v>[a-zA-Z0-9_\-\.]{16,})[\"']?"), _v_api_key),
    # Digits right after a word that says they are a secret. The model missed
    # both "'upi_pin': 4821" and "door code: 7731" (2026-11-24, before and
    # after the shape rules), so the backstop takes them whatever it thinks.
    ("PIN", re.compile(
        r"(?i)(?<![A-Za-z])(?:pin|otp|cvv|cvc|passcode|(?:door|access|security|lock|locker|gate"
        r"|verification|confirmation|login|wifi)\s*code)[\"']?\s*(?:is|:|=)?\s*[\"']?(?P<v>\d(?:[ \-]?\d){2,7})\b"), None),
    ("CARDEXPIRY", re.compile(
        r"(?i:\b(?:exp(?:iry|ires|iration)?|valid\s*(?:thru|through|till|until))\b)\.?\s*[:=]?\s*"
        r"(?P<v>(?:0[1-9]|1[0-2])\s*/\s*(?:\d{4}|\d{2}))(?!\d)"), None),
    # Named as the model names it, so _merge_and_gate joins the two: as
    # "CREDIT_CARD" it was a different label, the model's '4' kept the start,
    # and one card reached the provider as two placeholders (2026-11-24).
    ("CREDITCARDNUMBER", re.compile(r"\b\d{4}([-\s.]?)\d{4}\1\d{4}\1\d{4}\b"), None),
    ("CREDITCARDNUMBER", re.compile(r"\b3[47]\d{2}[ \-]?\d{6}[ \-]?\d{5}\b"), None),
    ("AADHAAR", re.compile(r"(?<![\w.\-])[2-9]\d{3}([ \-])\d{4}\1\d{4}(?!\w|[.\-]\d)"), None),
    ("AADHAAR", re.compile(r"(?i:\b(?:aadhaa?r|uid(?:ai)?)\b)[^\d\n]{0,25}?(?P<v>\d{12})(?!\d)"), None),
    ("PAN", re.compile(r"(?<![A-Za-z0-9])(?i:[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z])(?![A-Za-z0-9])"), None),
    ("PHONEIMEI", re.compile(r"(?<![\d\-])\d{2}-?\d{6}-?\d{6}-?\d(?![\d\-])"), _v_imei),
    ("PHONENUMBER", re.compile(_PHONE_RE), _v_phone),
    ("PHONENUMBER", re.compile(_SPOKEN_NUMBER_RE), _v_spoken_number),
    ("IDNUMBER", re.compile(
        r"(?i:\b(?:a/c|acc(?:oun)?t|account|uan|epic|voter\s*id|passport|dl|driving\s*licen[cs]e"
        r"|ration\s*card|esic|gstin)(?![A-Za-z]))(?:\s*(?i:no\.?|num(?:ber)?|#|id)(?![A-Za-z]))?\s*[:\-#]?\s*"
        r"(?:(?i:is)\s+)?(?P<v>[A-Z0-9](?:[A-Z0-9]|[ \-/](?=[A-Z0-9])){5,22})"), _v_id_value),
    ("VEHICLEVRM", re.compile(
        r"(?<![A-Za-z0-9])(?:" + _INDIAN_STATE_CODES + r")[ \-]?\d{1,2}[ \-]?[A-Z]{1,3}[ \-]?\d{4}(?![A-Za-z0-9])"),
     None),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b"), _v_iban),
    ("MAC", re.compile(
        r"(?<![\w:\-])(?:(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}|(?:[0-9A-Fa-f]{4}\.){2}[0-9A-Fa-f]{4})(?![\w:\-])"),
     None),
    ("IPV6", re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])"), _v_ipv6),
    ("NEARBYGPSCOORDINATE", re.compile(
        r"(?<![\d.])-?\d{1,2}\.\d{3,8},\s*-?\d{1,3}\.\d{3,8}(?![\d.])"), None),
    ("NEARBYGPSCOORDINATE", re.compile(
        r"(?i:\blat(?:itude)?\b)\s*[:=]?\s*(?P<v>-?\d{1,2}\.\d{3,8}[,\s]+(?i:(?:long(?:itude)?|lng|lon)\b)?"
        r"\s*[:=]?\s*-?\d{1,3}\.\d{3,8})"), None),
    ("IPV4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), _v_ipv4),
    ("GENERIC_KEY", re.compile(r"\b[a-zA-Z0-9]{32,}\b"), _v_generic_key),
    # Longest-first so "New Delhi" wins over "Delhi".
    ("CITY", re.compile(r"\b(?:" + "|".join(
        re.escape(c) for c in sorted(_CITY_GAZETTEER, key=len, reverse=True)) + r")\b"), None),
]


def _regex_spans(text: str) -> list[dict]:
    """Every pattern-rule match over `text`, as spans. Score 1.0: a regex
    match is deterministic, so it is never what a confidence gate should be
    second-guessing."""
    spans: list[dict] = []
    for label, pattern, validator in _REGEX_RULES:
        for m in pattern.finditer(text):
            where = validator(text, m) if validator else _whole(text, m)
            if not where:
                continue
            s, e = where
            if s >= e:
                continue
            spans.append({"start": s, "end": e, "label": label, "text": text[s:e], "score": 1.0})
    return spans


# What a value can be written with that hides it from both the patterns and
# the model, measured in docs/PII_REDTEAM.md: a zero-width space or ZWNJ inside
# a name (pasted Indic text), a soft hyphen (copied from a PDF), an NBSP
# between first name and surname, Devanagari, Telugu or full-width digits from
# an IME. Detection runs on a normalised copy and every span is mapped back to
# the original characters, so the text the provider gets is the user's own
# with only the PII replaced, and the round trip stays exact.
# U+FE0F and U+20E3 make 9️⃣ out of 9.
_INVISIBLE_CHARS = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e\ufe0f\u20e3")
_SPACE_CHARS = frozenset("\u00a0\u2007\u202f\u2009\u200a\u2002\u2003\u2004\u2005\u2006\u2008\u205f\u3000")
_QUOTE_MAP = {"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"'}


def _normalise_for_detection(text: str) -> "tuple[str, list[int] | None]":
    """(normalised text, index of each normalised char in `text`), or
    (text, None) when nothing needed changing."""
    if text.isascii():
        return text, None
    out: list[str] = []
    index: list[int] = []
    changed = False
    for i, ch in enumerate(text):
        if ch in _INVISIBLE_CHARS:
            changed = True
            continue
        new = ch
        if ch in _SPACE_CHARS:
            new = " "
        elif ch in _QUOTE_MAP:
            new = _QUOTE_MAP[ch]
        elif "\uff01" <= ch <= "\uff5e":
            new = chr(ord(ch) - 0xFEE0)               # full-width ASCII
        elif not ch.isascii() and ch.isdecimal():
            new = str(unicodedata.decimal(ch))        # ९ ౯ ٩ -> 9
        changed = changed or new != ch
        out.append(new)
        index.append(i)
    if not changed:
        return text, None
    return "".join(out), index


def _regex_redact(text: str) -> str:
    if not text:
        return text
    norm, index = _normalise_for_detection(text)
    spans = _merge_and_gate(norm, _regex_spans(norm))
    if index is not None:
        spans = _map_spans_back(text, spans, index)
    for sp in sorted(spans, key=lambda x: x["start"], reverse=True):
        label = sp["label"]
        repl = ("[REDACTED]" if label in ("API_KEY", "SECRET", "PASSWORD")
                else "[PIN]" if label == "PIN" else f"[{label}]")
        text = text[:sp["start"]] + repl + text[sp["end"]:]
    if spans:
        log.debug(f"regex redacted {len(spans)} items")
    return text


def _map_spans_back(original: str, spans: list[dict], index: list[int]) -> list[dict]:
    out = []
    for sp in spans:
        s, e = index[sp["start"]], index[sp["end"] - 1] + 1
        out.append({**sp, "start": s, "end": e, "text": original[s:e]})
    return out


# ── DeBERTa model (lazy, background) ──────────────────────────────────────────

_MODEL_ID = "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2"

_pipeline = None          # transformers NER pipeline, set when ready
_model_loading = False
_model_failed = False
_load_lock = threading.Lock()

# Entity types the model returns that we want to redact.
# The model uses IOB2 tags: B-LABEL / I-LABEL  (begin / inside)
# Full label list: https://huggingface.co/ai4privacy/deberta-v3-base-pii
# Confidence gate for a model-detected entity.
#
# This was 0.80, chosen as if false positives and false negatives cost the same.
# They do not. A false negative ships real PII to a third-party provider and is
# unrecoverable. A false positive replaces a word with a placeholder that
# ScrubSession.rehydrate() puts back before the user ever sees it — so the user
# pays almost nothing for over-redaction.
#
# Measured at 0.80 (see V1's bench_scrubber.py): "London" scored 0.777,
# "California" 0.757 — both just under the gate, both leaked verbatim.
_NER_MIN_SCORE = 0.40

# Labels that fire on bare integers and therefore need a much higher bar.
#
# Over-redaction is NOT free, despite rehydration: the placeholder is restored
# before the user sees the answer, but the cloud model reasons on the scrubbed
# text. Redacting "exit code 137" to §CREDITCARDCVV§ hides the one token the
# model needed, and it answers worse.
#
# Measured 2026-08-06 — the separation is clean:
#   real  "my cvv is 921 / pin is 4432"     -> 0.99+
#   spurious  "exit code 137"  CVV          -> 0.638
#             "scale replicas to 12"  AGE   -> 0.564
#             "exit code 255"  BUILDINGNUM  -> 0.859
_NER_MIN_SCORE_BY_LABEL: dict[str, float] = {
    "CREDITCARDCVV": 0.90,
    "PIN": 0.90,
    "AGE": 0.90,
    "HEIGHT": 0.90,
    "AMOUNT": 0.90,
    "BUILDINGNUMBER": 0.90,
    "MASKEDNUMBER": 0.90,
    # The single most destructive label on technical text, and it had no gate
    # at all — so it ran at the 0.40 default and shredded anything tabular.
    #
    # Measured on a markdown table of model specs, every one of these was
    # KEPT and replaced with a placeholder before the text reached the model:
    #   ' | ~' 0.857   'BERT' 0.686   ' MB' 0.697   ' GB' 0.694
    #   'a-v3 | 184M |' 0.812         ' Apache 2.0' 0.932
    # Pasting one comparison table produced 33 redactions and the reply came
    # back citing invented numbers, because the model was reading around
    # thirty-three holes. `AMOUNT` in the same paste was correctly dropped —
    # it had a gate. This label just never got one.
    #
    # 0.99 rather than 0.90 because the separation is at the very top of the
    # range and it is unusually clean: real user-agent strings score exactly
    # 1.0 ("Mozilla/5.0 (Windows NT 10.0...)" and the iPhone equivalent both
    # 1.000), while the worst technical false positive measured is 0.961
    # ('torch==2.4.0 numpy>=1.26'). Nothing real is lost at this gate.
    "USERAGENT": 0.99,
    # Measured live, 2026-08-30: asked to generate a real PPTX/PDF, the model
    # wrote ordinary reportlab/pptx code, and re-scrubbing that code on the
    # next step (same mechanism as the assistant's-own-output problem
    # documented at _is_internal_id_fragment) shredded it as IPV6 at 0.85–0.89
    # confidence — comfortably above the 0.80 default gate, so this had no
    # protection at all until now:
    #   'HexColor("#1F2A44"'        0.865   'leftMargin=0.9 * inch'   0.852
    #   'topMargin=0.85 * inch'     0.892   a bare 'Margin'           0.877
    # Fourteen of sixteen redactions across two ordinary code-generation
    # turns were this one label. It is not free even though rehydration
    # restores the real code before it runs (confirmed: execution succeeded
    # both times) — the model reads its OWN mangled code back on the next
    # step and reasons from holes, the same failure this file already
    # documents for AMOUNT above. Gate at 0.90, the same round number used
    # for every other ungated label above — the highest spurious score
    # measured is 0.892, comfortably under it.
    "IPV6": 0.90,
    # Measured live, 2026-08-30: asked "what's the risk rating on the zircon
    # falcon project again?" (a project codename, not an address), the
    # model's OWN CURRENT message — not resent history, the live turn — got
    # "zircon falcon" tagged STREET at 0.70. The user's question then read
    # as "what's the risk rating on the §STREET_1§ project", and the model,
    # unable to connect a street placeholder to the "Zircon-Falcon project"
    # named in its (unscrubbed, system-role) memory context, stopped to ask
    # a clarifying question instead of just answering — the turn the user
    # was already directly asking about, broken by the layer meant to be
    # invisible when nothing sensitive is actually there.
    #   'zircon falcon' (spurious)        0.7013
    #   'Baker Street' / 'Maple Avenue' /
    #   'Sunset Boulevard' / 'Elm Street' (real)   0.9994-0.9997
    # Separation is as clean as USERAGENT's — 0.90 sits well clear on both
    # sides, so it stays the standard gate rather than reaching for 0.99.
    "STREET": 0.90,
    # No gate before, so it ran at the 0.40 default: 'vercel' went through as
    # STATE at 0.50. Real states measured 0.897 (Kerala) to 0.994; 0.85 sits
    # under all of them. It cannot separate 'spotify' (0.924) — _NEVER_SCRUB
    # does that — only the long tail below.
    "STATE": 0.85,
}

_REDACT_LABELS = {
    "ACCOUNTNAME", "ACCOUNTNUMBER", "AGE", "AMOUNT",
    "BIC", "BITCOINADDRESS", "BUILDINGNUMBER",
    "CITY", "COMPANYNAME", "COUNTY",
    "CREDITCARDCVV", "CREDITCARDISSUER", "CREDITCARDNUMBER",
    "DATE", "DOB", "EMAIL", "ETHEREUMADDRESS", "EYECOLOR",
    "FIRSTNAME", "GENDER", "HEIGHT", "IBAN",
    "IP", "IPV4", "IPV6",
    "JOBAREA", "JOBTITLE", "JOBTYPE",
    "LASTNAME", "LITECOINADDRESS", "MAC", "MASKEDNUMBER",
    "MIDDLENAME", "NEARBYGPSCOORDINATE",
    "PASSWORD", "PHONEIMEI", "PHONENUMBER", "PIN", "PREFIX",
    "SECONDARYADDRESS", "SEX", "SSN", "STATE", "STREET",
    "URL", "USERAGENT", "USERNAME",
    "VEHICLEVIN", "VEHICLEVRM", "ZIPCODE",
    # NOTE: TIME deliberately excluded — time-of-day isn't PII, the model often
    # echoes it, and an echoed §TIME_n§ that isn't in the map leaks to the user.
}

# Never scrub the app's / assistant's / providers' own identity. These aren't the
# user's PII; scrubbing them strips the model's own context (it stops knowing who
# it is) and floods the reveal with noise (e.g. "Primnox"→FIRSTNAME, "nox"→STATE).
_NEVER_SCRUB = {
    "primnox", "nox", "claude", "anthropic", "groq", "openai", "gpt", "chatgpt",
    "gemini", "google", "ollama", "llama", "mixtral", "qwen", "gemma", "deepseek",
    "ai", "assistant", "user", "system", "bot",
    # Apps and services people ask Primnox to open or drive. None of them is
    # personal data, and every one is the object of the request. Measured
    # 2026-09-26: "play counting the stars in spotify" tagged 'spotify' STATE
    # at 0.924 — real states score 0.897-0.994, so no gate separates them —
    # and repeat propagation then scrubbed it in every later turn. The model
    # was asked to control "the §STATE_1§ window" for eleven turns, said the
    # name "came through as a placeholder token", and never did the task.
    "spotify", "youtube", "youtube music", "netflix", "prime video", "twitch",
    "discord", "slack", "whatsapp", "telegram", "signal", "teams",
    "microsoft teams", "zoom", "skype", "outlook", "gmail", "notion",
    "obsidian", "chrome", "google chrome", "edge", "microsoft edge", "firefox",
    "brave", "opera", "safari", "notepad", "excel", "word", "powerpoint",
    "onenote", "vs code", "vscode", "visual studio", "github", "gitlab",
    "figma", "canva", "photoshop", "vlc", "steam", "docker", "vercel",
    "file explorer", "explorer", "calculator", "paint", "terminal",
}

# Measured 2026-08-30: "what's the capital of australia" scrubbed "australia"
# as STATE (no confidence gate exists for that label — it falls through to
# the 0.40 default), and the model, holding only a placeholder, guessed it
# must mean a US state and asked "which one, California or Texas?" — an
# ordinary geography question failed outright.
#
# This is NOT the same shape as the greeting/FIRSTNAME problem above, and the
# argument against a vocabulary fix there does not transfer here. A greeting
# is "every interjection and loanword in every language a user might type" —
# genuinely unbounded, no authority publishes the list, it grows with every
# language anyone tries. A country is a UN member state or one of a handful
# of well-known non-member territories: a finite, stable, OFFICIALLY
# ENUMERATED set that does not grow between conversations. This list finishes.
#
# Unconditional like _NEVER_SCRUB above, not gated to the STATE label: a
# country name mislabelled CITY or LOCATION would break the same way, and a
# country is not sensitive personal data under any label the model might
# reach for.
_COUNTRY_NAMES = {
    "afghanistan", "albania", "algeria", "andorra", "angola",
    "antigua and barbuda", "argentina", "armenia", "australia", "austria",
    "azerbaijan", "bahamas", "bahrain", "bangladesh", "barbados", "belarus",
    "belgium", "belize", "benin", "bhutan", "bolivia",
    "bosnia and herzegovina", "botswana", "brazil", "brunei", "bulgaria",
    "burkina faso", "burundi", "cambodia", "cameroon", "canada",
    "cape verde", "central african republic", "chad", "chile", "china",
    "colombia", "comoros", "costa rica", "croatia", "cuba", "cyprus",
    "czechia", "czech republic", "denmark", "djibouti", "dominica",
    "dominican republic", "ecuador", "egypt", "el salvador",
    "equatorial guinea", "eritrea", "estonia", "eswatini", "ethiopia",
    "fiji", "finland", "france", "gabon", "gambia", "georgia", "germany",
    "ghana", "greece", "grenada", "guatemala", "guinea", "guinea-bissau",
    "guyana", "haiti", "honduras", "hungary", "iceland", "india",
    "indonesia", "iran", "iraq", "ireland", "israel", "italy", "jamaica",
    "japan", "jordan", "kazakhstan", "kenya", "kiribati", "kosovo",
    "kuwait", "kyrgyzstan", "laos", "latvia", "lebanon", "lesotho",
    "liberia", "libya", "liechtenstein", "lithuania", "luxembourg",
    "madagascar", "malawi", "malaysia", "maldives", "mali", "malta",
    "marshall islands", "mauritania", "mauritius", "mexico", "micronesia",
    "moldova", "monaco", "mongolia", "montenegro", "morocco", "mozambique",
    "myanmar", "namibia", "nauru", "nepal", "netherlands", "new zealand",
    "nicaragua", "niger", "nigeria", "north korea", "north macedonia",
    "norway", "oman", "pakistan", "palau", "palestine", "panama",
    "papua new guinea", "paraguay", "peru", "philippines", "poland",
    "portugal", "qatar", "romania", "russia", "rwanda",
    "saint kitts and nevis", "saint lucia",
    "saint vincent and the grenadines", "samoa", "san marino",
    "sao tome and principe", "saudi arabia", "senegal", "serbia",
    "seychelles", "sierra leone", "singapore", "slovakia", "slovenia",
    "solomon islands", "somalia", "south africa", "south korea",
    "south sudan", "spain", "sri lanka", "sudan", "suriname", "sweden",
    "switzerland", "syria", "taiwan", "tajikistan", "tanzania", "thailand",
    "timor-leste", "togo", "tonga", "trinidad and tobago", "tunisia",
    "turkey", "turkmenistan", "tuvalu", "uganda", "ukraine",
    "united arab emirates", "united kingdom", "united states", "uruguay",
    "uzbekistan", "vanuatu", "vatican city", "venezuela", "vietnam",
    "yemen", "zambia", "zimbabwe",
    # Short/common forms real people actually type, alongside the formal
    # name above. Deliberately NOT "us" or "uk" — both are common enough as
    # ordinary English words (the pronoun "us", the fragment "uk" inside
    # other tokens) that exempting the bare two letters risks more than the
    # country abbreviation is worth; "usa" and "uae" don't have that problem.
    "usa", "uae", "ivory coast", "cote d'ivoire",
    "democratic republic of congo", "republic of congo", "congo",
    "burma", "holland",
}

# Measured 2026-08-30, the same afternoon as the country list above: "write
# an essay about the history of the roman empire" scrubbed "roman empire" as
# STATE too, and the model asked whether it meant a US state. A historical
# empire is a different, wider category than a sovereign country — there is
# no UN list to lean on, and a genuinely complete set (every empire, kingdom,
# caliphate, dynasty a student might ask about) is not bounded the way
# _COUNTRY_NAMES is. This is deliberately NOT that: it is the handful most
# likely to come up in an ordinary conversation or homework question, not an
# attempt at completeness — closer in spirit to the greeting list this file
# argues against than to the country list above, kept small on purpose.
# Widen it if a specific miss is measured, the same way the country list grew
# from one real failure; don't pre-populate it further from a history
# syllabus.
_HISTORICAL_POLITY_NAMES = {
    "roman empire", "byzantine empire", "ottoman empire", "british empire",
    "persian empire", "mongol empire", "holy roman empire",
    "austro-hungarian empire", "russian empire", "han dynasty",
    "ming dynasty", "qing dynasty", "aztec empire", "inca empire",
    "ancient rome", "ancient greece", "ancient egypt",
}

# Languages, which the model files under STATE: measured 2026-11-24, "how do i
# say 'where is the nearest metro station' in kannada and in telugu" reached
# the cloud model as "... in §STATE_1§ and in §STATE_2§" (0.998 and 0.995, far
# above any gate), so it could not know which languages were asked for. A
# language says nothing about where anyone is. Indian languages first, since
# that is where it was measured, then the ones most often asked for.
_LANGUAGE_NAMES = {
    "hindi", "bengali", "bangla", "telugu", "marathi", "tamil", "urdu",
    "gujarati", "kannada", "odia", "oriya", "malayalam", "punjabi", "assamese",
    "maithili", "sanskrit", "konkani", "sindhi", "kashmiri", "nepali", "manipuri",
    "tulu", "bhojpuri", "english", "french", "german", "spanish", "portuguese",
    "italian", "russian", "arabic", "persian", "farsi", "turkish", "japanese",
    "korean", "mandarin", "cantonese", "chinese", "indonesian", "malay", "thai",
    "vietnamese", "swahili", "dutch", "greek", "hebrew", "polish", "ukrainian",
}

# NO GREETING LIST LIVES HERE, AND ONE SHOULD NOT BE ADDED.
#
# The model labels "namaste" FIRSTNAME. The obvious patch is to list it, and
# that patch does not terminate — measured against this model, all of these
# are confident false positives too:
#
#   namaste 0.999   shukriya 0.999   dhanyavaad 0.998   yaar 0.995
#   hiya 0.999      bhai 0.994       salaam 0.934       ciao 0.999
#   hola 0.993      aloha 0.967      arigato 0.999      howdy 0.991
#
# That is one afternoon of guessing in two languages. The set is every
# greeting, interjection and loanword in every language a user might type,
# which is not a set anybody finishes enumerating.
#
# The two cheaper fixes do not work either, and it is worth recording why so
# they are not re-attempted:
#
#   A SCORE GATE CANNOT SEPARATE THEM. The spurious hits score 0.99+, which
#   is exactly where the real names score — "aniketh" 0.999, "priya" 0.998,
#   "sundar" 1.0. There is no threshold between the two populations because
#   the model is not uncertain; it is confidently wrong.
#
#   CAPITALISATION CANNOT EITHER. "Namaste" is clean while "namaste" is not,
#   which suggests keying on case — but "my name is aniketh" scores 0.999 on
#   a genuine name, and people type their own names in lowercase constantly.
#   Ignoring lowercase names would leak the commonest case of the exact thing
#   this module exists to catch.
#
# What is left is the model itself: this one is English-centric and treats an
# unfamiliar non-English token as a name. The real fix is a multilingual PII
# model, not a vocabulary bolted to an English one. Until then the behaviour
# is over-redaction, which the gate comment above already argues is the safe
# direction to fail in — a scrubbed greeting is rehydrated before the user
# sees the reply.
#
# `_is_word_fragment` below is deliberately NOT this. It removes a structural
# artefact of the tokenizer using a rule, and needs no vocabulary at all.


def _resolve_model_source() -> str:
    """Prefer a bundled/local copy of the model (no network, no startup-leak
    window); fall back to the HF hub id so dev runs still work — and reuse
    whatever V1 already downloaded, since both backends share one machine's
    HF cache.

    - Frozen build: PyInstaller extracts datas under sys._MEIPASS → models/pii.
    - Dev run: backend/models/pii (not currently populated by anything —
      the HF-hub fallback below is what actually resolves today).
    - Otherwise: the HF id, which transformers downloads (or reuses from
      cache) on first use.
    """
    candidates = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base) / "models" / "pii")
        candidates.append(Path(sys.executable).resolve().parent / "models" / "pii")
    candidates.append(Path(__file__).resolve().parents[2] / "models" / "pii")
    for path in candidates:
        if (path / "config.json").exists():
            log.info(f"Using bundled PII model at {path}")
            return str(path)
    log.info("No bundled PII model found — falling back to HF download/cache")
    return _MODEL_ID


def _load_model() -> None:
    global _pipeline, _model_loading, _model_failed
    try:
        model_src = _resolve_model_source()
        log.info(f"Loading PII model ({model_src})…")
        from transformers import (
            AutoModelForTokenClassification, AutoTokenizer, pipeline as hf_pipeline,
        )
        import torch

        device = 0 if torch.cuda.is_available() else -1
        # Weights ship fp16 on disk (~370 MB). CPU fp16 matmul is unsupported and
        # raises "mat1 and mat2 must have the same dtype (Half vs Float)", which
        # silently knocks PII detection down to the regex-only fallback (misses
        # names, phones, etc.). Load the weights AS fp32 up front on CPU (fp16 on
        # GPU for speed) — the dtype is then applied to every weight before the
        # pipeline ever runs.
        load_dtype = torch.float16 if device == 0 else torch.float32
        tok = AutoTokenizer.from_pretrained(model_src)
        try:
            mdl = AutoModelForTokenClassification.from_pretrained(model_src, dtype=load_dtype)
        except TypeError:  # older transformers still uses torch_dtype
            mdl = AutoModelForTokenClassification.from_pretrained(model_src, torch_dtype=load_dtype)
        _pipeline = hf_pipeline(
            "token-classification",
            model=mdl,
            tokenizer=tok,
            aggregation_strategy="simple",  # merges B/I tokens → one span
            device=device,
        )
        log.info(f"PII model ready (device={'cuda' if device == 0 else 'cpu'})")
    except Exception as exc:
        _model_failed = True
        log.warning(f"PII model failed to load, using regex fallback: {exc}")
    finally:
        _model_loading = False


def _ensure_model_loading() -> None:
    global _model_loading
    with _load_lock:
        if _pipeline is None and not _model_loading and not _model_failed:
            _model_loading = True
            t = threading.Thread(target=_load_model, daemon=True, name="pii-model-loader")
            t.start()


# Model is NOT loaded at import time — call start_model_loading() when the
# feature is actually needed, or let ensure_model_ready() kick it off lazily.


# ── Main redaction API ─────────────────────────────────────────────────────────

# Max chars to send per inference call — model has a 512-token limit.
# 1500 chars is a safe upper bound for 512 tokens in mixed text.
#
# IT IS NOT. That comment was true for English prose and false for everything
# else, because it compares a count of CHARACTERS against a limit measured in
# TOKENS. Measured, 1500 characters produces:
#
#     english prose   333 tokens   ok
#     devanagari     1000 tokens   2x over
#     code           1058 tokens   2x over
#     json           1429 tokens   2.8x over
#
# So the inputs most likely to carry a pasted secret — code, config, API
# payloads — are exactly the ones that overrun the window, and the overrun is
# silent: `_detect_spans` catches the failure, logs one warning and `continue`s
# to the next chunk, leaving only the regex backstop. The backstop has no
# pattern for names or cities, so those leak verbatim with the UI still
# reporting a clean scrub.
#
# Kept as the fallback bound for when the tokenizer is unavailable.
_CHUNK_SIZE = 1500

# Tokens per inference call. 448 of the model's 512 leaves room for the
# special tokens the pipeline adds, and for the overlap below.
_MAX_TOKENS = 448

# Windows overlap so an entity cannot be destroyed by falling across a cut.
# Measured before this existed: an email starting at char 1492 was detected as
# 'ianiketh@gmail.com' — the boundary ate "pan", and the three leading
# characters went to the provider in clear. 64 tokens is longer than any
# single entity this model emits, and the span merge in `_detect_spans`
# already coalesces the duplicates the overlap produces.
_OVERLAP_TOKENS = 64

# REPETITION BLINDS THE MODEL. Measured 2026-09-13, token-level: "Jake called
# me." puts 0.99 on B-FIRSTNAME, but "Jake called me. Later Jake emailed. Also
# Jake texted." puts 0.98 on O for every one of the three — so all three went
# to the provider in clear. The model is not uncertain about a repeated value,
# it is confidently wrong about it (it appears never to have seen one value
# repeated in training), so no threshold reaches it.
#
# Across 30 first names x 13 sentence shapes, 840 occurrences:
#   one mention, sentence-initial / mid / after a sentence    0% leaked
#   same name in 2 sentences                                  52%
#   same name in 3 sentences                                  97%
#   three-line chat log naming one person                     98%
#   all shapes                                                55%
# It is not a sentence-position effect. It is not limited to names either:
# "Denver" x3 was caught 0/3 and "Maple Avenue" x3 1/3, while structured
# values (a phone number, an SSN, a username) repeated three times were
# still caught every time.
#
# The fix is to show the model each sentence on its own, where the value
# occurs once and it sees it normally, and to spread what it finds to the
# value's other occurrences. Both halves are needed — sentences alone left
# 9% leaking (a name twice in ONE sentence stays blind), spreading alone 36%
# (it has nothing to spread when every occurrence was missed); together, 1%.
#
# The extra pass is additive and it is not free: run over sentences on their
# own the model loses context and invents things ('Singleton' FIRSTNAME, a
# timestamp as DOB — 12 new spans on 12k characters of technical docs). So
# its spans are only KEPT for a string that occurs more than once in the
# text, which is exactly the population the full pass is blind to; a
# once-only string is the full pass's job and the full pass already gets it.
_SENTENCE_END_RE = re.compile(r"[.!?]+(?=\s)|\n")

# The isolation pass is many short inputs, where per-call overhead dominates.
# Measured on 180 sentences of a technical doc: 14.3s one at a time, 3.2s
# batched at 32 — less than the 4.6s of the single full pass itself.
_ISOLATION_BATCH_SIZE = 32


def _token_windows(text: str) -> "list[tuple[int, str]]":
    """Split `text` into (char_offset, chunk) windows that fit the model.

    Divides on the tokenizer's own count rather than on character length, so
    the window is bounded by the thing the model actually limits. Falls back
    to fixed-size character slicing when no tokenizer is reachable, which is
    the old behaviour and still better than nothing.
    """
    tokenizer = getattr(_pipeline, "tokenizer", None)
    if tokenizer is None:
        return [(i, text[i:i + _CHUNK_SIZE])
                for i in range(0, len(text), _CHUNK_SIZE)]
    try:
        encoded = tokenizer(text, add_special_tokens=False,
                            return_offsets_mapping=True, truncation=False)
        offsets = [o for o in encoded["offset_mapping"] if o[1] > o[0]]
    except Exception:  # pragma: no cover - defensive
        return [(i, text[i:i + _CHUNK_SIZE])
                for i in range(0, len(text), _CHUNK_SIZE)]

    if not offsets:
        return []
    if len(offsets) <= _MAX_TOKENS:
        return [(0, text)]

    windows: list[tuple[int, str]] = []
    step = _MAX_TOKENS - _OVERLAP_TOKENS
    for i in range(0, len(offsets), step):
        piece = offsets[i:i + _MAX_TOKENS]
        if not piece:
            break
        start, end = piece[0][0], piece[-1][1]
        windows.append((start, text[start:end]))
        if i + _MAX_TOKENS >= len(offsets):
            break
    return windows


def _repeated_words(text: str) -> set[str]:
    words = re.findall(r"\w+", text.casefold())
    seen: set[str] = set()
    repeated: set[str] = set()
    for w in words:
        (repeated if w in seen else seen).add(w)
    return repeated


def _isolation_windows(text: str) -> "list[tuple[int, str]]":
    """One (char_offset, chunk) window per sentence or line, for the pass that
    shows the model a repeated value one occurrence at a time.

    Empty when there is nothing that pass could contribute: a single
    sentence is exactly what the full pass already saw, and a sentence with no
    repeated word cannot hold a repeated value — which is the only kind of
    span the pass is allowed to keep.
    """
    segments: list[tuple[int, str]] = []
    start = 0
    for m in _SENTENCE_END_RE.finditer(text):
        if text[start:m.end()].strip():
            segments.append((start, text[start:m.end()]))
        start = m.end()
    if text[start:].strip():
        segments.append((start, text[start:]))
    if len(segments) <= 1:
        return []

    repeated = _repeated_words(text)
    if not repeated:
        return []
    windows: list[tuple[int, str]] = []
    for offset, segment in segments:
        if not repeated.intersection(re.findall(r"\w+", segment.casefold())):
            continue
        # A line of minified code is one "sentence" of any length.
        for i, piece in _token_windows(segment):
            windows.append((offset + i, piece))
    return windows


def _model_redact(text: str) -> str:
    """Run DeBERTa PII detection and replace detected spans with labels.

    Delegates span-finding to _detect_spans() rather than walking the pipeline
    output directly. That matters: the SentencePiece tokenizer splits one entity
    into several subword tokens ("A"/"nike"/"th" are three FIRSTNAME tokens with
    contiguous offsets), and transformers does not reliably merge them back —
    aggregation_strategy="simple" returned them unmerged on 5.14.1. Replacing
    each token separately emitted "[FIRSTNAME][FIRSTNAME][FIRSTNAME]", which not
    only reads badly but leaks the subword-token count of the value being
    hidden. _detect_spans() already coalesces contiguous same-label spans,
    applies the regex backstop, trims whitespace and honours _NEVER_SCRUB.
    """
    if not text:
        return text

    spans = _detect_spans(text)
    if not spans:
        return text

    # Replace right-to-left so earlier offsets stay valid as the string shortens.
    chars = list(text)
    for sp in sorted(spans, key=lambda s: s["start"], reverse=True):
        chars[sp["start"]:sp["end"]] = list(f"[{sp['label']}]")
    return "".join(chars)


def redact_text(text: str) -> str:
    """
    Redact PII from text.  Uses the DeBERTa model when it's loaded,
    otherwise falls back to regex patterns.
    """
    if not text:
        return text

    if _pipeline is not None:
        return _model_redact(text)

    # Model still loading — use regex and log once
    if _model_loading:
        log.debug("PII model not ready yet, using regex fallback")
    return _regex_redact(text)


def start_model_loading() -> None:
    """Call this when the feature is enabled (e.g. a settings toggle)."""
    _ensure_model_loading()


def ensure_model_ready(timeout: float = 6.0) -> bool:
    """Close the startup leak window for a single cloud call: make sure the PII
    model is loaded *before* we scrub an outbound payload. Kicks off loading if
    it hasn't started, then blocks up to `timeout` seconds for it to become
    ready.

    Returns True if the model is ready, False if it's still loading or failed —
    in which case the caller proceeds with the regex backstop (so emails / IPs /
    cards / keys are still caught, just not names/addresses until the model
    lands). The wait only ever happens while the model is mid-load; once ready
    it returns instantly.
    """
    if _pipeline is not None:
        return True
    if _model_failed:
        return False
    _ensure_model_loading()
    import time as _t
    deadline = _t.time() + max(0.0, timeout)
    while _t.time() < deadline:
        if _pipeline is not None:
            return True
        if _model_failed:
            return False
        _t.sleep(0.15)
    return _pipeline is not None


def is_model_ready() -> bool:
    """True once the DeBERTa model has finished loading."""
    return _pipeline is not None


def model_status() -> str:
    if _pipeline is not None:
        return "ready"
    if _model_failed:
        return "failed"
    if _model_loading:
        return "loading"
    return "not_started"


# ── Reversible scrubbing (pseudonymization) ─────────────────────────────────────
#
# Unlike redact_text() (one-way, destroys the value), a ScrubSession replaces each
# PII value with a STABLE placeholder (§LABEL_n§) and keeps a local map so the
# model's reply can be de-anonymized before the user sees it. The same original
# (and, for the labels in _CASE_INSENSITIVE_LABELS, the same original in any
# case) always maps to the same placeholder within a session, so the cloud model sees
# consistent tokens and rehydration is unambiguous.
#
# This is the engine behind the cloud-boundary privacy gate in gateway.py — the
# map (originals + placeholders) never leaves the device.

# Plausible partial-placeholder at the end of a stream chunk (e.g. "§EMAIL_1"
# before its closing §). Held back until the rest of the placeholder arrives.
_PARTIAL_PLACEHOLDER_RE = re.compile(r"§[A-Z_]*\d*$")

# Safety nets so a raw placeholder NEVER reaches the user: a complete §LABEL_n§
# we have no mapping for (model echoed/invented it), and a dangling partial left
# at end-of-stream. Both require ≥1 letter so legit "§5" (section 5) is untouched.
_LEFTOVER_PLACEHOLDER_RE = re.compile(r"§[A-Z]+(?:_[A-Z]+)*_\d+§")
_DANGLING_PLACEHOLDER_RE = re.compile(r"§[A-Z]+[A-Z_]*\d*$")


# Labels where the tokenizer's leftovers show up as "names". Scoped to these
# rather than applied to every label: an ACCOUNTNUMBER or a CREDITCARDNUMBER
# can legitimately sit inside a longer run of digits, and rejecting those for
# not aligning to a word boundary would be a leak.
_NAME_LABELS = {"FIRSTNAME", "LASTNAME", "MIDDLENAME"}
_PLACE_LABELS = {"CITY", "STATE", "COUNTY", "STREET"}


def _is_word_fragment(text: str, start: int, end: int) -> bool:
    """Whether a span is a piece of a word rather than a word.

    The SentencePiece tokenizer splits words into subwords, and the merge step
    above puts the pieces of a real name back together ("Mar"/"ga"/"ret" ->
    "Margaret"). What it cannot do is notice when the pieces never formed a name
    in the first place: the tail of an ordinary word arrives labelled
    FIRSTNAME, survives the merge alone, and gets redacted.

    Measured: "bye" -> ('e', FIRSTNAME), and "howdy, can you help me?" ->
    ('dy', FIRSTNAME). Neither is reachable from _NEVER_SCRUB, because that
    matches the span's own text and the span is "e", not "bye" — which is the
    argument against fixing this class with a word list at all. There is no
    finite list of words whose last two letters a tokenizer might mislabel.

    A real name occupies a whole word: the character before it and the
    character after it are not letters. A fragment is flanked by the rest of
    its word. That is the whole test, and it needs no vocabulary.

    Length is deliberately NOT the test. "Li", "Xi", "Wu" and "Bo" are real
    names, so a minimum-length rule would leak exactly the short names it was
    meant to be safe around.
    """
    before_is_letter = start > 0 and text[start - 1].isalpha()
    after_is_letter = end < len(text) and text[end].isalpha()
    return before_is_letter or after_is_letter


# Measured 2026-08-30 against a plain-language explanation of TCP slow start
# and a bridge-weight-limit analogy — no PII in either, both technical/teaching
# text. The model confidently (>=0.90, clean of the AGE/AMOUNT-style separation
# problem the comment above documents) mislabelled:
#
#   '1→2→4→8→16'        MAC              (a doubling sequence)
#   '32→33→34→...→48'   MASKEDNUMBER     (the SAME already-gated label —
#                                          the 0.90 gate does not save this)
#   '8.2', '8.'          IPV4            (steps in "8.1, 8.2, 8.3 tons")
#   '[1,2,4,8,16,32]'    NEARBYGPSCOORDINATE
#
# No score gate fixes this: per-label thresholds punish every real detection
# of that label equally, and these already sit above where a real MAC or GPS
# coordinate would. What actually distinguishes them is SHAPE, exactly the
# same argument _is_word_fragment makes: a real MAC is six colon/hyphen-joined
# hex pairs, a real IPv4 is four dot-joined octets, a real GPS pair is two
# comma-joined floats. None of those is a chain of THREE OR MORE numbers
# strung together with →, ->, or a bare comma — that shape is a step
# sequence, a version list, or an index list, in every language this model
# has been fed technical text in. Needs no vocabulary, same as the fragment
# check: it is asking what kind of thing the text next to the span looks
# like, not what language or domain it is in.
_NUMERIC_SEQUENCE_RE = re.compile(
    r'\d+(?:\.\d+)?(?:\s*(?:→|->|,)\s*\d+(?:\.\d+)?){2,}'
)


def _is_numeric_sequence_fragment(text: str, start: int, end: int) -> bool:
    """Whether a span sits inside a 3+-number chain (steps, versions, indices).

    Checked against a window around the span rather than the span alone,
    because the giveaway is the SEPARATOR pattern around it ('→', '->', ',')
    repeating three-plus times — a lone '8.2' cannot tell you that on its own,
    but '8.1, 8.2, 8.3' can.
    """
    window_start = max(0, start - 40)
    window_end = min(len(text), end + 40)
    window = text[window_start:window_end]
    for m in _NUMERIC_SEQUENCE_RE.finditer(window):
        m_start, m_end = window_start + m.start(), window_start + m.end()
        if m_start <= start and end <= m_end:
            return True
    return False


# Measured 2026-08-30, live: a create_workspace tool result echoed its own
# handle — 'ws_01a0515b846c7001abba5c4597054345' — into the transcript, and
# on the very next model call that got tagged and scrubbed as IBAN (score
# above the gate: a prefix word then a long alphanumeric run reads enough
# like an account number to fool the model). This is the one false-positive
# class in this file that does not just cost prompt clarity, it breaks a
# feature: update_workspace needs the SAME id back on a later turn, and a
# model that only ever sees §IBAN_1§ has no real id left — it has to
# invent one. Every id primnox2/ids.py and v2/ids.py mint is
# <prefix>_<hex>, a shape ordinary prose does not take by coincidence, so —
# same approach as the numeric-sequence check above — this is matched on
# shape, not by guessing at every entity label that might claim it.
_INTERNAL_ID_RE = re.compile(
    r'\b(?:conv|turn|msg|job|evt|ws|asset|node|edge|clus'
    r'|ent|rel|epi|mem|res|task|art|cred|aud|idx)_[0-9a-f]{16}(?:[0-9a-f]{16})?\b'
)


def _is_internal_id_fragment(text: str, start: int, end: int) -> bool:
    """Whether a span sits inside one of Primnox's own <prefix>_<hex> ids.

    Windowed for the same reason as _is_numeric_sequence_fragment: the model
    sometimes tags only part of the id (the hex tail, say), and the giveaway
    — the <prefix>_ before it — can sit outside a span that short.
    """
    window_start = max(0, start - 40)
    window_end = min(len(text), end + 40)
    window = text[window_start:window_end]
    for m in _INTERNAL_ID_RE.finditer(window):
        m_start, m_end = window_start + m.start(), window_start + m.end()
        if m_start <= start and end <= m_end:
            return True
    return False


# Audited 2026-08-30 against realistic conversation/technical/business text
# looking for the next AMOUNT-shaped defect (an ungated label misfiring on
# ordinary words). Found EYECOLOR and CREDITCARDISSUER both firing at 0.9+ on
# text that is neither — and neither has a usable score gate, unlike IPV6 or
# STREET above: 'the blue theme' (0.996) sits right next to 'my eyes are
# blue' (0.997), and 'Titan' as a project codename (0.923) sits ABOVE the
# real 'Mastercard' (0.567). A confidence threshold here would trade a false
# positive for a false negative — real PII missed — which this file's own
# stated priority says is strictly worse. Both get a DIFFERENT kind of
# check instead, matching what actually distinguishes them.
#
# EYECOLOR: this model tags color words generically, with no apparent
# sensitivity to what the color describes. What a real eye-color mention
# has that a paint job, a car or a UI theme does not is the word "eye"
# somewhere near it — the whole point of the label is that it is ABOUT
# eyes. Anchor-checked, not score-gated, same shape as the numeric-sequence
# and internal-id checks above: ask what is NEXT TO the span, not how
# confident the model was in the span alone.
_EYECOLOR_ANCHOR_RE = re.compile(r'\beyes?\b|\biris(?:es)?\b', re.IGNORECASE)


def _is_unanchored_eyecolor(text: str, start: int, end: int) -> bool:
    """Whether an EYECOLOR span has no "eye(s)"/"iris" nearby.

    Measured: 'she prefers the blue theme', 'paint the wall blue' and 'the
    car is red' all score 0.95-0.996 under this label with nothing eye-
    related in the sentence at all — the model appears to fire on the
    color word alone. 'my eyes are blue' / 'he has brown eyes' / 'her eyes
    are green' all name an eye within a few words, every time.
    """
    window_start = max(0, start - 30)
    window_end = min(len(text), end + 30)
    return not _EYECOLOR_ANCHOR_RE.search(text[window_start:window_end])


# CREDITCARDISSUER: unlike EYECOLOR, this is not a shape problem — it is
# that real card networks are a small, closed, well-known set, the same
# kind of thing that makes the country-names exemption above safe. The
# difference is direction: _COUNTRY_NAMES says "never scrub this text";
# this list says the opposite — CREDITCARDISSUER only means something when
# the matched text actually names one of these, so anything else under
# this label is treated as noise regardless of the model's confidence in
# it. New networks appear rarely enough (this list already covers the
# regional ones — RuPay, Elo, Mir, Troy) that missing one for a few months
# costs far less than "Titan"/"Merlin" reliably scoring as a bank brand.
_KNOWN_CARD_ISSUERS = {
    "visa", "mastercard", "master card", "american express", "amex",
    "discover", "diners club", "jcb", "unionpay", "union pay", "maestro",
    "rupay", "interac", "elo", "hipercard", "cartes bancaires", "verve",
    "troy", "mir", "bc card", "napas", "girocard",
}


def _is_unrecognised_card_issuer(text: str, start: int, end: int) -> bool:
    """Whether a CREDITCARDISSUER span's own text is not a real network name.

    Measured: a project codename ('Titan') scored 0.923 under this label —
    higher than the real 'Mastercard' (0.567) — so the score cannot tell
    them apart. The text itself can: 'Titan' is not a card network, no
    matter how confidently it was tagged as one.
    """
    return text[start:end].strip().lower() not in _KNOWN_CARD_ISSUERS


def _detect_spans(text: str) -> list[dict]:
    """Non-overlapping PII spans over `text`, found on a normalised copy (see
    _normalise_for_detection) and mapped back to the original characters."""
    norm, index = _normalise_for_detection(text)
    spans = _detect_spans_in(norm)
    if index is None:
        return spans
    return _map_spans_back(text, spans, index)


def _detect_spans_in(text: str) -> list[dict]:
    """Return non-overlapping PII spans [{start, end, label, text}] for `text`,
    using the DeBERTa model when ready, always backstopped by regex, then
    re-checked sentence by sentence for repeated values and extended to every
    occurrence of what was found."""
    spans: list[dict] = []

    if _pipeline is not None:
        for i, chunk in _token_windows(text):
            try:
                entities = _pipeline(chunk)  # type: ignore[misc]
            except Exception as exc:
                # Still swallowed — a redactor that raises would cost the user
                # their turn — but no longer silent. This branch means the
                # model saw NOTHING for this window and only the regex
                # backstop applies to it, which has no pattern for names or
                # places. That is a leak, and it needs to be greppable.
                log.error("PII MODEL SKIPPED %d chars at offset %d (%s) — "
                          "names and places in this window were NOT redacted",
                          len(chunk), i, exc)
                continue
            # The score is CARRIED, not applied here. Gating a subword piece
            # before the merge below reassembles it decapitates the entity:
            # "pin 4432" arrives as PIN ' 44' (0.948) and PIN '32' (0.875),
            # the 0.90 gate drops the second piece, the merge has nothing left
            # to join, and the redaction covers "44" while "32" goes to the
            # provider in clear. The gate belongs on the whole entity — see
            # `_gate_of` after the merge.
            spans.extend(_entity_spans(text, i, entities))

    # Regex backstop (also runs while the model loads — closes the startup gap
    # for the patterns it covers).
    regex_spans = _regex_spans(text)
    # A regex match is whole; the model's subword pieces over the same
    # characters are not. Measured 2026-11-24: "the server ip is 10.0.0.5"
    # came back from the model as ' 10' BUILDINGNUMBER, '.' AMOUNT, '0.0.5'
    # DATE. The first piece started earlier, so the merge clipped the regex
    # IPV4 span to a partial address, and a partial address is not an address.
    # Model pieces give way to a regex match over the characters they share,
    # and keep the rest: dropping a whole model span that merely touched a
    # regex match would expose its other characters (a gazetteer CITY inside a
    # "Bengaluru 560038" span must not uncover the PIN code).
    spans = [piece for sp in spans for piece in _minus(sp, regex_spans, text)] + regex_spans

    found = _merge_and_gate(text, spans)

    if _pipeline is not None:
        for sp in _merge_and_gate(text, _isolation_spans(text)):
            # Only a value that repeats — see _SENTENCE_END_RE for why the
            # pass is not trusted with anything else.
            if _occurrence_count(text, sp["text"]) < 2:
                continue
            if any(_overlaps(sp, f) for f in found):
                continue
            found.append(sp)

    return _propagate_to_repeats(text, found)


def _minus(span: dict, cover: list[dict], text: str) -> list[dict]:
    """`span` with every character inside a `cover` span removed, as the
    pieces that remain (each still carrying the span's label and score)."""
    pieces = [(span["start"], span["end"])]
    for c in cover:
        nxt = []
        for s, e in pieces:
            if c["end"] <= s or c["start"] >= e:
                nxt.append((s, e))
                continue
            if s < c["start"]:
                nxt.append((s, c["start"]))
            if c["end"] < e:
                nxt.append((c["end"], e))
        pieces = nxt
    return [{**span, "start": s, "end": e, "text": text[s:e]}
            for s, e in pieces if text[s:e].strip()]


def _entity_spans(text: str, offset: int, entities: list[dict]) -> list[dict]:
    """Pipeline entities for the window at `offset`, as spans over `text`."""
    spans = []
    for e in entities:
        label = e.get("entity_group", "").upper()
        if label in _REDACT_LABELS:
            s, en = offset + e["start"], offset + e["end"]
            spans.append({"start": s, "end": en, "label": label,
                          "text": text[s:en],
                          "score": float(e.get("score") or 0.0)})
    return spans


def _isolation_spans(text: str) -> list[dict]:
    """Raw spans from running the model over each sentence on its own."""
    windows = _isolation_windows(text)
    if not windows:
        return []
    try:
        results = _pipeline([chunk for _, chunk in windows],  # type: ignore[misc]
                            batch_size=_ISOLATION_BATCH_SIZE)
    except Exception as exc:
        # The full pass has already run, so this leaves exactly the
        # pre-isolation behaviour — which leaks repeated values. Loud for the
        # same reason as the full-pass failure above.
        log.error("PII ISOLATION PASS SKIPPED over %d sentence(s) (%s) — "
                  "repeated names and places were NOT re-checked",
                  len(windows), exc)
        return []
    spans: list[dict] = []
    for (offset, _), entities in zip(windows, results):
        spans.extend(_entity_spans(text, offset, entities))
    return spans


def _whole_occurrences(text: str, value: str, flags: int = 0):
    return re.finditer(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text, flags)


def _occurrence_count(text: str, value: str) -> int:
    return sum(1 for _ in _whole_occurrences(text, value, re.IGNORECASE))


def _overlaps(a: dict, b: dict) -> bool:
    return a["start"] < b["end"] and b["start"] < a["end"]


def _propagate_to_repeats(text: str, spans: list[dict]) -> list[dict]:
    """Extend each detected value to its other whole-word occurrences.

    The model saw one occurrence and not the others (see _SENTENCE_END_RE);
    the value is the same value wherever it appears, so it gets the same
    treatment.

    Exact case only. Folding case here would turn one spurious sentence-
    initial "Will" FIRSTNAME into a redaction of every "will" in the text.
    Case variants of a real name that WERE detected still share a
    placeholder — that is ScrubSession's job, not detection's.

    Only values containing a letter: the measured blindness is to words, and
    a number the model tagged once (an AMOUNT "30") says nothing about every
    other "30" in the text.

    The context checks run again at each new position, because they are
    about the position and not the value: "blue" beside "eyes" is an eye
    colour, the same "blue" beside "theme" further down is not.
    """
    out = list(spans)
    for sp in spans:
        if not any(ch.isalpha() for ch in sp["text"]):
            continue
        for m in _whole_occurrences(text, sp["text"]):
            candidate = {"start": m.start(), "end": m.end(),
                         "label": sp["label"], "text": m.group(0)}
            if any(_overlaps(candidate, o) for o in out):
                continue
            if _rejected_in_context(text, m.start(), m.end(), sp["label"]):
                continue
            out.append(candidate)
    out.sort(key=lambda x: x["start"])
    return out


def _rejected_in_context(text: str, start: int, end: int, label: str) -> bool:
    """The checks that depend on what surrounds a span, not on its text."""
    # Places occupy whole words exactly as names do: 'deploy in vercel' came
    # back 'ver§CITY_1§' — the tail of a word labelled CITY on its own.
    if label in _NAME_LABELS | _PLACE_LABELS and _is_word_fragment(text, start, end):
        return True
    if _is_numeric_sequence_fragment(text, start, end):
        return True
    if _is_internal_id_fragment(text, start, end):
        return True
    if label == "EYECOLOR" and _is_unanchored_eyecolor(text, start, end):
        return True
    if label in _NUMERIC_LABELS and _is_arithmetic_expression(text, start, end):
        return True
    if _is_false_positive_by_shape(text, start, end, label):
        return True
    return False


# Measured live (a computer-use turn): window handles like win_66572_11452,
# UI refs like [c52@1], a model id and a normalized [0.5, 0.5] coordinate were
# tagged ACCOUNTNUMBER / AMOUNT / AGE / IPV6 / USERNAME / NEARBYGPSCOORDINATE /
# URL, and the model got a garbled handle it could not hand back to a tool.
# Like the checks above these are decided on SHAPE, not score: each label has a
# real shape (an IPv6 parses, an age sits beside "years old", a GPS pair is a
# plausible lat/lon) and the text either has it or does not.
_IDENT_CHARS_RE = re.compile(r"[A-Za-z0-9_]")
_IDENTIFIER_EXTRA_LABELS = {
    "IP", "IPV4", "IPV6", "MAC", "NEARBYGPSCOORDINATE", "IBAN", "DATE", "DOB",
}
_AGE_CONTEXT_RE = re.compile(
    r"\bage[ds]?\b|\byears?\s*[- ]?\s*old\b|\byrs?\s*old\b|\by/?o\b|\bborn\b"
    r"|\bturn(?:s|ed|ing)?\b|\bbirthday\b",
    re.IGNORECASE,
)
_FLOAT_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _enclosing_identifier(text: str, start: int, end: int) -> str:
    s, en = start, end
    while s > 0 and _IDENT_CHARS_RE.match(text[s - 1]):
        s -= 1
    while en < len(text) and _IDENT_CHARS_RE.match(text[en]):
        en += 1
    return text[s:en]


_MAC_RE = re.compile(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}|(?:[0-9A-Fa-f]{4}\.){2}[0-9A-Fa-f]{4}")
_HEX_RE = re.compile(r"[0-9A-Fa-f]{3,8}")
_CSS_UNIT_RE = re.compile(r"(?:px|rem|em|ms|s|%|vh|vw|vmin|vmax|pt|deg|fr|ch|ex)\b")
_NUMBERISH_RE = re.compile(r"-?\d*\.?\d+")
_CSS_VALUES_RE = re.compile(
    r"(?:-?\d*\.?\d+(?:px|rem|em|ms|s|%|vh|vw|vmin|vmax|pt|deg|fr|ch|ex)?)(?:\s+-?\d*\.?\d+(?:px|rem|em|ms|s|%|vh|vw|vmin|vmax|pt|deg|fr|ch|ex)?)*")
# A line that names one of these is about a secret or an account, code or not:
# its numbers stay scrubbed whatever the punctuation around them.
_SENSITIVE_NUMBER_CONTEXT_RE = re.compile(
    r"(?i)\b(?:pin|otp|cvv|cvc|account|acct|a/c|password|passcode|passwd|aadhaar|aadhar|card|phone|mobile"
    r"|upi|ifsc|ssn|pan|passport|salary|balance|dob|born|roll\s*no|register|reg\s*no|policy"
    r"|passcode|(?:door|access|security|lock|locker|gate|verification|confirmation|login|wifi)\s*code)\b"
    r"|(?<![A-Za-z])(?:pin|otp)(?![A-Za-z])")
_FONT_FAMILY_RE = re.compile(
    r"(?i)(?:helvetica|arial|times|courier|calibri|cambria|georgia|verdana|roboto|inter|segoe\s*ui"
    r"|garamond|garamond\s*premier|open\s*sans|lato|montserrat|poppins|noto\s*sans|ibm\s*plex\s*\w+)[-\s]?$")
_IBAN_RE = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}")
_PRIMNOX_ID_RE = re.compile(
    r"(?:cal|asset|ws|turn|job|res|conv|perm|ask|exec|call|mem|evt|proj|note|task|run|tool|skill|wf|sess)"
    r"_[0-9a-f]{12,}")
_WALLET_RE = {
    "ETHEREUMADDRESS": re.compile(r"0x[0-9a-fA-F]{40}"),
    "BITCOINADDRESS": re.compile(r"(?:[13][1-9A-HJ-NP-Za-km-z]{25,34}|bc1[02-9ac-hj-np-z]{11,71})"),
    "LITECOINADDRESS": re.compile(r"(?:[LM3][1-9A-HJ-NP-Za-km-z]{26,33}|ltc1[02-9ac-hj-np-z]{11,71})"),
}
_MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
                "september", "october", "november", "december"]


_DATETIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?")


def _is_today(span: str) -> bool:
    """Whether a date span names today (any common spelling). Today's date is
    on every calendar; Primnox's own tools print it ("Now: Tuesday 24 November
    2026"), and hiding it hid the date the rest of the listing is relative to."""
    from datetime import date
    today = date.today()
    low = span.lower()
    if today.isoformat() in low or today.strftime("%d/%m/%Y") in low or today.strftime("%d-%m-%Y") in low:
        return True
    month = _MONTH_NAMES[today.month - 1]
    has_month = month in low or re.search(rf"\b{month[:3]}\b", low)
    has_day = re.search(rf"(?<!\d)0?{today.day}(?:st|nd|rd|th)?(?!\d)", low)
    years = re.findall(r"\b(\d{4})\b", low)
    return bool(has_month and has_day and all(int(y) == today.year for y in years))
_FONT_CONTEXT_RE = re.compile(r"(?i)(?:font-family|fontface|fontfamily|font_name|font)\s*[:=]\s*['\"]?[^'\";\n]*$")
_VERSION_RE = re.compile(r"v?\d+(?:\.\d+)+")
_VERSION_CONTEXT_RE = re.compile(
    r"(?i)(?:\bversion|\bver|\bbuild|\brelease|\bv|\bchrome|\bfirefox|\bedge|\bnode|\bpython|\bwindows"
    r"|\bandroid|\bios|\bmacos|\bkernel|\bnpm|\bpip|==|>=|<=|@)\W{0,3}$")
_IPV4_PORT_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}):\d{1,5}$")
_IPV6_PORT_RE = re.compile(r"^\[([0-9A-Fa-f:.%\w]+)\]:\d{1,5}$")


def _parses_as_ip(span: str) -> bool:
    """Whether a span is a real IPv4 or IPv6 address, allowing a port
    (10.0.0.5:22, [::1]:443), brackets ([2001:db8::1]) and a zone (fe80::1%eth0)."""
    candidate = span.strip().strip(".,;")
    for pattern in (_IPV4_PORT_RE, _IPV6_PORT_RE):
        m = pattern.match(candidate)
        if m:
            candidate = m.group(1)
            break
    candidate = candidate.strip("[]").split("%", 1)[0]
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return False
    return True


_STREET_WORD_RE = re.compile(
    r"\b(?:street|st|road|rd|avenue|ave|lane|ln|boulevard|blvd|drive|dr|way|court|ct|place|pl"
    r"|square|sq|terrace|crescent|close|highway|hwy|parkway|alley|row|walk|marg|nagar|colony"
    r"|layout|cross|main|salai|gali|galli|path|chowk|sector|block|phase|circle|bazaar|bazar"
    r"|peth|wadi|pally|palya|halli|puram|pet|enclave|vihar|bagh|ganj|mohalla|apartments?)\b\.?",
    re.IGNORECASE)
_CODE_EXPR_RE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*[\[(].*[\])]$", re.S)
_PAIRS = {")": "(", "]": "["}


def _is_code_expression(span: str) -> bool:
    """`df.loc[df['mark'].idxmin()]`, `obj.get('name')`, `arr[-1]`: an
    identifier (dotted or not) followed by brackets that all balance."""
    if not _CODE_EXPR_RE.match(span):
        return False
    stack = []
    for ch in span:
        if ch in "([":
            stack.append(ch)
        elif ch in ")]":
            if not stack or stack.pop() != _PAIRS[ch]:
                return False
    return not stack


def _is_false_positive_by_shape(text: str, start: int, end: int, label: str) -> bool:
    span = text[start:end]
    stripped = span.strip()

    # Measured 2026-11-24 on ordinary generated code, which the model reads
    # back every step: `df['mark']` became `df§PASSWORD_1§mark§PASSWORD_2§`
    # (the spans were "['" and "']"), and `<span id='t'>` became
    # `<§DATE_1§ id='t'>`. Punctuation alone hides nothing about anyone, and a
    # date or birth date always has a digit in it.
    if not any(ch.isalnum() for ch in stripped):
        return True
    if label in ("DATE", "DOB") and not any(ch.isdigit() for ch in stripped):
        return True
    # RG-054 (2026-11-24): read_file's numbered lines "    1| 10\n    2| 20" came
    # back as one DATE span, "| 10\n    2| 20", and the model told the user the
    # file "holds only a placeholder". A value that runs across a line break, or
    # that is a line-number gutter, is two numbers in a listing, not a date.
    if label in _NUMERIC_LABELS | {"DATE", "DOB", "TIME", "AGE"} and (
            "\n" in stripped or re.search(r"(?:^|\n)\s*\d*\|\s", stripped)):
        return True
    # `df.loc[df['mark'].idxmin()]` scored PASSWORD 0.958, higher than any real
    # password measured (those were not tagged PASSWORD at all), so no gate
    # separates them. Shape does: a name followed by a balanced call or index.
    if label in ("PASSWORD", "USERNAME") and _is_code_expression(stripped):
        return True

    # Code the model wrote and reads back every step (2026-11-24, RV-026/028/
    # 030/033: decks and apps rewritten again and again around holes):
    #   x: 0.6, `top:`  -> MAC         #0b0a10   -> ZIPCODE
    #   0.2s, 1.2       -> AMOUNT/HEIGHT   'Cormorant Garamond', serif -> NAME
    #   primnox_docs    -> COMPANYNAME
    if label == "MAC" and not _MAC_RE.fullmatch(stripped):
        return True                                     # a MAC address has its shape
    if ((start > 0 and text[start - 1] == "#" and _HEX_RE.fullmatch(stripped))
            or (stripped.startswith("#") and _HEX_RE.fullmatch(stripped[1:].rstrip(";,)}")))):
        return True                                     # a hex colour
    if label in _NUMERIC_LABELS | {"HEIGHT", "DATE", "MAC"}:
        if _CSS_UNIT_RE.match(text, end):
            return True                                 # 0.2s, 12px, 1.5rem
        nl_ = text.find("\n", end)
        line_ = text[text.rfind("\n", 0, start) + 1:nl_ if nl_ != -1 else len(text)]
        if (_CSS_VALUES_RE.fullmatch(stripped) and not _SENSITIVE_NUMBER_CONTEXT_RE.search(line_)
                and (_CSS_UNIT_RE.search(stripped)
                     or (("{" in line_ or ";" in line_) and re.search(r":\s*[^:;{}]*$", text[max(0, start - 60):start])))):
            return True                                 # "0.01ms", "0.5rem 0" as one span
        nl = text.find("\n", end)
        line = text[text.rfind("\n", 0, start) + 1:nl if nl != -1 else len(text)]
        if (_NUMBERISH_RE.fullmatch(stripped) and sum(line.count(ch) for ch in ";{}=()") >= 3
                and ("{" in line or "}" in line or "=" in line)
                and not _SENSITIVE_NUMBER_CONTEXT_RE.search(line)):
            return True                                 # a number on a line of code
    if label in ("FIRSTNAME", "LASTNAME", "MIDDLENAME") and (
            _FONT_CONTEXT_RE.search(text[max(0, start - 40):start])
            or _FONT_FAMILY_RE.search(text[max(0, start - 20):start])):
        return True                                     # a font family, or Helvetica-Bold's "Bold"
    # EV-032 (2026-11-24): a calendar listing came back as "[§ETHEREUMADDRESS_1§]
    # Mon §DOB_1§ Nov 07:§ETHEREUMADDRESS_2§", and "delete those gym events"
    # failed because the ids were gone. Primnox's own ids, wallet labels on
    # things that are not wallets, a lone day number and today's date are not
    # anybody's personal data.
    if _PRIMNOX_ID_RE.fullmatch(_enclosing_identifier(text, start, end)):
        return True
    if label in _WALLET_RE and not _WALLET_RE[label].fullmatch(stripped):
        return True
    if label in ("DOB", "DATE", "AGE") and re.fullmatch(r"\d{1,2}", stripped):
        return True
    if (label in ("DATE", "DOB") or _DATETIME_RE.fullmatch(stripped)) and _is_today(stripped):
        return True                                     # list_folder's "2026-11-24 12:28" was an ACCOUNTNUMBER
    if label == "IBAN" and not _IBAN_RE.fullmatch(re.sub(r"\s", "", stripped).upper()):
        # RV-026: the rows of a marks table, [('DBMS',88),('OS',76)…], came
        # back as eight IBAN placeholders. An IBAN is two letters, two check
        # digits and 10 to 30 letters and digits.
        return True
    if label in ("COMPANYNAME", "JOBAREA", "JOBTYPE", "JOBTITLE") and "_" in _enclosing_identifier(text, start, end):
        return True                                     # part of a snake_case name
    # "how long is the ganga river according to wikipedia" reached the model as
    # "how long is the §STREET_1§ according to wikipedia" (STREET 1.000), and
    # it answered about a street (2026-11-24). A street address carries a
    # street word or a number; a river, a mountain or a book title does not.
    if label == "STREET" and not (_STREET_WORD_RE.search(stripped) or any(ch.isdigit() for ch in stripped)):
        return True

    # Anything of these labels sitting inside a larger underscore-joined token
    # (win_123_456, call_abc_9, the tail "_23720") is part of an identifier.
    if (label in _NUMERIC_LABELS or label in _IDENTIFIER_EXTRA_LABELS) and "_" in _enclosing_identifier(text, start, end):
        return True

    # Version and build numbers. Measured 2026-11-24 (RV-024): `ver` printed
    # "Microsoft Windows [Version 10.0.26300.9457]", the version reached the
    # model as §DATE_1§, and it told the user the output was cut off. Chrome
    # 131.0.6778.86 and build 22631.4460 came through as ACCOUNTNUMBER. A
    # dotted number right after "version"/"build"/"v" or a product name is a
    # version; so is one with four or more parts that is not an IP address.
    # A date (12.03.2004, three parts) and a real IP are still scrubbed.
    # Judged on the whole number token, because the model often tags only
    # pieces of it ('.0' DATE, '.26300.9457' DOB) and a piece says nothing.
    # From the digits INSIDE the span: it can carry a bracket or quote with it
    # ('10.0.26300.9457]' DATE), and then the edges are not the number's.
    digits = [i for i in range(start, end) if text[i].isdigit()]
    ts, te = (digits[0], digits[-1] + 1) if digits else (start, end)
    while ts > 0 and (text[ts - 1].isdigit() or text[ts - 1] in ".vV"):
        ts -= 1
    while te < len(text) and (text[te].isdigit() or text[te] == "."):
        te += 1
    token = text[ts:te].strip(".")
    if _VERSION_RE.fullmatch(token) and not _parses_as_ip(token) and (
            _VERSION_CONTEXT_RE.search(text[max(0, ts - 24):ts])
            # '98.765.432.10' and '4111.1111.1111.1111' are a phone and a card
            # written with dots; their rules already required that shape.
            or (token.count(".") >= 3 and label not in ("PHONENUMBER", "CREDITCARDNUMBER"))):
        return True

    if label in ("IP", "IPV4", "IPV6") and not _parses_as_ip(stripped):
        # Only IPV6 had this check. The model's generic IP label had none, and
        # measured 2026-11-24 (RV-032, a pptxgenjs deck) it took '[0' and '1'
        # out of `c[0]` / `c[1]`: the model read back `c§IP_1§]`, "fixed" the
        # bracket, rehydration turned its fix into the original text, and seven
        # identical rewrites later the turn timed out with no deck. An address
        # either parses as one or is not an address.
        return True

    if label == "AGE":
        window = text[max(0, start - 40):min(len(text), end + 40)]
        if (not _AGE_CONTEXT_RE.search(window)
                and not re.search(r"\bi(?:'m| am)\s+$", text[max(0, start - 8):start], re.IGNORECASE)):
            return True

    if label == "USERNAME":
        # model ids: claude-sonnet-5-5, gpt-4o, gemini-2.5-flash, qwen3:8b.
        # Underscores are left alone: john_doe_99 is a plausible real handle.
        parts = re.split(r"[-_.:/]", stripped.lower())
        dashed = re.split(r"[-:]", stripped.lower())
        if len(parts) > 1 and parts[0] in _NEVER_SCRUB:
            return True
        if len(dashed) >= 3 and any(p.isdigit() for p in dashed[1:]):
            return True

    if label == "NEARBYGPSCOORDINATE":
        found = _FLOAT_RE.findall(stripped)
        nums = [float(n) for n in found]
        # A fix is a lat/lon PAIR, written with decimals. Measured 2026-11-24
        # (RV-026): `marks = [88, 76, 58, 91, 80]` was scrubbed as a GPS
        # coordinate, because 88 and 76 are in range; the model read its own
        # chart script back with the data replaced and spent the turn "fixing"
        # it. Five whole numbers are a list.
        if len(nums) != 2 or not any("." in n for n in found):
            return True
        lat, lon = nums[0], nums[1]
        # A real fix is lat/lon in range and not a unit-square pair; [0.5, 0.5]
        # is a normalized screen coordinate.
        if abs(lat) > 90 or abs(lon) > 180 or (abs(lat) <= 1 and abs(lon) <= 1):
            return True

    if label == "URL" and re.search(r"\s", stripped):
        # A URL has no whitespace; "_66572_11452  @user - Discord - Discord.exe"
        # is a window title.
        return True

    return False


# Measured 2026-09-26, live: "Now use run_python to compute 2**20." reached
# the model as "compute §AMOUNT_1§". It could not know the value, re-ran the
# previous turn's code, and the turn failed as an "unfinished tool call".
# The model is MORE sure of the wrong answer than the right one — '2**20'
# AMOUNT 0.948, '3**10' 0.934, while a real '2,300 rupees' scores 0.694 — so
# no gate separates them. Shape does: digits joined by an arithmetic operator
# are a calculation, not an account, PIN or sum of money.
#
# '-' and '/' are deliberately NOT operators here: phone numbers, card
# numbers and dates are written with them, and those must still be scrubbed.
_NUMERIC_LABELS = {
    "AMOUNT", "PIN", "CREDITCARDCVV", "AGE", "HEIGHT", "BUILDINGNUMBER",
    "MASKEDNUMBER", "ACCOUNTNUMBER", "PHONEIMEI", "ZIPCODE",
}
_EXPRESSION_CHARS = set("0123456789.,() 	*^+×÷")
_ARITHMETIC_RE = re.compile(r"\d\s*(?:\*\*|[*^+×÷])\s*\(?\s*\d")


def _is_arithmetic_expression(text: str, start: int, end: int) -> bool:
    """Whether a numeric span is part of a calculation like 2**20 or 17 * 23."""
    s, en = start, end
    while s > 0 and text[s - 1] in _EXPRESSION_CHARS:
        s -= 1
    while en < len(text) and text[en] in _EXPRESSION_CHARS:
        en += 1
    return bool(_ARITHMETIC_RE.search(text[s:en]))


def _merge_and_gate(text: str, spans: list[dict]) -> list[dict]:
    """Coalesce raw subword spans into entities and apply every gate."""
    if not spans:
        return []

    # The SentencePiece tokenizer emits subword fragments (e.g. "A"/"nike"/"th"
    # all FIRSTNAME), so coalesce contiguous/overlapping same-label spans into one
    # whole entity; for overlapping *different* labels, keep the first and clip the
    # rest. Then trim surrounding whitespace so placeholders don't swallow spaces.
    spans.sort(key=lambda x: (x["start"], -(x["end"])))
    merged: list[dict] = []
    for sp in spans:
        if merged and sp["start"] <= merged[-1]["end"]:
            prev = merged[-1]
            if sp["label"] == prev["label"]:
                prev["end"] = max(prev["end"], sp["end"])  # extend the entity
                # The entity is as confident as its most confident piece. Max
                # rather than mean: a trailing subword is routinely less certain
                # than the token that identified the entity ('44' 0.948 then
                # '32' 0.875), and averaging would let a long tail talk a real
                # detection back down below its gate.
                prev["score"] = max(prev["score"], sp["score"])
                continue
            if sp["end"] <= prev["end"]:
                continue  # fully covered by a different label — drop
            sp = {"start": prev["end"], "end": sp["end"], "label": sp["label"],
                  "score": sp["score"]}  # clip
        merged.append({"start": sp["start"], "end": sp["end"],
                       "label": sp["label"], "score": sp["score"]})

    out: list[dict] = []
    for sp in merged:
        s, en = sp["start"], sp["end"]
        while s < en and text[s].isspace():
            s += 1
        while en > s and text[en - 1].isspace():
            en -= 1
        if s >= en:
            continue
        span_text = text[s:en].strip().lower()
        if (span_text in _NEVER_SCRUB or span_text in _COUNTRY_NAMES
                or span_text in _HISTORICAL_POLITY_NAMES or span_text in _LANGUAGE_NAMES):
            continue
        # The gate, applied to the reassembled entity rather than to the
        # subword pieces it was built from.
        if sp["score"] < _NER_MIN_SCORE_BY_LABEL.get(sp["label"], _NER_MIN_SCORE):
            continue
        if _rejected_in_context(text, s, en, sp["label"]):
            continue
        if sp["label"] == "CREDITCARDISSUER" and _is_unrecognised_card_issuer(text, s, en):
            continue
        if sp["label"] == "URL":
            # Measured 2026-11-24 on a fresh install:
            # - the span can stop a subword short ("https://github.com/psf/requests"
            #   reached the model as "§URL_1§s what is this");
            # - a file path is not a URL, yet "Documents/cua_scn/v8/marks.csv"
            #   came through as "open §URL_1§ and tell me...", and every
            #   read-this-file turn failed.
            # So the whole whitespace-delimited token is judged: scrubbed whole
            # if it is a URL, left alone if it is not, and never twice.
            while s > 0 and not text[s - 1].isspace() and text[s - 1] not in "([{<'\"`=":
                s -= 1
            # Stop at quotes and angle brackets too: in HTML the URL ends at its
            # closing quote, and running on to whitespace swallowed `"><style>`.
            while en < len(text) and not text[en].isspace() and text[en] not in "'\"<>`":
                en += 1
            while en > s and text[en - 1] in ".,;:!?)]}>'\"":
                en -= 1
            if not _looks_like_url(text[s:en]):
                continue
            # Anything already found inside this token is part of the URL:
            # "my site priya-portfolio.dev/about" had USERNAME 'priya' and a URL
            # over the same characters, and replacing both corrupted the text.
            while out and out[-1]["end"] > s:
                s = min(s, out.pop()["start"])
        out.append({"start": s, "end": en, "label": sp["label"], "text": text[s:en]})
    return out


_URL_SCHEME_RE = re.compile(r"^[A-Za-z][\w+.-]*://\S")
_URL_HOST_RE = re.compile(
    r"^(?:www\.)?[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|in|io|ai|dev|edu|gov|co|uk|app|me|info|xyz|tv"
    r"|ly|gg|so|us|ca|au|de|fr|jp|ru|cn|br|it|es|nl|eu|biz|site|online|tech|blog|page|link|cloud"
    r"|store|shop|news|live|world|wiki)(?::\d+)?(?:[/?#]\S*)?$", re.IGNORECASE)


def _looks_like_url(token: str) -> bool:
    """A scheme (https://, file://, ftp://), or a host on a real top-level
    domain. "Documents/cua_scn/v8/marks.csv", "src/app.py" and "lecture.pptx"
    are paths and file names, and stay as written."""
    return bool(_URL_SCHEME_RE.match(token) or _URL_HOST_RE.match(token))


# Labels whose value is ordinary language, where case is how it happened to be
# typed rather than part of what it is. Measured live: "Jake called me. Also
# jake texted." handed the model two different placeholders for one person.
#
# Scoped, not applied to every label: "Hunter2" and "hunter2" are different
# passwords, and a username, URL path, key or wallet address can differ from
# another only by case. Folding those would rehydrate the wrong secret into a
# tool call.
#
# Case only. "Jaek" is deliberately NOT folded into "Jake" — a spelling
# distance small enough to catch typos also collapses Jon/Joan and Ali/Alia,
# which are different people.
_CASE_INSENSITIVE_LABELS = {
    "FIRSTNAME", "MIDDLENAME", "LASTNAME", "PREFIX",
    "CITY", "COUNTY", "STATE", "STREET", "SECONDARYADDRESS",
    "COMPANYNAME", "JOBAREA", "JOBTITLE", "JOBTYPE",
    "CREDITCARDISSUER", "EYECOLOR", "GENDER", "SEX",
}


class ScrubSession:
    """Reversible PII scrubber with a per-session placeholder map."""

    def __init__(self) -> None:
        self._to_placeholder: dict[str, str] = {}   # original  -> §LABEL_n§
        self._folded: dict[str, str] = {}            # casefolded original -> §LABEL_n§
        self.to_original: dict[str, str] = {}        # §LABEL_n§ -> original
        self._counters: dict[str, int] = {}
        self.events: list[dict] = []                 # ordered unique reveals

    def _placeholder_for(self, original: str, label: str) -> str:
        existing = self._to_placeholder.get(original)
        if existing:
            return existing
        folded = original.casefold() if label in _CASE_INSENSITIVE_LABELS else None
        if folded is not None:
            existing = self._folded.get(folded)
            if existing:
                # Another spelling of a value already seen. It gets that
                # placeholder, but rehydration keeps the FIRST spelling and
                # there is no second reveal entry: the scheduler builds its
                # tool-call rehydration map from the reveal keyed by
                # placeholder, so a second entry would make a tool call and
                # the streamed reply restore different spellings.
                self._to_placeholder[original] = existing
                return existing
        n = self._counters.get(label, 0) + 1
        self._counters[label] = n
        ph = f"§{label}_{n}§"
        self._to_placeholder[original] = ph
        if folded is not None:
            self._folded[folded] = ph
        self.to_original[ph] = original
        self.events.append({"original": original, "placeholder": ph, "label": label})
        return ph

    def scrub(self, text: str) -> str:
        if not text:
            return text
        spans = _detect_spans(text)  # left-to-right (reading order)
        if not spans:
            return text
        # Assign placeholders in reading order so numbering reads naturally…
        for sp in spans:
            self._placeholder_for(sp["text"], sp["label"])
        # …but splice right-to-left so earlier offsets stay valid.
        chars = list(text)
        for sp in sorted(spans, key=lambda x: x["start"], reverse=True):
            chars[sp["start"]:sp["end"]] = list(self._to_placeholder[sp["text"]])
        return "".join(chars)

    def rehydrate(self, text: str) -> str:
        if not text:
            return text
        # Replace longer placeholders first so §X_10§ isn't clobbered by §X_1§.
        for ph in sorted(self.to_original, key=len, reverse=True):
            if ph in text:
                text = text.replace(ph, self.to_original[ph])
        # Safety net: strip any complete placeholder we couldn't map (the model
        # echoed or invented it) so a raw §...§ token never reaches the user.
        text = _LEFTOVER_PLACEHOLDER_RE.sub("[redacted]", text)
        return text

    @property
    def mapping(self) -> list[dict]:
        """Ordered, unique [{original, placeholder, label}] — for the UI reveal.
        Stays on-device; it's the user's own data shown back to them."""
        return list(self.events)


class StreamRehydrator:
    """Rehydrate placeholders in a streamed token sequence, buffering a trailing
    partial placeholder until the rest of it arrives."""

    def __init__(self, session: ScrubSession) -> None:
        self._s = session
        self._buf = ""

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out = self._s.rehydrate(self._buf)
        m = _PARTIAL_PLACEHOLDER_RE.search(out)
        if not m:
            self._buf = ""
            return out
        self._buf = out[m.start():]  # hold the possible partial
        return out[: m.start()]

    def flush(self) -> str:
        out = self._s.rehydrate(self._buf)
        self._buf = ""
        # Drop a dangling partial placeholder left at end-of-stream (rehydrate's
        # full-token sweep won't catch an unterminated one).
        out = _DANGLING_PLACEHOLDER_RE.sub("", out)
        return out
