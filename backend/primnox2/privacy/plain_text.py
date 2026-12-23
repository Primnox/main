"""A text as it reads, for looking things up in: without what can't be seen, and with one
way of writing each letter and digit.

A name pasted from a PDF can hold a soft hyphen, Indic text a joiner, and digits can be
Devanagari or full width. None of that shows, and each hid half a name or a whole phone
number from the Privacy Mirror (docs/PII_REDTEAM.md). `plain` gives the text to search
and, for each of its characters, where that stood in the original.
"""
from __future__ import annotations

import re
import unicodedata

_SPELLED_OUT = re.compile(r"(?<!\w)(?:[^\W\d_] ){3,40}[^\W\d_](?!\w)")


def _as_read(ch: str) -> str:
    kind = unicodedata.category(ch)
    if kind == "Cf" or ch in "\ufe0e\ufe0f\u20e3":       # joiners, soft hyphens, an emoji keycap's frame
        return ""
    if kind == "Zs":
        return " "
    if kind == "Nd":
        return str(unicodedata.digit(ch))
    if "\uff01" <= ch <= "\uff5e" or "\U0001d400" <= ch <= "\U0001d7ff":
        one = unicodedata.normalize("NFKC", ch)
        return one if len(one) == 1 else ch
    return ch


def plain(text: str) -> "tuple[str, list[int]] | None":
    """(text to search, origin of each of its characters), or None when that is the text itself."""
    spelled = [(m.start(), m.end()) for m in _SPELLED_OUT.finditer(text)]
    if text.isascii() and not spelled:
        return None
    out: list[str] = []
    origin: list[int] = []
    skip = {i for s, e in spelled for i in range(s, e) if text[i] == " "}   # M e g h a n a
    changed = bool(skip)
    for i, ch in enumerate(text):
        seen = "" if i in skip else ch if ch < "\x80" else _as_read(ch)
        changed = changed or seen != ch
        if seen:
            out.append(seen)
            origin.append(i)
    return ("".join(out), origin) if changed else None


def in_original(text: str, origin: list[int], start: int, end: int) -> tuple[int, int]:
    """Where start:end of the plain text stood in `text`, with the unseen marks that follow it."""
    s, e = origin[start], origin[end - 1] + 1
    while e < len(text) and text[e] >= "\x80" and not _as_read(text[e]):
        e += 1
    return s, e
