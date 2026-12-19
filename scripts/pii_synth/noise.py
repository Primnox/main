"""Noise that keeps every span's offsets exact.

A row is a list of segments, (text, label) with label None for plain text.
Every change here rewrites one segment's text, and offsets are computed only
when the segments are joined (build.join), so a typo or a zero-width space
inside a name moves the span with it instead of breaking it.

The red team (scripts/pii_redteam.py) measured each of these shapes leaking:
lowercase names, zero-width and bidi characters inside a value, names glued to
a postposition (Rahulko), digits spelled out, digits in other scripts. The
noise teaches the shapes, never the red team's values: build.py drops any row
that uses one.
"""
from __future__ import annotations

import random

Seg = tuple[str, "str | None"]

INVISIBLE = ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"]
SPACES = ["\u00a0", "\u202f", "\u2009"]
# Postpositions and case suffixes that get written glued to a name or place.
GLUE = {
    "hi-Latn": ["ko", "ka", "ki", "ke", "se", "ne", "me", "ji", "bhai", "wala", "di", "bhaiya", "sahab", "par", "tak"],
    "te-Latn": ["ki", "ni", "lo", "garu", "tho", "ku", "di", "ne", "anna", "akka", "ra", "gaaru", "nunchi"],
    "ta-Latn": ["ku", "la", "kitta", "oda", "ya", "um", "sir", "ukku", "anna", "akka", "kooda", "ta"],
    "bn-Latn": ["ke", "er", "r", "da", "di", "babu"],
    "en-IN": ["ji", "bhai"],
}
NAMEISH = {"FIRSTNAME", "LASTNAME", "MIDDLENAME", "CITY", "STATE", "STREET"}


def _typo(word: str, rng: random.Random) -> str:
    if len(word) < 4 or not word.isalpha():
        return word
    i = rng.randrange(1, len(word) - 1)
    op = rng.random()
    if op < 0.33:
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if op < 0.66:
        return word[:i] + word[i + 1:]
    return word[:i] + word[i] + word[i:]


def _typos(text: str, rng: random.Random, p: float) -> str:
    return " ".join(_typo(w, rng) if rng.random() < p else w for w in text.split(" "))


def _insert_invisible(value: str, rng: random.Random) -> str:
    if len(value) < 3:
        return value
    i = rng.randrange(1, len(value))
    return value[:i] + rng.choice(INVISIBLE) + value[i:]


def apply(segs: list[Seg], lang: str, rng: random.Random) -> tuple[list[Seg], list[str]]:
    """Returns the noised segments and the names of what was applied."""
    out = [list(s) for s in segs]
    done: list[str] = []
    r = rng.random

    # Whole-text case: chat is often all lowercase, sometimes shouted.
    if r() < 0.22:
        for s in out:
            s[0] = s[0].lower()
        done.append("lower")
    elif r() < 0.08:
        # Shouted: r1 leaked "ALL CAPS NAME CALLED…" shapes the base model caught.
        for s in out:
            s[0] = s[0].upper()
        done.append("upper")
    else:
        # Only the values lowercase: "call rahul on ...", the commonest leak shape.
        if r() < 0.25:
            for s in out:
                if s[1] in NAMEISH:
                    s[0] = s[0].lower()
            done.append("lower_values")

    if r() < 0.04:   # sarcastic case on the whole text: "pLs AsK rAvI"
        k = rng.randint(0, 1)
        for s in out:
            s[0] = "".join(c.upper() if (i + k) % 2 == 0 else c.lower() for i, c in enumerate(s[0]))
        done.append("alt_case")
    if r() < 0.20:
        for s in out:
            if s[1] is None:
                s[0] = _typos(s[0], rng, 0.08)
        done.append("typos")
    if r() < 0.06:   # a misspelt name is still the person's name
        for s in out:
            if s[1] in ("FIRSTNAME", "LASTNAME") and r() < 0.5:
                s[0] = _typo(s[0], rng)
        done.append("name_typo")
    if r() < 0.10:
        for s in out:
            if s[1] is None:
                s[0] = s[0].rstrip(".!?।")
                s[0] = s[0].replace(",", "")
        done.append("no_punct")
    if r() < 0.05:
        labelled = [s for s in out if s[1]]
        if labelled:
            s = rng.choice(labelled)
            s[0] = _insert_invisible(s[0], rng)
            done.append("invisible_in_value")
    if r() < 0.05:
        for s in out:
            if s[1] is None and " " in s[0]:
                s[0] = s[0].replace(" ", rng.choice(SPACES), 1)
        done.append("odd_space")
    if r() < 0.03:
        out.insert(0, [rng.choice(INVISIBLE), None])
        done.append("leading_invisible")

    # Glue a postposition onto a name or place: "Srikanth ki" -> "Srikanthki".
    if lang in GLUE and r() < 0.45:
        for i, s in enumerate(out[:-1]):
            if s[1] in NAMEISH and out[i + 1][1] is None:
                nxt = out[i + 1][0]
                for g in GLUE[lang]:
                    if nxt.lower().startswith(" " + g) and (len(nxt) == len(g) + 1 or not nxt[len(g) + 1].isalpha()):
                        out[i + 1][0] = nxt[1:]
                        done.append("glued")
                        break
        if "glued" not in done and r() < 0.45:
            # No postposition after the name: append one to the plain text.
            for i, s in enumerate(out[:-1]):
                if s[1] == "FIRSTNAME" and out[i + 1][1] is None and out[i + 1][0].startswith(" "):
                    out[i + 1][0] = rng.choice(GLUE[lang]) + out[i + 1][0]
                    done.append("glued_added")
                    break
    return [(t, l) for t, l in out], done
