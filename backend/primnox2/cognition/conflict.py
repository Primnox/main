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
import re
from typing import Callable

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

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9+#.\-]*", re.I)
_FILLER = frozenset(
    "the a an and or but not no of to in on at for with from by as is are was "
    "were be been being do does did have has had will would can could should "
    "may might must i you he she it we they me my your his her our their this "
    "that these those now then here there also just very more most any some "
    "prefer prefers preferred like likes use uses using used".split())


def _content(text: str) -> set:
    return {w.lower() for w in _WORD_RE.findall(text)} - _FILLER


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
) -> ConflictResult:
    """Compare a new memory's text against existing ones and decide.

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

    superseded: list[str] = []
    for c in candidates:
        old = c["text"]

        # A refinement ("Postgres" -> "Postgres 16") is new information: it is
        # neither the same fact nor a competing one, so it must not supersede.
        if is_refinement(new_text, old):
            continue

        score = similarity(new_text, old)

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
        if new_reversal and score > 0 and (new_words & _content(old)):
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
