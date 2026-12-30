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

import bisect
import hashlib
import ipaddress
import itertools
import json
import logging
import re
import sys
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Callable

from . import address_text, code_words, id_text, indian_names, name_lists, plain_text, secret_text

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

_REGEX_PATTERNS: dict[str, str] = {
    "EMAIL":       r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
    "IPV4":        r'\b(?:\d{1,3}\.){3}\d{1,3}\b',
    # Named as the model names it, so _merge_and_gate joins the two: as
    # "CREDIT_CARD" it was a different label, the model's '4' kept the start,
    # and one card reached the provider as two placeholders (2026-11-24).
    "CREDITCARDNUMBER": r'\b(?:\d{4}[-\s]?){3}\d{4}\b',
    "API_KEY":     r'(?:api_key|secret|password|token|key)["\']?\s*[:=]\s*["\']?([a-zA-Z0-9_\-\.]{16,})["\']?',
    # Digits right after a word that says they are a secret. The model missed
    # both "'upi_pin': 4821" and "door code: 7731" (2026-11-24, before and
    # after the shape rules), so the backstop takes them whatever it thinks.
    "PIN":         (r'(?i)(?<![A-Za-z])(?:pin|otp|cvv|cvc|passcode|(?:door|access|security|lock|locker|gate'
                    r'|verification|confirmation|login|wifi)\s*code)["\']?\s*(?:(?:is|:|=)\s*)?["\']?(\d{3,8})\b'),
    "GENERIC_KEY": r'\b[a-zA-Z0-9]{32,}\b',
    # Longest-first so "New Delhi" wins over "Delhi".
    "CITY":        r'\b(?:' + '|'.join(
                       re.escape(c) for c in sorted(_CITY_GAZETTEER, key=len, reverse=True)
                   ) + r')\b',
}


_BEFORE_AT = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._%+-")
_AFTER_AT = re.compile(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


def _emails(text: str) -> "list[tuple[int, int]]":
    """Where the EMAIL pattern matches, found from each "@" outwards.

    The pattern alone tries every letter of a word that has no "@" in it, and reads to the word's end each
    time: a picture written as 60,000 letters took 6 s and one of 500,000 would have taken seven minutes,
    with every other request waiting, since a pattern at work lets no other thread run."""
    found = []
    done, at = 0, text.find("@")
    while at >= 0:
        start = at
        while start > done and text[start - 1] in _BEFORE_AT:
            start -= 1
        host = _AFTER_AT.match(text, at + 1) if start < at else None
        if host:
            found.append((start, host.end()))
            done = host.end()
        at = text.find("@", max(at + 1, done))
    return found


def _with_stand_ins(text: str, spans: list[dict], stand_in) -> str:
    """`text` with each span replaced by what `stand_in(span)` gives."""
    spans = sorted(spans, key=lambda s: s["start"])
    if any(a["end"] > b["start"] for a, b in zip(spans, spans[1:])):
        # Two that share characters (an address that grew to its closing quote over a later find):
        # right to left, so that nothing of either is left standing.
        chars = list(text)
        for sp in sorted(spans, key=lambda s: s["start"], reverse=True):
            chars[sp["start"]:sp["end"]] = stand_in(sp)
        return "".join(chars)
    out, at = [], 0
    for sp in spans:
        out += (text[at:sp["start"]], stand_in(sp))
        at = sp["end"]
    return "".join(out) + text[at:]


def _regex_redact(text: str) -> str:
    if not text:
        return text
    known = _as_read(text, lambda read: _merge_and_gate(read, _sure_matches(read)))
    text = _with_stand_ins(text, known, lambda sp: f"[{sp['label']}]")
    count = len(known)
    for label, pattern in _REGEX_PATTERNS.items():
        if label == "EMAIL":
            emails = _emails(text)
            count += len(emails)
            text = _with_stand_ins(text, [{"start": s, "end": e} for s, e in emails], lambda _sp: "[EMAIL]")
            continue
        matches = re.findall(pattern, text)
        if matches:
            count += len(matches)
            if label == "API_KEY":
                text = re.sub(pattern, lambda m: m.group(0).replace(m.group(1), "[REDACTED]"), text)
            elif label == "PIN":
                text = re.sub(pattern, lambda m: m.group(0)[:m.start(1) - m.start()] + "[PIN]"
                              + m.group(0)[m.end(1) - m.start():], text)
            else:
                text = re.sub(pattern, f"[{label}]", text)
    if count:
        log.debug(f"regex redacted {count} items")
    return text


# ── DeBERTa model (lazy, background) ──────────────────────────────────────────

_MODEL_ID = "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2"

_pipeline = None          # the name finder (models/small_deberta.py), set when ready
_model_loading = False
_model_failed = False
_failed_at: "float | None" = None   # when it failed; after RETRY_S the next message tries again
RETRY_S = 60.0
_model_came = 0           # bytes of it downloaded so far, while it loads
_fetching = False         # its files are on their way, before anybody needs them (fetch_ahead)
_fetch_lock = threading.Lock()      # one download at a time: a message that comes meanwhile waits for the one there is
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
    """Where the model is, as a folder.

    - A build that carries it: PyInstaller extracts datas under sys._MEIPASS → models/pii.
    - Dev run: backend/models/pii, where fetch_pii_model.py puts it.
    - Otherwise the copy the installer or Primnox itself downloaded, fetched now if it
      isn't there yet (models/hub.py). Until it is, no message goes to a hosted model.
    """
    if carried := _carried():
        log.info(f"Using bundled PII model at {carried}")
        return carried
    from ..models import hub

    def tell(came: int) -> None:
        global _model_came
        if declined():                  # "Go without it", said while it was on its way
            raise hub.NotWanted("the Privacy Mirror's model was turned down")
        _model_came = came

    with _fetch_lock:
        return hub.mirror_folder(tell)


def _carried() -> "str | None":
    """The model that came with this build or this checkout, if one did."""
    candidates = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base) / "models" / "pii")
        candidates.append(Path(sys.executable).resolve().parent / "models" / "pii")
    candidates.append(Path(__file__).resolve().parents[2] / "models" / "pii")
    for path in candidates:
        if (path / "config.json").exists():
            return str(path)
    return None


def switched_on() -> None:
    """The person has just switched the Mirror on: its model is fetched now, in the background. It is off until then, so nothing
    was fetched, and their next message would have waited 45 s for 370 MB and been refused."""
    if not _fetching:
        threading.Thread(target=fetch_ahead, name="pii-model-fetch", daemon=True).start()


def fetch_ahead(pauses: "tuple[float, ...]" = (0, 60, 300, 900)) -> None:
    """Fetches the model's files as Primnox opens, if they aren't here. Blocks: app.py gives it a thread.

    The installer doesn't carry them, and with the first message their 370 MB began only when somebody had written it:
    it waited 45 s and was refused (2026-12-28). Now they come while the person signs in and chooses a model. Onto the
    disk only: in memory it is 500 MB, which who only came to read shouldn't pay (gateway.about_to_be_written_to).
    `pauses`: Primnox may open with Windows, before there is a connection."""
    global _fetching
    from ..settings import service as settings_service
    for pause in pauses:
        time.sleep(pause)
        if _pipeline is not None or declined() or _carried() or not settings_service.mirror_on():
            return
        _fetching = True
        try:
            _resolve_model_source()
            return
        except Exception as exc:                            # noqa: BLE001 - the next try, or the first message, asks again
            log.warning(f"PII model not fetched yet: {exc}")
        finally:
            _fetching = False


def _load_model() -> None:
    global _pipeline, _model_loading, _model_failed, _failed_at, _model_came
    try:
        _model_came = 0
        model_src = _resolve_model_source()
        log.info(f"Loading PII model ({model_src})…")
        # In numpy, without PyTorch (models/small_deberta.py). Not int8, however tempting: dynamic quantization of its
        # linear layers halves the time and the model then finds nothing (0 of 368 on 17 windows; per channel 22 of
        # 344 stay the same, 41 with only the feed-forward layers done). Measured 2026-12-23.
        from ..models import small_deberta
        finder = small_deberta.Finder(model_src)
        # Turned down while it was loading: it stays out.
        _pipeline = None if declined() else finder
        log.info("PII model ready")
    except Exception as exc:
        _model_failed, _failed_at = True, time.monotonic()
        log.warning(f"PII model failed to load; messages to hosted models wait: {exc}")
    finally:
        _model_loading = False


def declined() -> bool:
    """The person chose to go without the model: then the patterns are all there is, and they know it."""
    from ..models import parts
    return parts.declined("mirror")


def chosen(wanted: bool) -> None:
    """The person has just said whether they want the model (models/parts.py)."""
    global _pipeline, _model_failed, _failed_at
    _model_failed, _failed_at = False, None
    if wanted:
        _ensure_model_loading()
    else:
        _pipeline = None


def _ensure_model_loading() -> None:
    global _model_loading, _model_failed
    if declined():
        return
    with _load_lock:
        if _model_failed and _failed_at is not None and time.monotonic() - _failed_at > RETRY_S:
            _model_failed = False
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


_CAPITALISED_RE = re.compile(r"(?<!\w)[^\W\d_a-z][^\W\d_A-Z]{1,30}(?!\w)")
_MOST_MENTIONS = 24


def _one_mention_each(segments: "list[tuple[int, str]]") -> "list[tuple[int, str]]":
    """For a word with a capital that stands twice in ONE sentence ("Priya said Priya would call
    Priya's mom"), the stretch from one mention to the next: a sentence on its own is still blind to
    it, and one stretch is enough, as what is found there is spread to the rest. A few words at most,
    since code has many such and each is one more reading."""
    out: list[tuple[int, str]] = []
    done: set[str] = set()
    for offset, segment in segments:
        at: dict[str, list[int]] = {}
        for m in _CAPITALISED_RE.finditer(segment[:4000]):
            at.setdefault(m.group(0), []).append(m.start())
        for word, places in at.items():
            if len(places) > 1 and word not in done:
                done.add(word)
                # The last mention, with what follows it, reads most like a sentence of its own.
                start = places[-1]
                out.append((offset + start, segment[start:start + 160]))
                if len(out) >= _MOST_MENTIONS:
                    return out
    return out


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
    repeated = _repeated_words(text)
    if not repeated:
        return []
    windows: list[tuple[int, str]] = _one_mention_each(segments)
    if len(segments) <= 1:
        return windows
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

    return _with_stand_ins(text, spans, lambda sp: f"[{sp['label']}]")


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

    Returns True if the model is ready, False if it's still loading, failed, or
    not wanted. Only in the last case does the caller go on with the regex
    backstop (emails / IPs / cards / keys, but not names or addresses): see
    gateway._scrub_outbound. The wait only ever happens while the model is mid-load; once ready
    it returns instantly.
    """
    if _pipeline is not None:
        return True
    _ensure_model_loading()             # a failure long enough ago is tried again
    if _model_failed or not _model_loading and _pipeline is None:
        return False
    import time as _t
    deadline = _t.time() + max(0.0, timeout)
    while _t.time() < deadline:
        if _pipeline is not None:
            return True
        if _model_failed:
            return False
        _t.sleep(0.15)
    return _pipeline is not None


def model_status() -> str:
    if _pipeline is not None:
        return "ready"
    if declined():
        return "declined"
    if _model_loading or _fetching:
        return "loading"
    if _model_failed:
        return "failed"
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
# A label can have a _ or a digit of its own: "§API_KE" and "§IPV4_" were not held, and the
# reply showed §API_KEY_1§ and §IPV4_1§.
_PARTIAL_PLACEHOLDER_RE = re.compile(r"§[A-Z0-9_]*$")

# Safety nets so a raw placeholder NEVER reaches the user: a complete §LABEL_n§
# we have no mapping for (model echoed/invented it), and a dangling partial left
# at end-of-stream. Both require ≥1 letter so legit "§5" (section 5) is untouched.
_LEFTOVER_PLACEHOLDER_RE = re.compile(r"§[A-Z][A-Z0-9_]*_\d+§")
_DANGLING_PLACEHOLDER_RE = re.compile(r"§[A-Z][A-Z0-9_]*$")


# Labels where the tokenizer's leftovers show up as "names". Scoped to these
# rather than applied to every label: an ACCOUNTNUMBER or a CREDITCARDNUMBER
# can legitimately sit inside a longer run of digits, and rejecting those for
# not aligning to a word boundary would be a leak.
_NAME_LABELS = {"FIRSTNAME", "LASTNAME", "MIDDLENAME"}
_PLACE_LABELS = {"CITY", "STATE", "COUNTY", "STREET"}


def _whole_word(text: str, start: int, end: int) -> tuple[int, int]:
    """A name or place the tokenizer cut unevenly, out to the ends of its word.

    `_is_word_fragment` drops what is flanked by letters, and with "bye" -> 'e' it dropped
    "rahul shar|ma", "Kon|dapur" and "Rahul|ko" (Rahul, to somebody writing Hindi), which went out
    whole. The tail of an ordinary word is the smaller part of it; these are the larger."""
    s, e = start, end
    while s > max(0, start - _REACH) and text[s - 1].isalpha():
        s -= 1
    while e < min(len(text), end + _REACH) and text[e].isalpha():
        e += 1
    first, last = start, end            # the found part of the two words at its ends
    while first < end and text[first].isalpha():
        first += 1
    while last > start and text[last - 1].isalpha():
        last -= 1
    if s < start and (first - start) * 2 <= first - s:
        s = start
    if e > end and (end - last) * 2 <= e - last:
        e = end
    return s, e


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
    r'(?<!\d)\d+(?:\.\d+)?(?:\s*(?:→|->|,)\s*\d+(?:\.\d+)?){2,}'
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
    said = text[start:end].strip().lower()
    if said in ("visa", "discover", "elo", "mir", "troy", "verve"):
        # Words of their own too. "Do i need a visa for vietnam" went out as "do i need a §CREDITCARDISSUER_1§ for
        # vietnam" (2026-12-23). A card, on a line about one; and even there the name says nothing about anybody.
        line = text[text.rfind("\n", 0, start) + 1:(n if (n := text.find("\n", end)) != -1 else len(text))]
        return not _CARD_LINE_RE.search(line[max(0, start - text.rfind("\n", 0, start) - 121):][:240 + len(said)])
    return said not in _KNOWN_CARD_ISSUERS


_CARD_LINE_RE = re.compile(r"(?i)\b(?:card|cards|credit|debit|cvv|cvc|master ?card|amex|american express|rupay|maestro|upi|ending(?: in)? \d{4}|pay(?:ing|s)? (?:with|by|using)|\d{4}[ -]?\d{4})")


# What was found in a text, kept while Primnox runs: each step of a reply sends the
# whole conversation again, and each scan read all of it. Measured 2026-12-17 on a
# Code job: half a second more with every step, 6 s of scanning at the twelfth. The
# key is a digest, and one model's findings are never used for another's.
_FOUND_MOST = 2000
_found: "OrderedDict[bytes, list[dict]]" = OrderedDict()
_found_by: object = None
_found_lock = threading.Lock()


# One scan at a time. numpy already spreads one over every core, and two at once do not
# share them, they fight over them. Measured 2026-12-22 on 4 cores: the lines of two web
# pages took 7.5 s taking turns, and were not done after 75 s side by side; two chats each
# changing a page waited five and a half minutes for this. Held for one batch, so a short
# message waits for a batch of someone else's page and never for the page.
_model_turn = threading.Lock()

# What the model said about one window or one sentence, by its exact words. A page read back
# after a change is the same page but for a few lines, and markup repeats itself: 36 of a
# page's 320 lines were said twice. Offsets are the piece's own. In memory only, like `_found`.
_READ_MOST = 20_000
_read: "OrderedDict[bytes, list[dict]]" = OrderedDict()
_read_by: object = None


class StoppedReading(BaseException):
    """The person pressed Stop while their text was being read. Not an Exception: everything here goes on
    after one of those, and what went on without having been read was sent as it was."""


# Told how many characters have just been read, and answers whether to go on.
_watching: "ContextVar[Callable[[int], bool] | None]" = ContextVar("primnox_mirror_watching", default=None)


@contextmanager
def watched(goes_on: Callable[[int], bool]):
    """While text is read in here, `goes_on(characters)` hears of it after each piece and before the first."""
    token = _watching.set(goes_on)
    try:
        yield
    finally:
        _watching.reset(token)


def _said_read(characters: int) -> None:
    goes_on = _watching.get()
    if goes_on is not None and not goes_on(characters):
        raise StoppedReading


def unread(texts: "list[str]") -> int:
    """How many characters of these the model will read: each new one whole, and most of it once more by
    the sentence (_isolation_windows)."""
    if _pipeline is None:
        return 0
    with _found_lock:
        new = [t for t in dict.fromkeys(texts) if (key := _hash(t)) not in _found
               and key not in _from_before and key not in _written_by_host]
    return 2 * sum(map(len, new))


# How details are found: the model and the rules around it. What is kept of a message
# (privacy/kept.py) goes by it, so a change to the rules is a new name here, and everything
# is read again once. tests/test_privacy_kept.py fails until that is done.
RULES = "2026-12-23g"
# What was found in earlier messages before this start of Primnox, by hash.
_from_before: "OrderedDict[bytes, list[dict]]" = OrderedDict()


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def remember(text: str, finds: list) -> None:
    """`finds` ([start, end, label]) were found in `text` by these same rules, in an earlier run."""
    with _found_lock:
        _from_before[bytes.fromhex(text_hash(text))] = [
            {"start": s, "end": e, "label": label, "text": text[s:e]} for s, e, label in finds]
        while len(_from_before) > _FOUND_MOST:
            _from_before.popitem(last=False)


def found_in(text: str) -> "list | None":
    """What a whole reading of `text` found, as `remember` takes it. None when there has been none."""
    key = bytes.fromhex(text_hash(text))
    with _found_lock:
        spans = _found.get(key)
    return None if spans is None else [[s["start"], s["end"], s["label"]] for s in spans]


def _entities_of(pieces: list[str], batch_size: int) -> list[list[dict]]:
    """The model's entities for each of `pieces`, in order; only new ones are run.

    Shortest first: a batch is padded to its longest, so a `}` beside a paragraph cost as much
    as the paragraph. 9.9 s became 6.2 for one page, with the same findings on all 284 lines."""
    global _read_by
    pipeline = _pipeline
    key = {p: hashlib.sha256(p.encode("utf-8", "surrogatepass")).digest() for p in pieces}
    known: dict[str, list[dict]] = {}
    with _found_lock:
        if _read_by is not pipeline:
            _read.clear()
            _read_by = pipeline
        for p, k in key.items():
            if k in _read:
                _read.move_to_end(k)
                known[p] = _read[k]
    new = sorted((p for p in key if p not in known), key=len)
    if new:
        _said_read(0)
    for i in range(0, len(new), batch_size):
        batch = new[i:i + batch_size]
        with _model_turn:
            # A lone text as itself: handed a list, the pipeline answers with a list of lists.
            said = [pipeline(batch[0])] if len(batch) == 1 else pipeline(batch, batch_size=batch_size)  # type: ignore[operator]
        with _found_lock:
            for p, entities in zip(batch, said):
                known[p] = entities
                if _read_by is pipeline:
                    _read[key[p]] = entities
            while len(_read) > _READ_MOST:
                _read.popitem(last=False)
        _said_read(sum(map(len, batch)))
    return [known[p] for p in pieces]


def _spans_of(text: str) -> list[dict]:
    global _found_by
    pipeline, key = _pipeline, hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()
    with _found_lock:
        if _found_by is not pipeline:
            _found.clear()
            _found_by = pipeline
        if key in _found:
            _found.move_to_end(key)
            return [dict(s) for s in _found[key]]
        if key in _from_before:
            return [dict(s) for s in _from_before[key]]
    trouble: list[str] = []
    spans = _detect_spans(text, trouble)
    # A scan the model missed part of is done again next time, not remembered.
    if not trouble and pipeline is not None and pipeline is _pipeline:
        with _found_lock:
            if _found_by is pipeline:
                _found[key] = [dict(s) for s in spans]
                while len(_found) > _FOUND_MOST:
                    _found.popitem(last=False)
    return spans


def _as_read(text: str, look: "Callable[[str], list[dict]]") -> list[dict]:
    """What `look` finds in `text` with everything unseen taken out of it, as spans over `text` itself."""
    read = plain_text.plain(text)
    if read is None:
        return look(text)
    found = []
    for sp in look(read[0]):
        start, end = plain_text.in_original(text, read[1], sp["start"], sp["end"])
        found.append({**sp, "start": start, "end": end, "text": text[start:end]})
    return found


def _detect_spans(text: str, trouble: "list[str] | None" = None) -> list[dict]:
    """Private details in `text`, looked for in it as it reads (plain_text.py)."""
    return _as_read(text, lambda read: _detect_in(read, trouble))


def _detect_in(text: str, trouble: "list[str] | None" = None) -> list[dict]:
    """Return non-overlapping PII spans [{start, end, label, text}] for `text`,
    using the DeBERTa model when ready, always backstopped by regex, then
    re-checked sentence by sentence for repeated values and extended to every
    occurrence of what was found."""
    spans: list[dict] = []

    if _pipeline is not None:
        for i, chunk in _token_windows(text):
            try:
                [entities] = _entities_of([chunk], 1)
            except Exception as exc:
                # Still swallowed — a redactor that raises would cost the user
                # their turn — but no longer silent. This branch means the
                # model saw NOTHING for this window and only the regex
                # backstop applies to it, which has no pattern for names or
                # places. That is a leak, and it needs to be greppable.
                log.error("PII MODEL SKIPPED %d chars at offset %d (%s) — "
                          "names and places in this window were NOT redacted",
                          len(chunk), i, exc)
                if trouble is not None:
                    trouble.append("window")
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
    regex_spans = _regex_matches(text)
    # With them the Indian names and towns known by their spelling. Certain too: "Guntur" went out because
    # the model half took it for something else, and that guess then failed its own gate.
    listed = [{"start": s, "end": en, "label": label, "text": text[s:en], "score": 1.0}
              for s, en, label in indian_names.find(text)]
    if listed:
        cover = _joined(regex_spans)
        ends = [c["end"] for c in cover]
        regex_spans += [piece for sp in listed for piece in _minus(sp, _touching(sp, cover, ends), text)]
    # A regex match is whole; the model's subword pieces over the same
    # characters are not. Measured 2026-11-24: "the server ip is 10.0.0.5"
    # came back from the model as ' 10' BUILDINGNUMBER, '.' AMOUNT, '0.0.5'
    # DATE. The first piece started earlier, so the merge clipped the regex
    # IPV4 span to a partial address, and a partial address is not an address.
    # Model pieces give way to a regex match over the characters they share,
    # and keep the rest: dropping a whole model span that merely touched a
    # regex match would expose its other characters (a gazetteer CITY inside a
    # "Bengaluru 560038" span must not uncover the PIN code).
    if spans:
        cover = _joined(regex_spans)
        ends = [c["end"] for c in cover]
        spans = [piece for sp in spans
                 for piece in _minus(sp, _touching(sp, cover, ends), text)]
    spans += regex_spans

    found = _merge_and_gate(text, spans)

    if _pipeline is not None:
        taken, repeats = _Taken(text, found), {}
        for sp in _merge_and_gate(text, _isolation_spans(text, trouble)):
            # Only a value that repeats — see _SENTENCE_END_RE for why the
            # pass is not trusted with anything else.
            if sp["text"] not in repeats:
                repeats[sp["text"]] = _repeats(text, sp["text"])
            if not repeats[sp["text"]] or taken.any(sp["start"], sp["end"]):
                continue
            taken.add(sp["start"], sp["end"])
            found.append(sp)

    found = _propagate_to_repeats(text, found)
    # Not said of a "sure" find or a place: only what was taken for a name says what stands beside it is one.
    names = [(sp["start"], sp["end"]) for sp in found if sp["label"] in _NAME_LABELS]
    more: list[dict] = []
    for start, end in name_lists.beside(text, names):
        if text[start:end].lower() in _NEVER_SCRUB | _COUNTRY_NAMES:
            continue
        # Of a whole name, what isn't hidden yet: with प्रिया known, the नायर beside it went out.
        for piece in _minus({"start": start, "end": end, "label": "FIRSTNAME", "text": text[start:end]},
                            _joined([sp for sp in found + more if sp["start"] < end and start < sp["end"]]), text):
            at = piece["start"] + len(piece["text"]) - len(piece["text"].lstrip())
            to = at + len(piece["text"].strip())
            more.append({**piece, "start": at, "end": to, "text": text[at:to]})
    return _propagate_to_repeats(text, found + more) if more else found


def _sure_matches(text: str) -> list[dict]:
    """Secrets, phone numbers, IDs and Indian addresses: found by a rule that says what they are, so no gate asks again.
    A list of three phone numbers reads like version numbers to one of those."""
    return [{"start": s, "end": en, "label": label, "text": text[s:en], "score": 1.0, "sure": True}
            for s, en, label in (*secret_text.find(text), *id_text.find(text), *address_text.find(text))]


def _regex_matches(text: str) -> list[dict]:
    """Everything the patterns find. The older, looser ones give way to the sure ones: "98.765.432.10"
    has the look of an IP address, isn't one, and used to be let go as one."""
    sure = _sure_matches(text)
    cover = _joined(sure)
    ends = [c["end"] for c in cover]
    return sure + [piece for sp in _loose_matches(text)
                   for piece in _minus(sp, _touching(sp, cover, ends), text)]


def _loose_matches(text: str) -> list[dict]:
    found: list[dict] = []
    for label, pattern in _REGEX_PATTERNS.items():
        if label == "EMAIL":
            found += ({"start": s, "end": en, "label": label, "text": text[s:en], "score": 1.0}
                      for s, en in _emails(text))
            continue
        for m in re.finditer(pattern, text):
            if label in ("API_KEY", "PIN") and m.groups():
                s, en = m.start(1), m.end(1)
            else:
                s, en = m.start(), m.end()
            # Score 1.0: a regex match is deterministic, so it is never the
            # thing a confidence gate should be second-guessing.
            found.append({"start": s, "end": en, "label": label,
                          "text": text[s:en], "score": 1.0})
    return found


def _regex_spans(text: str) -> list[dict]:
    """What the patterns alone find, judged and merged as the whole scan's are."""
    return _as_read(text, lambda read: _merge_and_gate(read, _regex_matches(read)))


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


def _joined(spans: list[dict]) -> list[dict]:
    """The characters `spans` cover, as spans in order with no two touching."""
    out: list[dict] = []
    for sp in sorted(spans, key=lambda s: s["start"]):
        if out and sp["start"] <= out[-1]["end"]:
            out[-1]["end"] = max(out[-1]["end"], sp["end"])
        else:
            out.append({"start": sp["start"], "end": sp["end"]})
    return out


def _touching(span: dict, cover: list[dict], ends: list[int]) -> list[dict]:
    """The parts of `cover` (from _joined, with its ends) that reach into `span`."""
    first = last = bisect.bisect_right(ends, span["start"])
    while last < len(cover) and cover[last]["start"] < span["end"]:
        last += 1
    return cover[first:last]


class _Taken:
    """Which characters of a text are spoken for. Asked of a list of spans, each new one was compared with
    every other: a 60 KB list of contacts took more than 8 s, four times that at twice the length."""

    def __init__(self, text: str, spans: list[dict]):
        self._marks = bytearray(len(text))
        for sp in spans:
            self.add(sp["start"], sp["end"])

    def add(self, start: int, end: int) -> None:
        self._marks[start:end] = b"\x01" * (end - start)

    def any(self, start: int, end: int) -> bool:
        return self._marks.find(1, start, end) >= 0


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


def _isolation_spans(text: str, trouble: "list[str] | None" = None) -> list[dict]:
    """Raw spans from running the model over each sentence on its own."""
    windows = _isolation_windows(text)
    if not windows:
        return []
    try:
        results = _entities_of([chunk for _, chunk in windows], _ISOLATION_BATCH_SIZE)
    except Exception as exc:
        # The full pass has already run, so this leaves exactly the
        # pre-isolation behaviour — which leaks repeated values. Loud for the
        # same reason as the full-pass failure above.
        log.error("PII ISOLATION PASS SKIPPED over %d sentence(s) (%s) — "
                  "repeated names and places were NOT re-checked",
                  len(windows), exc)
        if trouble is not None:
            trouble.append("sentences")
        return []
    spans: list[dict] = []
    for (offset, _), entities in zip(windows, results):
        spans.extend(_entity_spans(text, offset, entities))
    return spans


def _whole_occurrences(text: str, value: str, flags: int = 0):
    return re.finditer(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text, flags)


def _repeats(text: str, value: str) -> bool:
    """Whether `value` stands in `text` twice or more, in any case."""
    return len(list(itertools.islice(_whole_occurrences(text, value, re.IGNORECASE), 2))) == 2


class _Words:
    """Where each word of a text stands, so that one of its values can be found again without reading the
    whole text once for every value."""

    def __init__(self, text: str):
        self._text = text
        self._at: dict[str, list[int]] = {}
        for m in re.finditer(r"\w+", text):
            self._at.setdefault(m.group(0), []).append(m.start())

    def occurrences(self, value: str):
        """_whole_occurrences(text, value) as (start, end), for a value with a word in it. Every word of such
        a value is a whole word where the value stands too, so its rarest one says where to look."""
        text, size = self._text, len(value)
        places, within = min(((self._at.get(m.group(0), ()), m.start()) for m in re.finditer(r"\w+", value)),
                             key=lambda found: len(found[0]))
        done = 0
        for place in places:
            start = place - within
            end = start + size
            if (start >= done and text.startswith(value, start)
                    and not (start and _in_a_word(text[start - 1])) and not (end < len(text) and _in_a_word(text[end]))):
                yield start, end
                done = end


def _in_a_word(ch: str) -> bool:
    return ch == "_" or ch.isalnum()         # what \w means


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
    values = {(sp["text"], sp["label"]): sp.get("sure", False) for sp in spans if any(ch.isalpha() for ch in sp["text"])}
    if not values:
        return sorted(out, key=lambda x: x["start"])
    taken, words = _Taken(text, spans), _Words(text)
    for (value, label), sure in values.items():
        for start, end in words.occurrences(value):
            if taken.any(start, end) or (not sure and _rejected_in_context(text, start, end, label)):
                continue
            taken.add(start, end)
            out.append({"start": start, "end": end, "label": label, "text": value})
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


# How far to look on each side of a find for what it is part of. No name, sum or version number is longer, and
# walking to the ends of one unbroken run of digits from each find in it took minutes.
_REACH = 300


def _enclosing_identifier(text: str, start: int, end: int) -> str:
    s, en = start, end
    while s > max(0, start - _REACH) and _IDENT_CHARS_RE.match(text[s - 1]):
        s -= 1
    while en < min(len(text), end + _REACH) and _IDENT_CHARS_RE.match(text[en]):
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


_DATE_WORDS_RE = re.compile(
    r"(?i)(?:\d{1,4}(?:st|nd|rd|th)?|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs(?:day)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|of|the|[\s,./\-]+)+")
_BIRTH_RE = re.compile(r"(?i)\b(?:born|birth\w*|b-?day|b'day|dob|d\.o\.b|turn(?:s|ed|ing)?|years? old|aged?|janam|janma\w*)\b|పుట్టిన|జన్మ|जन्म|\U0001F382")


def _is_a_date_of_these_years(text: str, start: int, end: int) -> bool:
    """A day somewhere from a year ago to five years ahead, on a line that isn't about a birth. "Their sister's
    wedding is on 21 February 2027" went to the model as "is on §DOB_1§", and "when is it?" was answered with
    today's date (2026-12-23): a wedding, an exam, a flight can't be counted down to from behind a sign. Nobody
    who writes here was born in these years. An older day, a year of two digits that could be old, a day beside
    a word about a birth, and anything that isn't plainly a date, stay hidden."""
    from datetime import date
    span = text[start:end].strip()
    if not _DATE_WORDS_RE.fullmatch(span) or len(re.findall(r"\d+", span)) > 3:
        return False
    line = text[text.rfind("\n", 0, start) + 1:(n if (n := text.find("\n", end)) != -1 else len(text))]
    at = start - (text.rfind("\n", 0, start) + 1)
    if _BIRTH_RE.search(line[max(0, at - 80):at + (end - start) + 40]):
        return False
    this = date.today().year
    years = [int(y) for y in re.findall(r"(?<!\d)\d{4}(?!\d)", span)]
    if not years:
        named = any(re.search(rf"(?i)\b{m[:3]}", span) for m in _MONTH_NAMES)
        numbers = re.findall(r"\d+", span)
        if len(numbers) == 3:                           # 21/02/27: the last one is the year
            years = [2000 + int(numbers[2])] if len(numbers[2]) == 2 else [0]
        elif not (named and numbers and all(int(n) <= 31 for n in numbers)):
            return False                                # "14 February" is a day; "12/03" may be anything
    return all(this - 1 <= y <= this + 5 for y in years)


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


@lru_cache(maxsize=32)
def _is_about_a_secret(line: str) -> bool:
    """Kept, because every number of a file written as one line asks it of the same line."""
    return bool(_SENSITIVE_NUMBER_CONTEXT_RE.search(line))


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
    if code_words.is_code(text, start, end, label, _enclosing_identifier(text, start, end), _is_about_a_secret):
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
        if (_CSS_VALUES_RE.fullmatch(stripped) and not _is_about_a_secret(line_)
                and (_CSS_UNIT_RE.search(stripped)
                     or (("{" in line_ or ";" in line_) and re.search(r":\s*[^:;{}]*$", text[max(0, start - 60):start])))):
            return True                                 # "0.01ms", "0.5rem 0" as one span
        nl = text.find("\n", end)
        line = text[text.rfind("\n", 0, start) + 1:nl if nl != -1 else len(text)]
        if (_NUMBERISH_RE.fullmatch(stripped) and sum(line.count(ch) for ch in ";{}=()") >= 3
                and ("{" in line or "}" in line or "=" in line)
                and not _is_about_a_secret(line)):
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
    # Not AGE: every age is one or two digits, and this let all of them out.
    # A stray number tagged AGE is caught below, by the words around it.
    if label in ("DOB", "DATE") and re.fullmatch(r"\d{1,2}", stripped):
        return True
    if label in ("DATE", "DOB") and _is_a_date_of_these_years(text, start, end):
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
    least, most = max(0, ts - _REACH), min(len(text), te + _REACH)
    while ts > least and (text[ts - 1].isdigit() or text[ts - 1] in ".vV"):
        ts -= 1
    while te < most and (text[te].isdigit() or text[te] == "."):
        te += 1
    token = text[ts:te].strip(".")
    if _VERSION_RE.fullmatch(token) and not _parses_as_ip(token) and (
            _VERSION_CONTEXT_RE.search(text[max(0, ts - 24):ts])
            or token.count(".") >= 3):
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
    while s > max(0, start - _REACH) and text[s - 1] in _EXPRESSION_CHARS:
        s -= 1
    while en < min(len(text), end + _REACH) and text[en] in _EXPRESSION_CHARS:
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
    spans.sort(key=lambda x: (x["start"], not x.get("sure"), -(x["end"])))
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
                prev["sure"] = prev["sure"] or sp.get("sure", False)
                continue
            if sp["end"] <= prev["end"]:
                continue  # fully covered by a different label — drop
            sp = {**sp, "start": prev["end"]}  # clip
        merged.append({"start": sp["start"], "end": sp["end"], "label": sp["label"],
                       "score": sp["score"], "sure": sp.get("sure", False)})

    out: list[dict] = []
    for sp in merged:
        s, en = sp["start"], sp["end"]
        while s < en and text[s].isspace():
            s += 1
        while en > s and text[en - 1].isspace():
            en -= 1
        if s >= en:
            continue
        if sp["sure"]:
            s = max(s, out[-1]["end"]) if out else s
            if s >= en:
                continue
            # What stands beside it says it is one, so a password that is "chrome" or "10.2" stays one.
            out.append({"start": s, "end": en, "label": sp["label"], "text": text[s:en], "sure": True})
            continue
        if sp["label"] in _NAME_LABELS | _PLACE_LABELS:
            s, en = _whole_word(text, s, en)
        if out and s < out[-1]["end"]:
            # The one before grew over the start of this one, to the end of its word or address.
            s = out[-1]["end"]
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


_ENDS = 24      # characters at each end that say a cut message is this one


def _pieces_of(words: str, text: str) -> list[tuple[int, int, int]]:
    """Where `words` stands in `text`, as [(place in text, place in words, length)].

    One piece when it is there whole. Two when it was too long for the model and
    went as its start and its end (context/service.py cuts out the middle), or one
    when only its start went: each is followed character by character for as long as it is the same, so a place is
    never a guess. None when it isn't there."""
    at = text.rfind(words)
    if at >= 0:
        return [(at, 0, len(words))]
    if len(words) < 2 * _ENDS:
        return []
    at = text.rfind(words[:_ENDS])
    if at < 0:
        return []
    head = _ENDS
    while head < len(words) and at + head < len(text) and text[at + head] == words[head]:
        head += 1
    last = text.rfind(words[-_ENDS:], at + head)
    if last < 0:
        # With hardly any room only the start goes. Then the text stops there (or a
        # bracketed note follows); one that carries on differently is another message.
        stops = at + head == len(text) or text.startswith("\n\n[", at + head)
        return [(at, 0, head)] if stops else []
    size = _ENDS
    while size < len(words) - head and last > at + head and text[last - 1] == words[-size - 1]:
        last, size = last - 1, size + 1
    return [(at, 0, head), (last, len(words) - size, size)]


# Replies a hosted model wrote, by hash. Sent back to it with the next step they need no reading by the
# model that finds personal details: every word of them was either its own or a value Primnox put in for
# a placeholder, and those are known exactly. Reading them again, beside each new tool result, was 13.3 of
# the 13.8 seconds of Primnox's own time in three Code requests (2026-12-22).
# With each, the details that stand in it ([start, end, label]): the message one came from may no longer
# be sent, and then nothing else in the request says that "Priya" is a name.
_written_by_host: "OrderedDict[bytes, list]" = OrderedDict()
_WRITTEN_MOST = 4096


def _hash(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()


def standing_in(text: str, hidden: "dict[str, str]") -> list:
    """Where the first of each of `hidden` (detail: label) stands in `text`, as a word of its own."""
    found = []
    for original, label in hidden.items():
        if original in text and (m := next(_whole_occurrences(text, original), None)):
            found.append([m.start(), m.end(), label])
    return found


def written_by_hosted_model(text: str, finds: "list | None" = None) -> None:
    """`text` is a whole reply as it came from a model off this computer. Never a local one's: what it
    wrote was made from the real values, and may hold some that nothing else in the chat does."""
    with _found_lock:
        _written_by_host[_hash(text)] = finds or _written_by_host.get(_hash(text)) or []
        while len(_written_by_host) > _WRITTEN_MOST:
            _written_by_host.popitem(last=False)


class ScrubSession:
    """Reversible PII scrubber with a per-session placeholder map."""

    def __init__(self) -> None:
        self._to_placeholder: dict[str, str] = {}   # original  -> §LABEL_n§
        self._folded: dict[str, str] = {}            # casefolded original -> §LABEL_n§
        self.to_original: dict[str, str] = {}        # §LABEL_n§ -> original
        self._counters: dict[str, int] = {}
        self.events: list[dict] = []                 # ordered unique reveals
        self.replaced: list[tuple[str, list[dict]]] = []  # each text scrubbed, and where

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
        spans = _spans_of(text)  # left-to-right (reading order)
        # Kept even when nothing was found: "nothing here was hidden" is what
        # stops an older text that quotes this one from answering for it.
        self.replaced.append((text, spans))
        if not spans:
            return text
        # Assigned in reading order, so that the numbering reads naturally.
        for sp in spans:
            self._placeholder_for(sp["text"], sp["label"])
        return _with_stand_ins(text, spans, lambda sp: self._to_placeholder[sp["text"]])

    def hand_back(self, written: str, stood_for: "dict[str, tuple[str, str]]") -> str:
        """The model's own words (OwnWords) for this request: its stand-ins under the names they go by now,
        and none it made up. Call it once the rest of the request is scrubbed: a detail hidden anywhere
        in the request is hidden here too, should the model have written the same word by itself."""
        def now(m: "re.Match") -> str:
            detail = stood_for.get(m.group(0))
            return self._placeholder_for(*detail) if detail else "[redacted]"
        text = _DANGLING_PLACEHOLDER_RE.sub("", _LEFTOVER_PLACEHOLDER_RE.sub(now, written))
        taken = _Taken(text, [{"start": m.start(), "end": m.end()} for m in _LEFTOVER_PLACEHOLDER_RE.finditer(text)])
        out = []
        for value, stand_in in sorted(self._to_placeholder.items(), key=lambda kv: len(kv[0]), reverse=True):
            # As for a value repeated in one text (_propagate_to_repeats): "30" says nothing of every other
            # 30. A number as long as a telephone's does.
            if value not in text or not (any(c.isalpha() for c in value) or sum(c.isdigit() for c in value) >= 5):
                continue
            label = stand_in.strip("§").rsplit("_", 1)[0]
            for m in _whole_occurrences(text, value):
                if taken.any(m.start(), m.end()) or _rejected_in_context(text, m.start(), m.end(), label):
                    continue
                taken.add(m.start(), m.end())
                out.append({"start": m.start(), "end": m.end(), "stand_in": stand_in})
        return _with_stand_ins(text, out, lambda here: here["stand_in"])

    def hidden_in(self, words: str) -> list[dict]:
        """Where in `words`, the person's own message, something was replaced:
        [{start, end, label, placeholder}], left to right.

        Read off what was really sent, never by looking for the values again: a
        value can be caught in one place and missed in another, and a bar drawn
        over a word that went out in the clear would be a lie. The newest text
        that carries the message is the message itself; an older one may quote
        it. Offsets count UTF-16 units, as the interface's strings do. The words
        themselves are not in it, so storing it copies nothing private."""
        if not words.strip():
            return []
        pieces, spans = next(((p, s) for t, s in reversed(self.replaced) if (p := _pieces_of(words, t))), ([], []))
        wide = [i for i, ch in enumerate(words) if ch > "\uffff"]
        units = lambda n: n + bisect.bisect_left(wide, n)   # noqa: E731
        out = []
        for sp in sorted(spans, key=lambda x: x["start"]):
            for in_text, in_words, size in pieces:
                start = max(sp["start"] - in_text, 0) + in_words
                end = min(sp["end"] - in_text, size) + in_words
                if start < end:
                    out.append({"start": units(start), "end": units(end), "label": sp["label"],
                                "placeholder": self._to_placeholder[sp["text"]]})
        return out

    def scrub_reply(self, text: str) -> str:
        """An assistant message. One a hosted model wrote has the known values put back to their
        placeholders, and the patterns (keys, numbers, addresses) looked for; any other is read like
        everything else."""
        with _found_lock:
            known = _written_by_host.get(_hash(text))
        if known is None:
            return self.scrub(text)
        for start, end, label in known:
            self._placeholder_for(text[start:end], label)
        for original in sorted(self._to_placeholder, key=len, reverse=True):
            if original in text:
                # Whole words, as when they were found: "Al" is not in "Also".
                text = re.sub(r"(?<!\w)" + re.escape(original) + r"(?!\w)", lambda _m, ph=self._to_placeholder[original]: ph, text)
        spans = _regex_spans(text)
        if not spans:
            return text
        for sp in spans:
            self._placeholder_for(sp["text"], sp["label"])
        return _with_stand_ins(text, spans, lambda sp: self._to_placeholder[sp["text"]])

    def rehydrate(self, text: str, before: "Callable[[], str]" = str) -> str:
        """`text` with the real values back in it. `before` gives what came ahead of it, for a
        piece of a stream: a value inside a tool call's JSON is written as JSON writes it."""
        if "§" not in text:          # asked of every piece of a streamed reply
            return text
        # Replace longer placeholders first so §X_10§ isn't clobbered by §X_1§.
        for ph in sorted(self.to_original, key=len, reverse=True):
            if ph not in text:
                continue
            value = self.to_original[ph]
            if _ESCAPED_IN_JSON_RE.search(value):
                pieces = text.split(ph)
                text = pieces[0]
                for piece in pieces[1:]:
                    quoted = _in_a_calls_json(before() + text)
                    text += (json.dumps(value, ensure_ascii=False)[1:-1] if quoted else value) + piece
            else:
                text = text.replace(ph, value)
        # Safety net: strip any complete placeholder we couldn't map (the model
        # echoed or invented it) so a raw §...§ token never reaches the user.
        text = _LEFTOVER_PLACEHOLDER_RE.sub("[redacted]", text)
        return text

    @property
    def mapping(self) -> list[dict]:
        """Ordered, unique [{original, placeholder, label}] — for the UI reveal.
        Stays on-device; it's the user's own data shown back to them."""
        return list(self.events)


# A password a\nb9 put as it is into {"text": "…"} came out with a line break in it, and one with a
# quotation mark broke the call.
_ESCAPED_IN_JSON_RE = re.compile(r'["\\\x00-\x1f]')
_CALL_WITH_JSON_RE = re.compile(r"""<tool\s+name=["'][^"']{1,200}["']\s*>\s*\{""")


def _in_a_calls_json(before: str) -> bool:
    """Whether what comes after `before` is inside the JSON of a tool call. A call can hold code
    in a fence instead, and there a value stands as it is."""
    at = before.rfind("<tool")
    return at >= 0 and before.find("</tool>", at) < 0 and bool(_CALL_WITH_JSON_RE.match(before, at))


class OwnWords:
    """What the model has written so far in the reply it is still working on, as it wrote it.

    Each step of a reply sends the whole of it again, the model's own last message included, and that
    message was read for private details like anyone's. Measured 2026-12-22: a page of 15,600 characters
    a cloud model had just written took 26 s to read before the same model could go on, and what was
    found in it was `--accent`, `1.2fr` and "Assam".

    There is nothing in it to find. The model only ever saw stand-ins, so what it wrote holds stand-ins
    where a detail belongs, and it is handed back exactly so: no detail is looked for, because none was
    taken out of sight. Three things keep that true:
      - only a message whose request went through the Mirror is kept (gateway._emit),
      - it is known by its whole text: one that was changed in any way is read like any other,
      - it lives as long as the one reply. An older one is looked over by `scrub_reply`: read in full
        when a local model wrote it, which sees the person's words as they are.
    """

    def __init__(self) -> None:
        # Whether what was written last came whole from a hosted model that saw stand-ins.
        self.by_host = False
        self.hidden: dict[str, str] = {}      # and what was hidden from it: detail, label
        self._said: dict[bytes, tuple[str, dict[str, tuple[str, str]]]] = {}

    @staticmethod
    def _key(text: str) -> bytes:
        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()

    def keep(self, shown: str, written: str, session: ScrubSession) -> None:
        """`written` is the model's text with its stand-ins, `shown` the same with the details back in it."""
        # The same thing said twice, or it is not kept: a text put together some other way
        # (a stand-in cut in two, say) is not known to be the model's.
        if shown and _DANGLING_PLACEHOLDER_RE.sub("", session.rehydrate(written)) == shown:
            stood_for = {e["placeholder"]: (e["original"], e["label"]) for e in session.mapping
                         if e["placeholder"] in written}
            self._said[self._key(shown)] = (written, stood_for)

    def find(self, text: str) -> "tuple[str, dict[str, tuple[str, str]]] | None":
        return self._said.get(self._key(text))


class StreamRehydrator:
    """Rehydrate placeholders in a streamed token sequence, buffering a trailing
    partial placeholder until the rest of it arrives."""

    def __init__(self, session: ScrubSession) -> None:
        self._s = session
        self._buf = ""
        self._given: list[str] = []

    def _so_far(self) -> str:
        self._given = ["".join(self._given)]
        return self._given[0]

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out = self._s.rehydrate(self._buf, self._so_far)
        m = _PARTIAL_PLACEHOLDER_RE.search(out)
        self._buf = out[m.start():] if m else ""  # hold the possible partial
        out = out[: m.start()] if m else out
        self._given.append(out)
        return out

    def flush(self) -> str:
        out = self._s.rehydrate(self._buf, self._so_far)
        self._buf = ""
        # Drop a dangling partial placeholder left at end-of-stream (rehydrate's
        # full-token sweep won't catch an unterminated one).
        out = _DANGLING_PLACEHOLDER_RE.sub("", out)
        return out
