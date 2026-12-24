"""How people type: without capitals and commas, with typos, in five short messages, and now and then with care."""
from __future__ import annotations

import random
import re

_SHORT = [(r"\byou\b", "u"), (r"\byour\b", "ur"), (r"\bbecause\b", "bc"), (r"\bpeople\b", "ppl"), (r"\bplease\b", "pls"), (r"\bgoing to\b", "gonna"), (r"\bwant to\b", "wanna"), (r"\bi don't know\b", "idk"), (r"\bright now\b", "rn"),
          (r"\bmessage\b", "msg"), (r"\btonight\b", "tonite"), (r"\bthanks\b", "thx"), (r"\bwith\b", "w"), (r"\bto be honest\b", "tbh"), (r"\band\b", "n"), (r"\bsomething\b", "smth"), (r"\bmy\b", "ma")]
_MOODS = {"sad": ["", "", "", " 😭", " 💔", "...", " :("], "glad": ["", "!", "!!!", " 🎉", " 😍", " 🥳", " yayyy"], "angry": ["", "!!", " 😤", " wtf", " ffs"], "calm": ["", "", " :)"], "": ["", "", "", " lol", " haha", " 🙈"]}
_BEFORE = {"sad": ["", "", "", "hey. ", "so... ", "i don't know who to tell. ", "ok so "], "glad": ["", "", "OMG ", "guess what. ", "heyyy ", "btw "], "angry": ["", "", "ugh. ", "seriously. ", "can you believe it. "], "calm": ["", "", "btw ", "so "],
           "": ["", "", "", "btw ", "so ", "hey ", "ok ", "also "]}


def _typo(word: str, r: random.Random) -> str:
    i = r.randrange(1, len(word) - 1)
    return r.choice([word[:i] + word[i + 1:], word[:i] + word[i + 1] + word[i] + word[i + 2:], word[:i] + word[i] + word[i:]])


def template(text: str, mood: str, r: random.Random) -> str:
    """The changes that must not touch a name or a day, so they come before those are filled in."""
    kind = r.random()
    if kind < 0.18:                             # in a hurry
        for what, short in r.sample(_SHORT, 5):
            text = re.sub(what, short, text, flags=re.I)
    if 0.12 < kind < 0.30:                      # typos, in the longer plain words
        words = re.split(r"(\{\w+\}|(?:(?!\{\w)\W)+)", text)
        long = [i for i, w in enumerate(words) if re.fullmatch(r"[a-z]{5,}", w or "")]
        for i in r.sample(long, min(len(long), r.randint(1, 2))):
            words[i] = _typo(words[i], r)
        text = "".join(words)
    if r.random() < 0.22:
        text = re.sub(r"(?<=\w)'(?=\w)", "", text)
    if kind < 0.75:
        text = r.choice(_BEFORE.get(mood, [""])) + text
        end = r.choice(_MOODS.get(mood, [""]))
        if end and not text.endswith(("]]", "?")):
            text = text.rstrip(".!") + end
    return text


def finished(text: str, mood: str, r: random.Random) -> str:
    """The changes to the whole of it, names too."""
    kind = r.random()
    if kind < 0.42:
        return text.lower()
    if kind < 0.45 and mood in ("glad", "angry"):
        return text.upper()
    if kind > 0.86:                             # somebody who writes with care
        text = re.sub(r"\bi\b(?!\.)", "I", text)
        text = re.sub(r"(^|(?<=[.!?] )|(?<=\n))(\[\[)?([a-z])", lambda m: (m[1] or "") + (m[2] or "") + m[3].upper(), text)
        return text if text.endswith((".", "!", "?", "]]")) or text[-1:] > "\u2000" else text + "."
    return text


def messages(text: str, r: random.Random) -> "list[str]":
    """One message, or one thought at a time. What says it ([[...]]) stays whole."""
    if r.random() > 0.13 or "\n" in text:
        return [text]
    parts = [p for p in re.split(r"(?<=[.!?]) (?![^\[]*\]\])", text) if p.strip()]
    return parts if 1 < len(parts) <= 5 else [text]
