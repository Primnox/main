"""Indian names and towns the name-finding model doesn't know.

The model is English-first. Of eighteen names and towns written in Indian scripts nine went out, and
"Hemalatha nu kelunga" and "Rohitse bol do" with them (docs/PII_REDTEAM.md). So those it is sure to
miss are known by their spelling: indian_names.json, which scripts/indian_names.py makes from Faker's
lists (MIT, (c) 2012 Daniele Faraglia) and which leaves out every name that is an ordinary word as
well. पूजा is worship and विकास is progress: such a name is hidden where a surname follows it, or
where "my name is" or a title comes before.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("indian_names.json")

_INDIC = r"\u0900-\u0963\u0971-\u09e3\u0a01-\u0d63\u0d7a-\u0d7f\u200c\u200d"
_WORD = re.compile(rf"(?<![\w@#/\\.\-])(?:[A-Z][a-z]{{2,20}}|[A-Z]{{4,20}})(?![\w@])|(?<![{_INDIC}])[{_INDIC}]{{2,30}}")
_SCRIPT = re.compile(rf"[{_INDIC}]")
# Said straight after a name in Hindi, Telugu and Tamil written in Latin letters, and often without a space.
ENDINGS = ("wala", "wali", "garu", "anna", "akka", "bhai", "ukku", "ne", "ko", "ki", "ka", "ke", "se", "di", "ji", "ku", "ni", "nu", "tho", "oda")
_TITLE = re.compile(
    rf"(?<![{_INDIC}])(?:श्रीमती|सुश्री|डॉ\.?|शेख|శ్రీమతి|డాక్టర్|డా\.?|திரு\.?|திருமதி|டாக்டர்|ಶ್ರೀಮತಿ|ಡಾ\.?|ശ്രീമതി|ഡോ\.?|শ্রীমতী|ডাঃ|ਸ਼੍ਰੀਮਤੀ|ਡਾ\.?)"
    rf" (?P<who>[{_INDIC}]{{2,25}}(?: [{_INDIC}]{{2,25}})?)")
_HONOURED = re.compile(rf"(?<![{_INDIC}])(?P<who>[{_INDIC}]{{2,25}}) (?:గారు|గారి|గారికి|గారితో|जी|ਜੀ|જી)(?![{_INDIC}])")
# Who is spoken of with respect and not by name: father, mother, sir, teacher, yes.
_NO_NAME = frozenset("""
    माता पिता मम्मी पापा भाई बहन गुरु बाबा दादा दादी नाना नानी चाचा चाची मामा मामी हाँ हां नहीं सर मैडम डॉक्टर मास्टर मंत्री श्री और या ने को का की के
    से में पर है हैं था थी अब तो भी ही वह यह आप हम మీ మా అమ్మ నాన్న సార్ మేడమ్ మేడం డాక్టర్ టీచర్ మామయ్య అత్తయ్య అన్న అక్క తాత గురువు మంత్రి అయ్య మరియు
    ਮਾਤਾ ਪਿਤਾ ਭਾਈ ਗੁਰੂ ਹਾਂ માતા પિતા ભાઈ ગુરુ હા மற்றும் அவர்கள் ಮತ್ತು ಅವರು""".split())


@lru_cache(maxsize=1)
def _lists() -> tuple[frozenset, ...]:
    try:
        said = json.loads(FILE.read_text(encoding="utf-8"))
        return tuple(frozenset(said[k]) for k in ("names", "towns", "words", "not_stuck"))
    except (OSError, ValueError, KeyError):
        return (frozenset(),) * 4       # the model still looks


def find(text: str) -> list[tuple[int, int, str]]:
    """(start, end, label) of the names and towns in `text` that are on the list."""
    names, towns, words, not_stuck = _lists()
    found: list[tuple[int, int, str]] = []
    before: tuple[int, int, str] | None = None
    for m in _WORD.finditer(text):
        word = m.group(0)
        plain = word.title() if word.isascii() and word.isupper() else word
        if plain in names:
            found.append((m.start(), m.end(), "FIRSTNAME"))
            if before and before[2] in words and text[before[1]:m.start()] == " ":
                found.append((before[0], before[1], "FIRSTNAME"))
        elif plain in towns:
            found.append((m.start(), m.end(), "CITY"))
        elif word.isascii() and word not in not_stuck and any(word.endswith(e) and word[:-len(e)] in names for e in ENDINGS):
            found.append((m.start(), m.end(), "FIRSTNAME"))
        before = (m.start(), m.end(), word)
    if _SCRIPT.search(text):
        for pattern in (_TITLE, _HONOURED):
            for m in pattern.finditer(text):
                at = m.start("who")
                for word in m.group("who").split(" "):
                    if word in _NO_NAME:
                        break
                    found.append((at, at + len(word), "FIRSTNAME"))
                    at += len(word) + 1
    return found
