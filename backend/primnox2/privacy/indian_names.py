"""Indian names and towns the name-finding model doesn't know.

The model is English-first. In Telugu, Kannada, Malayalam or Punjabi letters it found none of 60 names
in ordinary sentences, and in Hindi one in eight. So names are known by their spelling:
indian_names.json, which scripts/indian_names.py makes from open data and which leaves out every name
that is an ordinary word as well. पूजा is worship and विकास is progress: such a name is hidden where a
surname follows it, or where "my name is" or a title comes before.

A god, and a surname that means one person to everybody, is hidden only beside another name, and
somebody in the news all the time (विराट कोहली) not at all: a model asked who he is should know who.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

FILE = Path(__file__).with_name("indian_names.json")

_INDIC = r"\u0900-\u0963\u0971-\u09e3\u0a01-\u0d63\u0d7a-\u0d7f\u200c\u200d"
_WORD = re.compile(rf"(?<![\w@#/\\.\-])(?:[A-Z][a-z]{{2,20}}|[A-Z]{{4,20}})(?![\w@])|(?<![{_INDIC}])[{_INDIC}]{{2,30}}")
_SCRIPT = re.compile(rf"[{_INDIC}]")
# Said straight after a name in Hindi, Telugu and Tamil written in Latin letters, and often without a space.
ENDINGS = ("wala", "wali", "garu", "anna", "akka", "bhai", "ukku", "ne", "ko", "ki", "ka", "ke", "se", "di", "ji", "ku", "ni", "nu", "tho", "oda")
# The same in each script, by the block its letters are in. Tamil and Malayalam join them to the name's last letter.
_STUCK = {ord(block) >> 7: tuple(ends.split()) for block, ends in {
    "\u0900": "ने को का की के से ला ची चा चे च्या शी नी ना", "\u0980": "কে র ের দের", "\u0a80": "ને નો ની નું ના એ",
    "\u0b80": "ுக்கு ின் ிடம் ுடன் ை ால் வுக்கு வின் விடம் வை க்கு யிடம் யின் யை",
    "\u0c00": "కి కు కీ తో ని ను నే ది గారు గారి గారికి గారితో", "\u0c80": "ಗೆ ನ ನು ನಿಗೆ ನನ್ನು ಳ ಳು ಳಿಗೆ ರವರು",
    "\u0d00": "ിന്റെ ിനെ ിന് ിനോട് ുടെ യുടെ യെ യ്ക്ക് ക്ക് യോട് നെ ന്റെ"}.items()}
_VIRAMA = {ord(v) >> 7: v for v in "\u094d\u09cd\u0acd\u0bcd\u0c4d\u0ccd\u0d4d"}
_CHILLU = str.maketrans("നരലളണ", "ൻർൽൾൺ")
_TITLE = re.compile(
    rf"(?<![{_INDIC}])(?:श्रीमती|सुश्री|डॉ\.?|शेख|శ్రీమతి|డాక్టర్|డా\.?|திரு\.?|திருமதி|டாக்டர்|ಶ್ರೀಮತಿ|ಡಾ\.?|ശ്രീമതി|ഡോ\.?|শ্রীমতী|ডাঃ|ਸ਼੍ਰੀਮਤੀ|ਡਾ\.?)"
    rf" (?P<who>[{_INDIC}]{{2,25}}(?: [{_INDIC}]{{2,25}})?)")
_HONOURED = re.compile(rf"(?<![{_INDIC}])(?P<who>[{_INDIC}]{{2,25}}) (?:గారు|గారి|గారికి|గారితో|जी|ਜੀ|જી)(?![{_INDIC}])")
# Who is spoken of with respect and not by name: father, mother, sir, teacher, yes.
_NO_NAME = frozenset("""
    माता पिता मम्मी पापा भाई बहन गुरु बाबा दादा दादी नाना नानी चाचा चाची मामा मामी हाँ हां नहीं सर मैडम डॉक्टर मास्टर मंत्री श्री और या ने को का की के
    से में पर है हैं था थी अब तो भी ही वह यह आप हम మీ మా అమ్మ నాన్న సార్ మేడమ్ మేడం డాక్టర్ టీచర్ మామయ్య అత్తయ్య అన్న అక్క తాత గురువు మంత్రి అయ్య మరియు
    ਮਾਤਾ ਪਿਤਾ ਭਾਈ ਗੁਰੂ ਹਾਂ માતા પિતા ભાઈ ગુરુ હા மற்றும் அவர்கள் ಮತ್ತು ಅವರು""".split())


class _Lists(NamedTuple):
    names: frozenset
    towns: frozenset
    words: frozenset            # names that are ordinary words too
    one: frozenset              # gods, and names that mean one person
    not_stuck: frozenset        # words that only look like a name with an ending
    people: frozenset           # full names in the news all the time
    plain: frozenset            # the commonest words of each language, which "Mrs." can't be about


@lru_cache(maxsize=1)
def _lists() -> _Lists:
    try:
        said = json.loads(FILE.read_text(encoding="utf-8"))
        return _Lists(**{k: frozenset(said[k].split("|" if k == "people" else " ")) for k in _Lists._fields})
    except (OSError, ValueError, KeyError):
        return _Lists(*[frozenset()] * 7)       # the model still looks


def stem_of(word: str, names) -> str:
    """సురేష్‌కి, സുരേഷിന്റെ: the name in it, where one word is a name and what is said of it. Else nothing."""
    block = ord(word[0]) >> 7
    for end in _STUCK.get(block, ()):
        if word.endswith(end) and len(stem := word[:-len(end)].rstrip("\u200c\u200d")) >= 3:
            for name in (stem, stem + _VIRAMA.get(block, ""), stem[:-1] + stem[-1].translate(_CHILLU)):
                if name in names:
                    return name
    return ""


def _what(word: str, lists: _Lists) -> tuple[str, str]:
    """(what `word` is on the lists, the name without its ending)."""
    plain = word.title() if word.isascii() and word.isupper() else word
    for kind in ("names", "towns", "one", "words"):
        if plain in getattr(lists, kind):
            return kind, plain
    if word in lists.not_stuck:
        return "", word
    if word.isascii():
        stem = next((word[:-len(e)] for e in ENDINGS if word.endswith(e) and word[:-len(e)] in lists.names), "")
        return ("names", stem) if stem else ("", word)
    for kind in ("names", "one"):
        if stem := stem_of(word, getattr(lists, kind)):
            return kind, stem
    return "", word


def find(text: str) -> list[tuple[int, int, str]]:
    """(start, end, label) of the names and towns in `text` that are on the list."""
    lists = _lists()
    said = [(m.start(), m.end(), *_what(m.group(0), lists)) for m in _WORD.finditer(text)]
    # Words with one space between them, as a full name is written.
    beside = [text[a[1]:b[0]] == " " for a, b in zip(said, said[1:])] + [False]
    famous: set[str] = set()
    for i in range(len(said)):
        for n in (3, 2):
            if all(beside[i:i + n - 1]) and i + n <= len(said) and " ".join(w[3] for w in said[i:i + n]) in lists.people:
                famous |= {w[3] for w in said[i:i + n]}
    names = [kind == "names" and name not in famous for _, _, kind, name in said]
    found: list[tuple[int, int, str]] = []
    for i, (start, end, kind, name) in enumerate(said):
        before_a_name = beside[i] and names[i + 1]
        after_a_name = i > 0 and beside[i - 1] and names[i - 1]
        if names[i] or (kind == "words" and before_a_name) or (kind == "one" and (before_a_name or after_a_name)):
            found.append((start, end, "FIRSTNAME"))
        elif kind == "towns":
            found.append((start, end, "CITY"))
    if _SCRIPT.search(text):
        for pattern in (_TITLE, _HONOURED):
            for m in pattern.finditer(text):
                at = m.start("who")
                for word in m.group("who").split(" "):
                    if word in _NO_NAME or word in lists.plain:
                        break
                    if word not in famous:
                        found.append((at, at + len(word), "FIRSTNAME"))
                    at += len(word) + 1
    return sorted(set(found))
