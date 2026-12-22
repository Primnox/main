"""What was typed into a search box, as the things to look for.

`zebra invoice` finds both words, in any order and anywhere in the same chat or file; `"zebra invoice"`
finds exactly that. The box used to look for the whole line as typed, so "invoice zebra" missed the chat
about the zebra invoice. frontend/src/lib/searchWords.ts is the same for what is matched in the window.

There is no index behind this, on purpose. Measured 2026-12-22 on 40,000 messages (59 MB): a look
through all of them is 20 to 60 ms, 130 to 200 ms encrypted. An FTS5 trigram index answers in under a
millisecond, for a database a fifth larger and about a millisecond more on every message saved.
"""
from __future__ import annotations

import re

MOST = 8
_TERM = re.compile(r'"([^"]+)"|(\S+)')


def terms(q: str) -> list[str]:
    """Lowercase, each once. A quote still being typed is a word like any other."""
    out: list[str] = []
    for m in _TERM.finditer((q or "").replace("\u201c", '"').replace("\u201d", '"')):
        term = " ".join((m[1] or m[2].replace('"', "")).lower().split())
        if term and term not in out:
            out.append(term)
    return out[:MOST]


def phrase(q: str) -> str:
    """The line as typed: what has these words in this order comes first."""
    return " ".join((q or "").replace("\u201c", " ").replace("\u201d", " ").replace('"', " ").lower().split())


def says(column: str, term: str, over_lines: bool = True) -> str:
    """SQL for "`column` has `term`", to be given like(term). Two things LIKE misses, looked after only
    where they can matter since each costs: a phrase broken over a line, as text from a PDF is, and
    capitals outside English (it takes Ö and ö for different letters)."""
    if over_lines and " " in term:
        column = f"REPLACE(REPLACE({column}, char(13), ''), char(10), ' ')"
    if not term.isascii():
        column = f"primnox_lower({column})"
    return f"{column} LIKE ? ESCAPE '\\'"


def like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def has_all(text: str, wanted: list[str]) -> bool:
    low = " ".join((text or "").lower().split())
    return all(t in low for t in wanted)


def best_line(texts: list[str], q: str) -> tuple[str, str]:
    """(the text to show a piece of, what to centre it on): the whole phrase if any has it, else the longest word."""
    whole, wanted = phrase(q), sorted(terms(q), key=len, reverse=True)
    for needle in [whole, *wanted]:
        for t in texts:
            if needle and needle in " ".join(t.lower().split()):
                return t, needle
    return "", ""
