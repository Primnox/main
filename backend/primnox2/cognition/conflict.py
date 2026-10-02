"""The Memory Conflict Engine — decides whether a new memory updates an old
one or is simply new.

`memory/service.py::remember()` already has duplicate suppression (Jaccard
similarity >= 0.85 means "the same restated fact, don't store it twice") but
nothing between that and "unrelated, store both forever". Two memories that
plainly overlap in subject WITHOUT being the same sentence — "prefers
Python" then, weeks later, "switched to Rust" — currently sit side by side
in the store permanently, and `render_for_prompt()` injects both into every
future turn with no indication either one is stale. The model receives a
user who apparently prefers two different languages at once.

`v2/world_model.py` already solves this for observed Facts — slot-based and
similarity-based conflict detection, `is_stronger()` confidence comparison,
`on_conflict` modes. This module is the same PATTERN, not the same storage:
`memories` (explicit, user-told facts, in `primnox.db`) and `facts`
(observed, in a separate `primnox_v2.db`) stay two different tables on
purpose — see that module's own docstring for why "the user told me" and
"I worked this out" are different claims. What's ported here is the
judgement, not the schema: a supersession decision is the same reasoning
either way.

`remember()` is always treated as an explicit correction (`on_conflict` is
not exposed as a parameter, unlike `world_model.remember()`) — a user
actively saying "remember that X" about something similar to what's already
stored is a deliberate update far more often than a weak, uncertain new
belief, which is the case `world_model.py`'s "auto" mode exists to hedge
against for facts the SYSTEM inferred on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import re
from typing import Callable

from . import topics as _topics

# A reversal reuses almost none of the original's words — "prefers Python"
# then "switched to Rust" — so Jaccard puts it far below CONFLICT_FLOOR and
# the band check alone never sees it. These markers name the shape of an
# update in plain language; paired with a shared subject word (below) they
# let a reversal supersede without the lexical overlap the band needs.
_REVERSAL = re.compile(
    r"\b(no longer|not any\s?more|used to|no more|"
    r"stopped|quit|gave up|dropped|abandoned|ditched|"
    r"switched (?:from|to|away|over)|moved (?:from|to|away|off)|"
    r"changed (?:from|to)|migrated (?:from|to|off)|went back to|"
    r"replaced .+ with|instead of|rather than|"
    r"isn't|aren't|is not|are not|doesn't|don't|does not|do not|"
    r"never again|not anymore)\b",
    re.I,
)

# "I also use Vim" adds to what is already true; it does not replace it.
_ADDITIVE = re.compile(r"\b(?:also|too|as well|in addition|on top of that|besides)\b", re.I)

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9+#.\-]*", re.I)
_FILLER = frozenset(
    "the a an and or but not no of to in on at for with from by as is are was "
    "were be been being do does did have has had will would can could should "
    "may might must i you he she it we they me my your his her our their this "
    "that these those now then here there also just very more most any some "
    "prefer prefers preferred like likes use uses using used".split())


# The helpers below are pure functions of one text, called once per candidate
# per write. Measured at 10,000 memories, re-running their regexes on every
# stored sentence for every new one was most of what `resolve()` cost, so each is
# memoised on the text itself. Keyed by text rather than by memory id, a cached
# value can never be stale: an edited memory is simply a different key.
_MEMO = 65_536


@lru_cache(maxsize=_MEMO)
def _content(text: str) -> frozenset:
    # The class lets "." through for "node.js" and "3.5", which also leaves a
    # sentence-final period on the last word: "I own a car." gave "car." and
    # never met "I don't have a car anymore", so that negation retired nothing.
    return frozenset({w.lower().rstrip(".-") for w in _WORD_RE.findall(text)} - _FILLER)


# A statement that opens with a person or thing by name ("Nadia Okonkwo is a
# CTO", "Omar Okonkwo is an Engineering Manager") is about THAT subject. Two
# such statements with different subjects are two facts, however much of the
# sentence shape they share: measured on a 100-memory synthetic life, the
# word-overlap band alone superseded 63 memories that were never stale, every
# one a "<Name> is a <role> at <Org>" sibling of another person's line.
_SUBJECT_RE = re.compile(r"^((?:[A-Z][\w'\-]+)(?:\s+[A-Z][\w'\-]+)*)\s+\S")
_NOT_SUBJECT = frozenset({"I", "My", "The", "A", "An", "User", "Users", "They",
                          "He", "She", "We", "It", "This", "That"})


@lru_cache(maxsize=_MEMO)
def _subject(text: str):
    m = _SUBJECT_RE.match(text.strip())
    if not m:
        return None
    words = m.group(1).split()
    if words[0] in _NOT_SUBJECT:
        return None
    return frozenset(w.lower() for w in words)


def different_subjects(a: str, b: str) -> bool:
    """Both open with a name, and neither name contains the other. A shared
    surname or a shared leading verb ("Met …") is not a shared subject."""
    sa, sb = _subject(a), _subject(b)
    return bool(sa and sb and not (sa <= sb or sb <= sa))


# What a statement is scoped TO: the named thing after "for", "about" or "of".
# "Decided the alert routing for Fathom is a queue" and "… for Ridge is one
# reviewer" share a whole sentence and are decisions about two projects —
# measured on a 400-memory pack, 61 such records retired each other.
# Locative "in"/"at" are left out on purpose: "I live in Lisbon" then "I live
# in Berlin" is a real update, and a place is the VALUE there, not the scope.
_SCOPE_RE = re.compile(r"\b(?:for|about|of)\s+((?:[A-Z][\w\-]*)(?:\s+(?:[A-Z][\w\-]*|\d+\b))*)")


@lru_cache(maxsize=_MEMO)
def _scopes(text: str) -> frozenset:
    return frozenset(m.group(1).lower() for m in _SCOPE_RE.finditer(text))


# "the deadline for Atlas is Friday", "the owner of Atlas is Sam": an attribute
# of a named thing. The (attribute, thing) pair is the slot — a new value for
# the same pair is an update, a different attribute of the same thing is not.
_ATTRIBUTE_RE = re.compile(
    r"\bthe (?P<key>[a-z][a-z \-]{1,40}?) (?:for|of) "
    r"(?P<scope>[A-Z][\w\-]*(?:\s+(?:[A-Z][\w\-]*|\d+\b))*) (?:is|are|=|:) (?P<val>.+)")


@lru_cache(maxsize=_MEMO)
def attribute_slot(text: str):
    m = _ATTRIBUTE_RE.search(text)
    if not m:
        return None
    return m.group("key").strip().lower(), m.group("scope").strip().lower()


def different_scopes(a: str, b: str) -> bool:
    """Both are scoped to named things, and to none in common."""
    sa, sb = _scopes(a), _scopes(b)
    return bool(sa and sb and not (sa & sb))


def is_refinement(a: str, b: str) -> bool:
    """`b` restates `a` with one extra qualifier — "uses Postgres" then "uses
    Postgres 16". A refinement is new information, not a duplicate and not a
    contradiction: both rows should survive. Recognised by the whole
    difference between the two being tokens that carry a digit (a version, a
    quantity, a year)."""
    diff = _content(a) ^ _content(b)
    return bool(diff) and all(any(ch.isdigit() for ch in w) for w in diff)


# "my favourite X is Y", "my main database is Y", "my name is Y" — a small,
# high-confidence set of shapes where two statements about the SAME key with
# DIFFERENT values are a contradiction even when the values share no words
# ("favourite language is Python" vs "favourite language is Rust").
_SLOT_RE = re.compile(
    r"^(?:my |the user's |user'?s? |i'?m? |i am |the )?"
    r"(?P<key>favou?rite [a-z ]{2,25}?|name|"
    r"(?:daily |monthly |total |travel |weekly )?budget|diet|deadline|"
    r"(?:main |primary |default |preferred )?"
    r"(?:language|editor|ide|database|db|browser|os|operating system|shell|"
    r"distro|framework|city|country|location|timezone|time zone|role|title|"
    r"job|company|employer|team|phone|email))"
    r"\s*(?:is|are|=|:)\s+"
    r"(?P<val>.+?)[.!?]*\s*$",
    re.I,
)


@lru_cache(maxsize=_MEMO)
def _slot(text: str):
    m = _SLOT_RE.match(text.strip())
    if not m:
        return None
    norm = lambda s: re.sub(r"\s+", " ", s.strip().lower())
    return norm(m.group("key")), norm(m.group("val"))


# Two memories in this band are plausibly about the same thing — close
# enough to be a real update, not so close they're the restated-duplicate
# case `memory/service.py`'s own DUPLICATE_THRESHOLD already catches (that
# check runs first; anything reaching this module already scored below it).
# Below this floor, shared words are treated as coincidence: "I use Postgres"
# and "I use a MacBook" share "I use" and nothing else worth acting on.
#
# Measured against real sentence pairs, not guessed: "I use Postgres for the
# main database" vs "I use Redis for the job queue" — two facts about
# different tools that must both survive — scores 0.4 (shared filler: "I",
# "use", "for", "the"). "I prefer Rust for this project" vs "I switched to
# Rust for this project" — the actual update case this module exists for —
# scores 0.625. A floor of 0.35 sat inside the first pair's score and would
# have superseded a real, independent fact off of shared stopwords alone;
# 0.5 sits cleanly between the two.
CONFLICT_FLOOR = 0.5


# Off only in tests, to prove the fast reject in resolve() changes no outcome.
_PRESCREEN = True


@dataclass
class ConflictResult:
    action: str  # "new" | "supersede"
    superseded_ids: list[str] = field(default_factory=list)
    reason: str = ""


def resolve(
    new_text: str,
    candidates: list[dict],
    *,
    similarity: Callable[[str, str], float],
    duplicate_threshold: float,
    conflict_floor: float = CONFLICT_FLOOR,
    new_topic: str | None = None,
    new_kind: str = "fact",
) -> ConflictResult:
    """Compare a new memory's text against existing ones and decide.

    `new_topic` / `new_kind` come from `cognition/topics.py`, and so do the
    optional `topic` / `kind` keys on each candidate. When both sides name a
    slot the decision is made on the slot, not the sentence shape: the same
    single-valued slot with a different statement is an update, a different or
    multi-valued slot never is, and an event never retires anything. When
    either side has no nameable slot, the original overlap rules below still
    apply, so a caller that passes neither behaves exactly as before.

    `candidates` are dicts with at least `id` and `text` — the caller's own
    `live()` rows, unmodified, so this module never touches storage itself
    (same separation `relevance.py` keeps from its callers: judgement here,
    persistence there). Anything scoring at or above `duplicate_threshold`
    is skipped — that is a restatement, `remember()`'s existing duplicate
    check already short-circuits before this runs, and re-flagging it here
    as a "conflict" would supersede a memory with an identical copy of
    itself.
    """
    new_slot = _slot(new_text)
    new_reversal = bool(_REVERSAL.search(new_text))
    new_words = _content(new_text)
    additive = bool(_ADDITIVE.search(new_text))
    new_attr = attribute_slot(new_text)

    superseded: list[str] = []
    for c in candidates:
        old = c["text"]

        # Fast reject. Each way a candidate can be superseded below needs one
        # of: the same attribute slot, the same topic, a similarity at or above
        # the floor, a reversal sharing any word, or the same "key is value"
        # key. Every check after this one only ever SKIPS a candidate, so
        # dropping one that meets none of them here changes no outcome — it
        # just avoids running the whole sequence against every stored memory
        # (most of them unrelated) on every write.
        if _PRESCREEN and not ((new_attr and new_attr == attribute_slot(old))
                               or (new_topic and new_topic == c.get("topic"))):
            score = similarity(new_text, old)
            if score < conflict_floor and not (new_reversal and score > 0):
                old_slot = _slot(old)
                if not (new_slot and old_slot and new_slot[0] == old_slot[0]):
                    continue

        # A refinement ("Postgres" -> "Postgres 16") is new information: it is
        # neither the same fact nor a competing one, so it must not supersede.
        if is_refinement(new_text, old):
            continue

        # Different named subjects, or different named scopes, are different
        # facts (see `_subject`, `_scopes`).
        if different_subjects(new_text, old) or different_scopes(new_text, old):
            continue

        # An event was true when it happened and stays true: it neither
        # retires nor is retired by anything.
        if new_kind == "event" or c.get("kind") == "event":
            continue

        score = similarity(new_text, old)

        # An attribute of a named thing on both sides: the pair is the slot.
        new_attr, old_attr = attribute_slot(new_text), attribute_slot(old)
        if new_attr and old_attr:
            if new_attr == old_attr and score < duplicate_threshold and not additive:
                superseded.append(c["id"])
            continue

        # Both sides name a slot: decide on the slot.
        old_topic = c.get("topic")
        if new_topic and old_topic:
            if new_topic != old_topic or _topics.is_multi_valued(new_topic) or additive:
                continue
            if score < duplicate_threshold:
                superseded.append(c["id"])
            continue

        # The original band: lexically close without being a restatement.
        if conflict_floor <= score < duplicate_threshold:
            superseded.append(c["id"])
            continue

        # Same slot, different value — "favourite editor is vim" then
        # "favourite editor is helix". High precision: both sides have to
        # match one of a short list of "key is value" shapes with the same
        # key, so an unrelated sentence cannot land here.
        old_slot = _slot(old)
        if new_slot and old_slot and new_slot[0] == old_slot[0] \
                and new_slot[1] != old_slot[1]:
            superseded.append(c["id"])
            continue

        # A reversal in plain language ("switched to", "no longer", "quit")
        # that still names something the old memory named. The shared word is
        # what keeps "I quit my job" from sweeping away "I drink coffee" — a
        # reversal with no subject in common with the candidate is left alone.
        #
        # The person the memories are ABOUT is not a shared subject: every
        # memory of "Devan …" names Devan. Counting the name let one
        # "Devan switched to cortados." retire eight unrelated memories —
        # dark mode, VS Code, Python, the afternoon cola — measured on a
        # synthetic life, and invisible to any check that only asked whether
        # stale memories got retired rather than by what.
        names = (_subject(new_text) or set()) | (_subject(old) or set())
        if new_reversal and score > 0 and ((new_words & _content(old)) - names):
            superseded.append(c["id"])

    if superseded:
        return ConflictResult(
            "supersede", superseded,
            f"updates {len(superseded)} existing "
            f"memor{'y' if len(superseded) == 1 else 'ies'} about the same thing "
            f"(reworded, a reversal, or the same fact with a different value)")
    return ConflictResult("new", [], "no existing memory is similar enough to conflict with")


def overrides(
    new_texts: list[str],
    candidates: list[dict],
    *,
    similarity: Callable[[str, str], float],
    duplicate_threshold: float,
    conflict_floor: float = CONFLICT_FLOOR,
) -> set[str]:
    """Which of `candidates` at least one of `new_texts` plausibly updates.

    The many-callers form of `resolve()` — for a caller checking SEVERAL new
    statements against the same pool at once (a session's working facts,
    typically) and wanting the union of everything any of them would
    supersede, rather than resolving them one at a time and stitching the
    results together itself. Each text is still judged independently through
    the same `resolve()`; this only collects ids across more than one call,
    it does not change what counts as a conflict.
    """
    overridden: set[str] = set()
    for text in new_texts:
        result = resolve(text, candidates, similarity=similarity,
                         duplicate_threshold=duplicate_threshold, conflict_floor=conflict_floor)
        overridden.update(result.superseded_ids)
    return overridden
