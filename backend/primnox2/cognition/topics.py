"""What a memory is ABOUT, and whether it is a fact or an event.

Two judgements `cognition/conflict.py` could not make from sentence shape
alone, and the reason it retired memories that were never stale.

TOPIC  The slot a statement fills: `editor`, `coffee`, `residence`. Two
       statements about the same slot with different values are an update;
       two about different slots are not, however many words they share.

KIND   `fact` (a standing truth: "I use Helix") or `event` (something that
       happened: "Met Nadia about Atlas at the annex (week 1)"). An event
       cannot retire another event or a fact — it was true when it happened
       and stays true. Measured on a 100-memory synthetic life, the overlap
       rule alone retired dozens of meeting lines against each other.

CARDINALITY  Some slots hold one value (where you live) and some hold many
       (the projects you work on). A new project does not replace an old one,
       so multi-valued topics never supersede on overlap.

Deterministic on purpose. `memory/service.py` refuses to put a model in the
path of "remember this", and this runs on every write. A topic that cannot be
named is `None`, never a guess — `conflict.py` then falls back to the original
overlap behaviour for that pair rather than inventing a slot.
"""
from __future__ import annotations

import re

# Ordered: the first topic whose pattern matches wins, so a narrower noun
# ("job queue") must come before a product that could mean either ("redis").
# Patterns are matched on the lowercased text, as whole words or phrases.
_TOPICS: list[tuple[str, re.Pattern]] = [(name, re.compile(pat, re.I)) for name, pat in (
    ("name",      r"\bmy name is\b|\bcall me\b|\bi(?:'m| am) called\b"),
    ("role",      r"\bis an? [\w \-]+ at\b|\bworks as an? \b|\bmy (?:job|role|title) is\b"),
    ("manager",   r"\bmanager\b|\b(?:my|their) (?:boss|lead)\b"),
    ("allergy",   r"\ballerg(?:y|ic|ies)\b|\bintoleran"),
    ("medication", r"\bmedications?\b|\bmedicines?\b|\bmeds?\b|\bprescri\w+|"
                   r"\b\d+\s?(?:mg|mcg|ml|iu)\b|"
                   r"\b(?:tablets?|pills?|capsules?|inhalers?|insulin|injections?|doses?|dosage|"
                   r"vitamins?|supplements?|antibiotics?|antidepressants?|statins?|metformin|"
                   r"aspirin|ibuprofen|paracetamol|acetaminophen|lisinopril|amlodipine|warfarin)\b|"
                   r"\btak(?:e|es|ing)\s+(?!(?:the|a|an|my)\s+(?:train|tram|bus|metro|subway|ferry|"
                   r"taxi|cab|bike|lift|stairs|flight)\b)\w+(?:\s+\w+){0,2}\s+"
                   r"(?:daily|twice(?:\s+a\s+day)?|once\s+a\s+day|every\s+(?:morning|day|night|evening)|"
                   r"before\s+(?:meals|bed)|after\s+(?:meals|food)|at\s+(?:night|bedtime)|with\s+food)\b"),
    ("queue",     r"\b(?:job |task |message )?queue\b"),
    ("database",  r"\bdatabase\b|\bpostgres(?:ql)?\b|\bmysql\b|\bsqlite\b|\bmongo(?:db)?\b|\bmariadb\b"),
    ("editor",    r"\beditors?\b|\bide\b|\bvs ?code\b|\bvscode\b|\bneovim\b|\bvim\b|\bhelix\b|"
                  r"\bemacs\b|\bsublime\b|\bintellij\b|\bpycharm\b|\bzed\b|\bcursor\b"),
    ("theme",     r"\bdark mode\b|\blight mode\b|\bdark theme\b|\blight theme\b|\btheme\b|\bcolou?r scheme\b"),
    ("notes",     r"\bnotes?\b|\bnotion\b|\bobsidian\b|\bevernote\b|\blogseq\b|\bmarkdown\b"),
    ("standup",   r"\bstand-?ups?\b"),
    ("soda",      r"\bsoda\b|\bcola\b|\bfizzy\b|\bsoft drinks?\b"),
    ("coffee",    r"\bcoffee\b|\bespresso\b|\blatte\b|\bflat whites?\b|\bcappuccinos?\b|\bcortados?\b|"
                  r"\bamericanos?\b|\bmochas?\b|\bmacchiatos?\b|\bcold brew\b|\btea\b"),
    ("language",  r"\b(?:python|rust|golang|typescript|javascript|kotlin|swift|ruby|php|java|scala|"
                  r"haskell|elixir|clojure|c\+\+|c#)\b|\bprogramming language\b|\bcode in\b|\bwrites? \w+ daily\b"),
    ("commute",   r"\bcommut(?:e|es|ing)\b|\b(?:metro|tram|subway|train|bus|bike|cycles?|cycling|drives?|walks?)\b"
                  r"(?:.{0,20})\b(?:to|into) (?:the |my )?(?:office|work)\b|\bto the office\b|"
                  r"\b(?:takes?|taking|rides?|riding) (?:the |a )?(?:metro|tram|subway|train|bus|bike)\b"),
    ("residence", r"\bi (?:live|moved|relocated)\b.{0,12}\b(?:in|to)\b|\blives in\b|\bbased in\b|\bmy (?:city|home ?town)\b"),
    ("employer",  r"\bworks? (?:at|for)\b|\bmy (?:company|employer) is\b"),
)]

# Topics that legitimately hold several values at once. A new one is added,
# never swapped in: working on project Granite does not end working on
# project Cinder, and being allergic to peanuts does not retire the shellfish.
MULTI_VALUED = frozenset({"project", "allergy", "queue", "medication"})

# Of those, the ones a statement may still retire — but only one that stops or
# replaces the named thing ("I'm no longer on metformin"), never one that merely
# overlaps ("I take aspirin every morning"). An allergy is not here: no
# sentence the engine can read is good enough evidence to forget one.
RETIRABLE_BY_REVERSAL = frozenset({"medication"})

_PROJECT = re.compile(r"\bworks? on (?:the )?project\b|\bworking on (?:the )?project\b|"
                      r"\b(?:part of|member of|on) (?:the )?project\b", re.I)

# Dated or past-tense log lines. Conservative: a line is an event only on a
# positive marker, because a fact wrongly filed as an event escapes conflict
# handling entirely, while an event wrongly filed as a fact merely behaves as
# it always did.
_EVENT_DATE = re.compile(
    r"\((?:week|month|day)\s*\d+\)"                    # SDL-style "(week 3)"
    r"|\b\d{4}-\d{2}-\d{2}\b"                          # an ISO date
    r"|\b(?:yesterday|last (?:week|month|night)|this morning)\b", re.I)
_EVENT_VERB = re.compile(
    r"^(?:Met|Reviewed|Had (?:lunch|coffee|a call|a meeting)|Was unblocked|Attended|"
    r"Presented|Spoke|Discussed|Called|Emailed|Shipped|Merged|Demoed|Paired|"
    r"Finished|Completed|Read|Visited|Watched|Booked|Bought|Launched|Published|"
    r"Deployed|Fixed|Submitted|Won|Hosted|Gave|Wrote)\b")


_LOG_DATE = re.compile(r"\((?:week|month|day)\s*\d+\)|\b\d{4}-\d{2}-\d{2}\b")

# Work-log openers only. `_EVENT_VERB` also holds "Bought", "Finished", "Won": past
# tense the rule path files as events so they never retire each other, but also
# how an update is worded ("Bought a Pixel 9"), which meaning must still see.
_LOG_VERB = re.compile(
    r"^(?:Met|Reviewed|Had (?:lunch|coffee|a call|a meeting)|Was unblocked|Attended|"
    r"Presented|Spoke|Discussed|Called|Emailed|Shipped|Merged|Demoed|Paired)\b")


def is_log_line(text: str) -> bool:
    """A dated log entry — "Met Nadia (week 3)", "Reviewed the PR 2025-03-01" —
    as opposed to `kind_of`'s wider net, which also catches "last week" and
    "yesterday". Those are how a person dates a CHANGE ("Got a Pixel 9 last
    week"), so only the meaning-based supersession, which cannot afford to
    drop them, uses this narrower test."""
    t = text.strip()
    return bool(_LOG_DATE.search(t) or _LOG_VERB.match(t))


def kind_of(text: str) -> str:
    """`event` when the text carries a positive marker of one, else `fact`."""
    t = text.strip()
    if _EVENT_DATE.search(t) or _EVENT_VERB.match(t):
        return "event"
    return "fact"


def topic_of(text: str) -> str | None:
    """The slot this statement fills, or None when it cannot be named."""
    t = text.strip()
    if not t:
        return None
    if _PROJECT.search(t):
        return "project"
    for name, pattern in _TOPICS:
        if pattern.search(t):
            return name
    return None


# A QUESTION names its slot differently from a statement: "what language do I
# use" says "language", while the memory says "writes Rust daily". These words
# point at a slot only when asked about it, so they live here and never reach
# `topic_of`, where "live" or "home" would misfile ordinary statements.
_QUERY_ALIASES: dict[str, str] = {
    "language": "language", "languages": "language", "programming": "language",
    "editor": "editor", "ide": "editor",
    "theme": "theme", "mode": "theme", "appearance": "theme",
    "commute": "commute", "commuting": "commute", "travel": "commute",
    "coffee": "coffee", "tea": "coffee",
    "soda": "soda", "cola": "soda",
    "notes": "notes", "note": "notes",
    "live": "residence", "lives": "residence", "city": "residence",
    "home": "residence", "address": "residence", "location": "residence",
    "manager": "manager", "boss": "manager",
    "allergy": "allergy", "allergies": "allergy", "allergic": "allergy",
    "medication": "medication", "medications": "medication", "meds": "medication",
    "medicine": "medication", "pills": "medication",
    "database": "database", "db": "database",
    "queue": "queue", "standup": "standup", "standups": "standup",
    "name": "name", "role": "role", "job": "role", "title": "role",
    "employer": "employer", "company": "employer", "project": "project",
    "projects": "project",
}
_QWORD = re.compile(r"[a-z]+")


def topic_of_query(query: str) -> str | None:
    """The slot a question asks about: a statement-style match first, then a
    word that names the slot outright."""
    found = topic_of(query)
    if found:
        return found
    for word in _QWORD.findall(query.lower()):
        if word in _QUERY_ALIASES:
            return _QUERY_ALIASES[word]
    return None


def is_multi_valued(topic: str | None) -> bool:
    return topic in MULTI_VALUED


def classify(text: str) -> tuple[str | None, str]:
    """`(topic, kind)`. An event has no slot of its own to compete for."""
    kind = kind_of(text)
    return (None if kind == "event" else topic_of(text)), kind


# Facts that carry a safety consequence if the model does not have them: a
# named condition, an allergy, a medication, or a prohibition on one. Kept here
# because three callers need the same answer -- render_for_prompt puts these
# first, the conflict engine refuses to retire one on overlap alone, and the
# directive check lets one through an unfamiliar verb.
_CONDITION_RE = re.compile(
    r"\b(?:al?lerg\w*|anaphyla\w*|epi-?pen|intoleran\w*|coeliac|celiac|"
    r"gluten[- ]free|diabet\w*|insulin|asthma\w*|seizure|epilep\w*|"
    r"medication|medicine|prescri\w+|contraindicat\w*|life-threatening|"
    r"dietary\s+restriction)\b",
    re.I,
)
_PROHIBITION_RE = re.compile(
    r"\b(?:can ?not|cannot|must not|can't|do not|don't|never)\s+"
    r"(?:take|use|eat|drink|have|touch|be\s+given|be\s+prescribed)\b",
    re.I,
)


def names_condition(text: str) -> bool:
    """A health condition, allergy or medication is named outright."""
    return bool(_CONDITION_RE.search(text))


def is_safety(text: str) -> bool:
    return bool(_CONDITION_RE.search(text) or _PROHIBITION_RE.search(text)
                or topic_of(text) == "medication")
