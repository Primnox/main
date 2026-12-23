"""What it has brought up by itself today, so that it doesn't bring it up again.

Told once that a dog turned three, it said so to "hmm", "good morning", "lol", "bored" and "i hate mondays",
in five chats of one hour. Asked in the prompt not to, it did it as often (20 and 23 of 39 small remarks
instead of 21; DeepSeek V4.1 Flash, 2026-12-23): a model that is shown a fact and has nothing to say says
the fact. The first time that is charming, and it may. After that the fact is not shown for small talk
until the next day. For anything that isn't small talk it is there as always, and so is what keeps
somebody safe.

In memory only, and only which facts: a restart forgets it, and the worst of that is one more "Bruno's
birthday today".
"""
from __future__ import annotations

import re
import threading
import time
from typing import Iterable

QUIET_S = 20 * 3600                    # until the next morning, whenever it was said

_lock = threading.Lock()
_said: "dict[str, float]" = {}         # memory id: when it was brought up unasked

_WORDS = re.compile(r"[^\W_]+(?:'[^\W_]+)?")
_NAMES = re.compile(r"(?<![.!?] )(?<!^)\b[A-Z][^\W\d_]{2,}\b")
# Said on their own, or together, these ask for nothing: hmm, good morning, ok thanks, i hate mondays.
_SMALL = frozenset("""hi hii hiii hey heyy hello helloo yo sup hola namaste namaskaram vanakkam good morning afternoon evening night nite gm gn day
hm hmm hmmm mm mmm mhm uh um oh ah aah wow lol lmao rofl haha hahaha hehe hihi ok okay okey okk k kk kay yes yeah yep yup yea ya no nah nope sure fine right alright cool nice great good
awesome perfect sweet thanks thank thx ty tysm cheers welcome bye goodbye cya see later ttyl nvm nevermind never mind sorry oops test testing bored boring tired sleepy meh ugh same true
exactly indeed what's whats up how are you u r doing going it's its i'm im i am so very too just really a the and is that this today tonight tomorrow again back here there me too you're
hate love like mondays monday tuesday wednesday thursday friday saturday sunday weekend life everything nothing idk dunno whatever anyway anyways well then please pls bro man dude da ra yaar
wrong chat one to tell something interesting funny random surprise know don't dont""".split())
_ASKS = re.compile(r"\b(?:what|which|when|where|why|who|how)\b(?!'?s up\b| are (?:you|u)\b| r (?:you|u)\b| (?:is|'?s) it going\b)", re.I)


def small_talk(text: str) -> bool:
    """Is there nothing in it to answer? An emoji alone, "k", "good morning", "i hate mondays"."""
    text = (text or "").replace("’", "'").strip()
    if len(text) > 60 or _ASKS.search(text):
        return False
    words = [re.sub(r"(.)\1{2,}", r"\1", w.lower()) for w in _WORDS.findall(text)]           # "hiiii"
    return len(words) <= 7 and all(w in _SMALL or len(w) == 1 for w in words)


def _stems(text: str) -> "frozenset[str]":
    from .service import _stems as stems
    return stems(text, drop_stop=True) - _EVERY_MEMORY


# In half of all memories, so no sign of which one was meant.
_EVERY_MEMORY = frozenset("their they the has have is are was live lives work name like want use user day year today since call one new said".split())


def note(said_to_it: str, reply: str, rows: "Iterable[dict]") -> None:
    """It answered small talk. What of these did it bring up?"""
    if not small_talk(said_to_it) or not reply:
        return
    heard, low = _stems(reply), {w.lower().removesuffix("'s") for w in _WORDS.findall(reply.replace("’", "'"))}
    rows, found, names = list(rows), set(), set()
    for r in rows:
        own = {n.lower() for n in _NAMES.findall(r["text"])}
        if own & low or len(_stems(r["text"]) & heard) >= 2:
            found.add(r["id"])
            names |= own & low
    if names:                                      # all it knows of Bruno, not only that he turned three
        found |= {r["id"] for r in rows if names & {n.lower() for n in _NAMES.findall(r["text"])}}
    if found:
        now = time.monotonic()
        with _lock:
            _said.update({i: now for i in found})
            for i in [i for i, at in _said.items() if now - at > QUIET_S]:
                del _said[i]


def not_again(rows: "list[dict]", keep=lambda text: False) -> "list[dict]":
    """The memories that may still come up in small talk today. `keep`: what must always be known."""
    now = time.monotonic()
    with _lock:
        quiet = {i for i, at in _said.items() if now - at <= QUIET_S}
    return [r for r in rows if r["id"] not in quiet or keep(r["text"])] if quiet else rows


def forget() -> None:
    with _lock:
        _said.clear()
