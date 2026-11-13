"""The languages Primnox listens for: India's 22 scheduled languages and English.

Who can do what is a fact about each engine, kept here in one table so the
router, the status endpoint and the UI's language picker cannot disagree:

  whisper   Whisper can name it AND transcribe it (14 of the 22, plus English).
  sravaani  SraVaani 1.0 transcribes it (20 of the 22: not Urdu or Kashmiri).

Eight scheduled languages are outside Whisper entirely (Odia, Bodo, Dogri,
Konkani, Kashmiri, Maithili, Manipuri, Santali): without SraVaani they can be
chosen by hand but not recognised, and the result says so instead of handing
the chat Whisper's guess in some other language.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str          # ISO 639-1 where one exists, else 639-3
    name: str
    native: str
    whisper: bool
    sravaani: bool


LANGUAGES: tuple[Language, ...] = (
    Language("en", "English", "English", True, True),
    Language("as", "Assamese", "অসমীয়া", True, True),
    Language("bn", "Bengali", "বাংলা", True, True),
    Language("brx", "Bodo", "बड़ो", False, True),
    Language("doi", "Dogri", "डोगरी", False, True),
    Language("gu", "Gujarati", "ગુજરાતી", True, True),
    Language("hi", "Hindi", "हिन्दी", True, True),
    Language("kn", "Kannada", "ಕನ್ನಡ", True, True),
    Language("ks", "Kashmiri", "کٲشُر", False, False),
    Language("kok", "Konkani", "कोंकणी", False, True),
    Language("mai", "Maithili", "मैथिली", False, True),
    Language("ml", "Malayalam", "മലയാളം", True, True),
    Language("mni", "Manipuri", "মৈতৈলোন্", False, True),
    Language("mr", "Marathi", "मराठी", True, True),
    Language("ne", "Nepali", "नेपाली", True, True),
    Language("or", "Odia", "ଓଡ଼ିଆ", False, True),
    Language("pa", "Punjabi", "ਪੰਜਾਬੀ", True, True),
    Language("sa", "Sanskrit", "संस्कृतम्", True, True),
    Language("sat", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", False, True),
    Language("sd", "Sindhi", "سنڌي", True, True),
    Language("ta", "Tamil", "தமிழ்", True, True),
    Language("te", "Telugu", "తెలుగు", True, True),
    Language("ur", "Urdu", "اردو", True, False),
)
BY_CODE = {lang.code: lang for lang in LANGUAGES}
WHISPER_CODES = frozenset(lang.code for lang in LANGUAGES if lang.whisper)


def get(code: str | None) -> Language | None:
    return BY_CODE.get((code or "").strip().lower())


# Unicode blocks of the scripts these languages are written in, for telling
# which language a transcript is in when the engine does not say (SraVaani
# writes each language in its own script).
SCRIPTS = (
    ("or", 0x0B00, 0x0B7F), ("gu", 0x0A80, 0x0AFF), ("pa", 0x0A00, 0x0A7F), ("ta", 0x0B80, 0x0BFF),
    ("te", 0x0C00, 0x0C7F), ("kn", 0x0C80, 0x0CFF), ("ml", 0x0D00, 0x0D7F), ("sat", 0x1C50, 0x1C7F),
    ("mni", 0xABC0, 0xABFF), ("bn", 0x0980, 0x09FF), ("hi", 0x0900, 0x097F), ("ur", 0x0600, 0x06FF),
)


def script_of(text: str) -> str | None:
    """The dominant Indic or Arabic script in `text`, named by its most common
    language (Bengali script → "bn", Devanagari → "hi"), or None for Latin or empty."""
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        for code, lo, hi in SCRIPTS:
            if lo <= o <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    return max(counts, key=counts.get) if counts else None


def indic_share(text: str) -> float:
    """Share of letters in `text` that are in an Indic or Arabic script."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for ch in letters if script_of(ch) is not None) / len(letters)
