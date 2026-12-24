"""How a scene is written down, and one life made of it.

A scene is one thing that can happen (or only seems to): what was known before, the ways people say it, and what has to be
written down then. In its texts:

  {P} {Q}      a person of the scene, and another          {N} {pet}     an animal and what it is
  {rel}        who they are ("sister", "mother")           {mom}         what one calls them in a chat ("mum", "my sis")
  {who} {Who}  "sister Tanvi", or "sister" where the name was never said and isn't known
  {he} {him} {his} {He}                                    {when}        the day as it is said ("this friday")
  {day} {Day}  the same day as it is written ("5 March", and always with the year)
  [[...]]      the words that say it, where a message has others beside them

Facts that are known: "-" is ended by it, "x" is over and needs no word, "=" stays, "?" before it: only sometimes known."""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import pools as P

SCENES: "list[Scene]" = []


@dataclass
class Scene:
    name: str
    say: list                                   # (words, note[, {"n": day}]) or, where nothing is written down, just the words
    who: str = ""
    known: list = field(default_factory=list)
    notes: list = field(default_factory=list)   # there already: (text, days ago, "replace" | "over" | "stay")
    n: "tuple[int, int] | int | None" = None    # the day it is about: days from today, negative is past
    n2: "tuple[int, int] | None" = None         # a second day: {when2} {day2} {Day2}
    now: "str | list | None" = None
    really: str = ""
    traps: list = field(default_factory=list)   # (a line that misreads it, what it really is)
    tender: bool = False
    mood: str = ""                              # sad, glad, angry, calm
    about: str = ""                             # kinds of OTHER_FACTS it touches, which are left out then
    veil: bool = False                          # nobody's to write down, unless sensitive topics are allowed
    safety: "str | None" = None
    dated: bool = True                          # its note has a day
    hour: "tuple[int, int] | None" = None
    weight: float = 1.0
    reply: "list | None" = None                 # what the assistant said to it
    quiet: bool = False                         # nothing happened (nothing.py)


def scene(name: str, **k) -> None:
    SCENES.append(Scene(name, **k))


# ── who it is about ──────────────────────────────────────────────────────────
_CALLED = {
    "mother": ["my mom", "my mum", "mom", "mum", "my mother", "amma", "my mother"], "father": ["my dad", "dad", "my father", "papa", "my dad"],
    "grandmother": ["my grandma", "grandma", "my nani", "my grandmother", "my granny"], "grandfather": ["my grandpa", "grandpa", "my grandfather", "my nana", "my granddad"],
    "sister": ["my sister", "my sis", "my little sister", "my older sister"], "brother": ["my brother", "my bro", "my younger brother", "my elder brother"],
    "son": ["my son", "my boy", "our son"], "daughter": ["my daughter", "our daughter", "my girl"],
    "uncle": ["my uncle"], "aunt": ["my aunt", "my auntie"], "cousin": ["my cousin"], "friend": ["my friend", "my best friend", "a close friend of mine"],
    "boss": ["my boss", "my manager"], "colleague": ["my colleague", "a colleague", "my teammate"], "roommate": ["my roommate", "my flatmate"], "neighbour": ["my neighbour", "the neighbour"],
    "girlfriend": ["my girlfriend", "my gf"], "boyfriend": ["my boyfriend", "my bf"], "wife": ["my wife"], "husband": ["my husband"], "partner": ["my partner"],
    "fiancé": ["my fiancé", "my fiance"], "fiancée": ["my fiancée", "my fiancee"], "teacher": ["my teacher"], "landlord": ["my landlord", "the landlord"],
}
_FEMALE = {"mother", "grandmother", "sister", "daughter", "aunt", "girlfriend", "wife", "fiancée"}
_MALE = {"father", "grandfather", "brother", "son", "uncle", "boyfriend", "husband", "fiancé"}
KINDS = {
    "parent": ["mother", "father"], "grand": ["grandmother", "grandfather"], "sibling": ["sister", "brother"], "child": ["son", "daughter"],
    "dating": ["girlfriend", "boyfriend", "girlfriend", "boyfriend", "partner"], "married": ["wife", "husband"], "betrothed": ["fiancé", "fiancée"],
    "couple": ["girlfriend", "boyfriend", "wife", "husband", "partner", "girlfriend", "boyfriend"], "friend": ["friend"], "boss": ["boss"], "colleague": ["colleague"],
    "relative": ["uncle", "aunt", "cousin"], "family": ["mother", "father", "grandmother", "grandfather", "uncle", "aunt", "sister", "brother"],
    "roommate": ["roommate"], "neighbour": ["neighbour"], "teacher": ["teacher"], "landlord": ["landlord"], "other": ["friend", "colleague", "neighbour", "cousin", "roommate", "boss"],
}


def _person(r: random.Random, kind: str, taken: set) -> dict:
    rel = r.choice(KINDS[kind])
    woman = rel in _FEMALE or rel not in _MALE and r.random() < 0.5
    pool = [n for n in (P.WOMEN if woman else P.MEN) if n not in taken]
    if r.random() < 0.08:
        pool = [n for n in P.EITHER if n not in taken]
    name = r.choice(pool)
    taken.add(name)
    return {"P": name, "rel": rel, "Rel": rel[0].upper() + rel[1:], "mom": r.choice(_CALLED[rel]), **(
        {"he": "she", "him": "her", "his": "her", "He": "She", "His": "Her"} if woman else {"he": "he", "him": "him", "his": "his", "He": "He", "His": "His"})}


def _fill(text: str, c: dict) -> str:
    """The slots, but for {who}: whether there is a name to say is known only when all the rest is written."""
    return re.sub(r"\{([A-Za-z]\w*)\}", lambda m: str(c[m[1]]) if m[1] not in ("who", "Who") else m[0], text)


def slots(r: random.Random, s: Scene) -> dict:
    taken: set = set()
    c = _person(r, s.who, taken) if s.who and s.who != "pet" else {}
    if s.who == "pet":
        he = r.random() < 0.5
        c = {"N": r.choice(P.PETS), "pet": r.choice(P.KINDS), **({"he": "he", "him": "him", "his": "his", "He": "He", "His": "His"} if he else {"he": "she", "him": "her", "his": "her", "He": "She", "His": "Her"})}
        c.update(P=c["N"], rel=c["pet"], Rel=c["pet"].capitalize(), mom=f"my {c['pet']}")
        taken.add(c["N"])
    pick = lambda pool, k=1: (lambda v: v[0] if k == 1 else v)(r.sample([x for x in pool if x not in taken], k))      # noqa: E731
    city, city2 = pick(P.CITIES, 2)
    co, co2 = pick(P.FIRMS, 2)
    job, job2 = pick(P.JOBS, 2)
    hobby, hobby2 = pick(P.HOBBIES, 2)
    base = {"Q": pick(P.WOMEN + P.MEN), "F": pick(P.WOMEN), "M": pick(P.MEN), "self": pick(P.WOMEN + P.MEN), "N": pick(P.PETS), "pet": r.choice(P.KINDS[:11]), "city": city, "city2": city2, "co": co, "co2": co2, "job": job, "job2": job2,
            "place": pick(P.PLACES), "subject": pick(P.SUBJECTS), "exam": pick(P.EXAMS), "uni": pick(P.UNIS), "study": pick(P.STUDIES), "car": pick(P.CARS), "thing": pick(P.THINGS), "dish": pick(P.DISHES),
            "food": pick(P.FOODS), "drug": pick(P.DRUGS), "hobby": hobby, "hobby2": hobby2, "sport": pick(P.SPORTS), "small_firm": pick(P.SMALL_FIRMS), "years": r.randint(2, 15), "clock": r.choice(["9", "10", "11", "2", "4", "half past 9", "8:30"]),
            "amount": r.choice(["40,000", "2 lakh", "5,000 euros", "800 dollars", "12,000"]), "k": r.randint(2, 6), "floor": r.choice(["2nd", "3rd", "5th", "9th"])}
    return {**base, **c}


def a(word: str) -> str:
    return ("an " if word[0].lower() in "aeiou" else "a ") + word


def days(r: random.Random, s: Scene, at: datetime, c: dict, n, key: str = "") -> "int | None":
    """The day of the scene, as it is said and as it is written."""
    if n is None:
        return None
    night, today = at.hour < 5, at.date()
    if isinstance(n, tuple):
        n = r.randint(*n)
    d = today + timedelta(days=n)
    c["when" + key] = P.coming(today, n, r, night) if n > 0 or n == 0 and (isinstance(s.n, tuple) and s.n[1] > 0) else P.gone(today, -n, r)
    c.update({"day" + key: P.written(d, today), "Day" + key: P.written(d, today, True), "weekday" + key: P.DAYS[d.weekday()], "iso" + key: d.isoformat()})
    return n
