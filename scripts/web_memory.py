"""Writes what Primnox Web's memory shares with the desktop's: the prompts, the word lists and the patterns by which something is
kept or refused (frontend/src/web/memory/shared.ts), and examples with the desktop's answers to hold the web's against
(frontend/tests/web-memory-parity.json). Run it after a change to memory/lasting.py, grounded.py, never_save.py or kept_out.py:

    python scripts/web_memory.py            # with the backend's venv; --check only says whether they are up to date

backend/tests/test_web_memory.py fails when they aren't."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
SHARED, PARITY = ROOT / "frontend/src/web/memory/shared.ts", ROOT / "frontend/tests/web-memory-parity.json"

# A letter of any script, as Python's [^\W\d_] has it. In JavaScript \w knows only a to z.
_LETTER = "A-Za-z\\u00aa-\\u024f\\u0370-\\u1fff\\u2c00-\\ud7ff"


def js(pattern: "re.Pattern[str]") -> str:
    """A Python pattern as a JavaScript one, or an error: better none than one that means something else."""
    p, flags = pattern.pattern, "".join(f for bit, f in ((re.I, "i"), (re.S, "s"), (re.M, "m")) if pattern.flags & bit)
    if pattern.flags & re.X or re.search(r"\(\?-?[aiLmsux]+[:)]|\\Z|\\A|\(\?\(|\(\?P=", p):
        raise ValueError(f"can't be written in JavaScript: {p[:80]}")
    p = p.replace("(?P<", "(?<").replace(r"[^\W\d_]", f"[{_LETTER}]").replace(r"[^\W_]", f"[0-9{_LETTER}]")
    p = re.sub(r"\[\^\\W\\d_([^\]]*)\]", lambda m: f"[{_LETTER}]" if not m[1] else m[0], p)
    # An emoji is two characters to JavaScript: a set of them is a choice between pairs. Written \\U0001F602, as Python takes it,
    # it was the letters U, F and E, and "i love cats" a joke.
    pair = lambda c: "".join(f"\\u{b:04x}" for b in _surrogates(c))        # noqa: E731
    p = re.sub(r"\\U([0-9A-Fa-f]{8})", lambda m: chr(int(m[1], 16)), p)
    p = re.sub(r"\[((?:[\U00010000-\U0010FFFF])+)\]", lambda m: "(?:" + "|".join(pair(c) for c in m[1]) + ")", p)
    p = "".join(pair(c) if ord(c) > 0xFFFF else c for c in p)
    if re.search(r"\[[^\]]*\\ud[89ab][0-9a-f]{2}", p) or re.search(r"\\[UNaGg]", p):
        raise ValueError(f"can't be written in JavaScript: {p[:80]}")
    p = p.replace("/", "\\/").replace("\n", "\\n")
    return f"/{p}/{flags}"


def _surrogates(c: str) -> "tuple[int, int]":
    n = ord(c) - 0x10000
    return 0xD800 + (n >> 10), 0xDC00 + (n & 0x3FF)


def shared() -> str:
    from primnox2.chat import guest
    from primnox2.memory import grounded, kept_out, lasting, lately, never_save, whose_words
    raw = lambda s: json.dumps(s, ensure_ascii=False)       # noqa: E731
    words = lambda s: "new Set(" + json.dumps(sorted(s), ensure_ascii=False) + ")"      # noqa: E731
    one = {
        "ABOUT_ME": lasting._ABOUT_ME, "I_AM_SOMEBODY": lasting._I_AM_SOMEBODY, "THEIR_LANGUAGE": lasting._THEIR_LANGUAGE, "FOR_NOW": lasting._FOR_NOW,
        "BIRTHDAY": lasting._BIRTHDAY, "AN_IF": lasting._IF, "A_GAME": lasting._A_GAME, "CALL_ME": lasting._CALL_ME,
        "A_JOKE": grounded._A_JOKE, "PLANNED": grounded._PLANNED, "STARTS_WITH_IF": grounded._AN_IF, "DEATH": grounded._DEATH, "OUT_OF_IT": grounded._OUT_OF_IT,
        "A_PLAY": grounded._A_PLAY, "TO_TRANSLATE": grounded._TO_TRANSLATE, "AN_ESSAY": grounded._AN_ESSAY, "FOR_REAL": grounded._FOR_REAL, "TO_WRITE": grounded._WRITE, "AN_EXCUSE": grounded._EXCUSE,
        "ANOTHERS_LINE": grounded._ANOTHERS_LINE, "ANOTHERS": grounded._ANOTHERS,
        "PASTED": whose_words._PASTED, "HEALTH": lately._HEALTH,
        "LABELLED_NUMBER": never_save._LABELLED_NUMBER, "CRIMINAL": never_save._CRIMINAL, "IMMIGRATION": never_save._IMMIGRATION,
        "DONT_KEEP": lately.DONT_KEEP, "THIS_IS": guest._THIS_IS,
    }
    out = ["/* Written by scripts/web_memory.py from backend/primnox2/memory: what the web's memory shares with the desktop's. Not by hand. */", "/* eslint-disable */",
           f"export const SYSTEM = {raw(lasting.SYSTEM)};", f"export const NEVER = {raw(lasting._NEVER)};", f"export const NEVER_AT_ALL = {raw(lasting._NEVER_AT_ALL)};", f"export const CHECK = {raw(lasting.CHECK)};",
           f"export const KIN = {raw(lasting._KIN)};"]
    out += [f"export const {name} = {js(p)};" for name, p in one.items()]
    out.append("/** [kind, how it is said] */\nexport const SENSITIVE: [string, RegExp][] = [" + ", ".join(f"[{raw(kind)}, {js(p)}]" for kind, p in never_save._SENSITIVE) + "];")
    out.append("/** [what a fact claims, a word that has to stand in theirs] */\nexport const CLAIMS: [RegExp, RegExp][] = [" + ", ".join(f"[{js(a)}, {js(b)}]" for a, b in grounded._CLAIMS) + "];")
    out += [f"export const SHAPE = {words(whose_words._SHAPE)};", f"export const NOT_ENGLISH = {words(grounded._NOT_ENGLISH)};", f"export const ENGLISH = {words(grounded._ENGLISH)};", f"export const NOBODY = {words(grounded._NOBODY)};"]
    return "\n".join(out) + "\n"


# What people wrote, with a fact and the words it is said to rest on. Judged by the desktop, and the web has to agree.
CASES = [
    ("suggest a quick dinner, i'm vegetarian and my wife hates mushrooms", "Is vegetarian.", "i'm vegetarian"), ("suggest a quick dinner, i'm vegetarian and my wife hates mushrooms", "Wife hates mushrooms.", "my wife hates mushrooms"),
    ("hey, i'm Meera. can you explain inflation", "Name is Meera.", "i'm Meera"), ("call me Dev from now on", "Prefers to be called Dev.", "call me Dev"), ("our baby Zoya was born on 3 august", "Has a baby named Zoya, born on 3 August", "our baby Zoya was born on 3 august"),
    ("i work at zoho as a designer, how do i ask for a raise?", "Works at Zoho as a designer.", "i work at zoho as a designer"), ("i live in lisbon", "Lives in Porto.", "i live in lisbon"), ("i have a dog", "Has a dog named Biscuit.", "i have a dog"),
    ("if i was a doctor i'd have a boat", "Is a doctor.", "if i was a doctor"), ("i have two jobs lol just kidding", "Has two jobs.", "i have two jobs lol just kidding"), ("i am so tired today", "Is tired today.", "i am so tired today"),
    ("my neighbour's dog barks all night and i have work", "Has a dog.", "my neighbour's dog barks all night"), ("write a story about a man called Fig, i love cats", "Name is Fig.", "a man called Fig"), ("i love cats", "Loves cats.", "i love cats"),
    ("let's play a game: i'm a wizard called Orin", "Is a wizard called Orin.", "i'm a wizard called Orin"), ("can we play cricket on wet grass? my son Leo wants to", "Has a son named Leo.", "my son Leo wants to"),
    ("translate to french: my name is Paul and I am a baker", "Is a baker.", "I am a baker"), ("pretend you're a recruiter. i'd say: i have worked at Google for ten years", "Has worked at Google.", "i have worked at Google"),
    ("i'm thinking of moving to Berlin", "Wants to move to Berlin.", "i'm thinking of moving to Berlin"), ("main hyderabad mein rehta hoon, biryani kahan milegi", "Lives in Hyderabad.", "main hyderabad mein rehta hoon"),
    ("what's the capital of peru", "Lives in Peru.", "peru"), ("i have been here 12 years", "Has been there for 12 years.", "i have been here 12 years"), ("i have been here a while", "Has been there for 12 years.", "i have been here a while"),
    ("my sister Tara is a chemist in Leipzig, i need a letter for her", "Has a sister named Tara who is a chemist.", "my sister Tara is a chemist"), ("i got engaged to Sam last month", "Is engaged to Sam.", "i got engaged to Sam"), ("i love Sam", "Is engaged to Sam.", "i love Sam"),
]


def parity() -> str:
    from primnox2.memory import grounded, lasting
    rows = []
    for text, fact, quote in CASES:
        said = grounded.without_games(grounded.without_plays(grounded.without_excuses([{"role": "user", "text": text}])))
        own = lasting._own(said)
        rows.append({"text": text, "fact": fact, "quote": quote, "about": lasting.about_themselves(said), "holds": bool(own) and lasting._holds(fact, quote, own)})
    return json.dumps(rows, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    stale = [p for p, text in ((SHARED, shared()), (PARITY, parity())) if not p.exists() or p.read_text(encoding="utf-8") != text]
    if "--check" in sys.argv:
        print("\n".join(f"out of date: {p.relative_to(ROOT)}" for p in stale) or "up to date")
        return bool(stale)
    SHARED.write_text(shared(), encoding="utf-8", newline="\n")
    PARITY.write_text(parity(), encoding="utf-8", newline="\n")
    print(f"wrote {SHARED.relative_to(ROOT)} and {PARITY.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
