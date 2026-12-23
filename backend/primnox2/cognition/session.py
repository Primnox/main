"""The Session Context Manager — a conversation's temporary cognitive workspace.

`session_context != conversation_history`, and the difference is the reason
this module exists rather than being three more fields on `LiveGraph`
(`knowledge/live.py`). LiveGraph is a WORKING SET, harvested deterministically
from message text: entities that were named, decisions that matched a
sentence pattern, files that were touched. It answers "what has this chat
mentioned". This module answers a different question — "what is the assistant
currently doing" — and none of its five pieces are things LiveGraph's regexes
could ever find, because they are not facts about the text, they are facts
about the TASK:

  Goal            what the user is ultimately trying to accomplish this
                  session, with its own transition history — a goal that
                  changed mid-conversation is not the same as one held from
                  turn 1, and "go back to what we were doing before" needs
                  the earlier one to still exist.
  Open Questions  things the assistant asked and has not been answered yet.
                  Unlike a decision (LiveGraph), a question has no subject to
                  co-occur with — it is the ABSENCE of information, which is
                  exactly the thing regex-over-text cannot represent.
  Assumptions     things taken as true without confirmation, distinct from
                  Working Facts on purpose: "the project probably uses
                  Postgres" and "the project uses Postgres" are different
                  claims, and treating the first as the second is how a
                  guess quietly becomes load-bearing.
  Working Facts   established THIS session, scoped (global/task/subtask/
                  temporary) and possibly TTL'd — the middle ground between
                  "the model just inferred this from the last message" and
                  "this belongs in permanent Memory". Most working facts
                  should never be promoted; see `promote()`.
  Task State      not_started / in_progress / blocked / done for the current
                  goal — coarse on purpose, because a finer vocabulary is a
                  planner's job (cognition/planner.py, not yet built), not
                  this module's.

Same DERIVED-and-SCOPED contract `knowledge/live.py` documents for the
conversation graph, restated here because it is the thing that keeps this
from becoming a second memory system: cascade-deleted with the conversation,
rebuildable from nothing, incognito-safe (memory-only, never reaches disk),
and NOT PROMOTED — nothing here reaches `memories` on its own. `promote()`
exists as an explicit, one-fact-at-a-time call for the same reason the user
who asked for this module gave: "don't auto-promote everything" — a session
fact ("the deploy is scheduled for Friday") is usually true only for the
duration of the task, and a store that kept every working fact forever would
be indistinguishable from one that never distinguished them from Memory at
all.
"""
from __future__ import annotations

import json
import re
import threading
import time

from ..ids import new_id
from ..storage import db

now_ms = lambda: int(time.time() * 1000)

# Same Jaccard word-overlap memory/service.py and cognition/conflict.py both
# use, replicated here rather than imported — memory/service.py's version is
# a private implementation detail, and this module already reaches across
# that boundary only through its public API everywhere else (remember()).
# See cognition/conflict.py's own docstring: "What's ported here is the
# judgement, not the schema."
_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


# ── stated-fact extraction ───────────────────────────────────────────────────
# Deterministic, same discipline as LiveGraph's own harvester
# (knowledge/live.py) — regex over the text, no model call. Exists because a
# plain declarative statement ("a = 2", "the codeword is X") was measured,
# repeatedly, this session, NOT to survive as bare conversation history: a
# small model reliably answers from the labelled "Established this session" /
# "Background facts" blocks and reliably fails to answer from unstructured
# turns sitting a few messages back, no matter how the system prompt words
# the instruction to trust them (tested — rewording made no measurable
# difference). Promoting the SAME text into `working_facts` puts it in the
# one channel that was actually observed to work, without waiting on the
# model to notice it is worth a `session_note` call — which it usually does
# not, for anything short of "the user's name".
#
# Deliberately narrow. This is not a general fact extractor; it is the
# smallest heuristic that turns the two failure modes actually reproduced
# (a bare `x = value` assignment, a labelled secret/codeword) into a working
# fact. False negatives just mean this session falls back to today's
# behaviour; false positives cost one extra bullet in a list capped at 15
# and shown to the model, which is a wrong guess drowning in the noise
# floor `render()` already keeps down to at most a page — not the failure
# that mattered here.
_ASSIGN = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]{0,23})\s*=\s*([^=,;\n]{1,60}?)"
    r"(?=[.!?]|\s+(?:and|then|,)\b|$)"
)
# Without "is" only what looks like a code: "what's the best password manager" had established that "the password is
# manager" for the rest of the chat (2026-12-23).
_LABELLED = re.compile(
    r"\b(codeword|password|passphrase|pin|secret code|access code|"
    r"username|api key)\b(?:\s*(?:\bis\b|\bwas\b|[:=])\s*(?:now\s+)?|\s+(?=[\w-]*\d|(?-i:[A-Z]{3})))"
    r"(?!(?:wrong|incorrect|correct|right|not|too|the|my|your|their|a|an|on|in|for|from|with|required|needed|missing|expired|invalid|"
    r"protected|safe|secure|strong|weak|short|long|still|being|what|when|how|same|different|working|asked|never|always|very)\b)"
    r"([A-Za-z0-9][\w-]{2,40})",
    re.IGNORECASE,
)
# "My budget is now 120 USD a day" — a preference restated with a new value.
# The two shapes above never matched it, so the session held nothing to set
# against the memory that still said 200, and "Disagrees with memory" could
# not fire: the model answered with the new number while every later chat went
# on using the old one. Bounded to keys that describe the user, so "my code is
# broken" does not become a fact. Identity facts (name, email, phone) are left
# to `remember`, which the model reliably calls for them.
_STATED_PREFERENCE = re.compile(
    r"\bmy\s+(?P<key>(?:daily |monthly |total |travel |weekly )?budget|"
    r"city|country|timezone|time zone|diet|deadline|"
    r"(?:favou?rite|preferred|main|primary|default) [a-z]{2,20}|"
    r"language|editor|browser|os)"
    r"\s+(?:is|was changed to|has changed to)\s+(?:now\s+)?"
    r"(?P<val>[^.,;!?\n]{1,60})",
    re.IGNORECASE,
)
_MAX_FACTS_PER_MESSAGE = 3


def extract_stated_facts(text: str) -> list[tuple[str, str]]:
    """`[(subject, fact_text), ...]` for whatever this message plainly stated.

    `subject` is what a later fact about the same name should supersede on —
    lowercased so `note_stated_facts` can match "A = 2" against a prior
    "a = 3" without the case of a one-letter variable mattering.
    """
    if not text or ("=" not in text and not _LABELLED.search(text)
                    and not _STATED_PREFERENCE.search(text)):
        return []
    out: list[tuple[str, str]] = []
    seen_subjects: set[str] = set()
    for name, value in _ASSIGN.findall(text):
        value = value.strip().rstrip(".,;: ")
        if not value or name.lower() in seen_subjects:
            continue
        seen_subjects.add(name.lower())
        out.append((name.lower(), f"{name} = {value}"))
    for label, value in _LABELLED.findall(text):
        value = value.strip().rstrip(".,;: ")
        key = label.lower()
        if not value or key in seen_subjects:
            continue
        seen_subjects.add(key)
        out.append((key, f"The {label} is {value}"))
    for m in _STATED_PREFERENCE.finditer(text):
        key = " ".join(m.group("key").lower().split())
        value = m.group("val").strip().rstrip(".,;: ")
        if not value or key in seen_subjects:
            continue
        seen_subjects.add(key)
        # "The user's …" rather than "My …": the fact is read back to the model
        # and compared with memories that describe the user in the third person.
        out.append((f"the user's {key}", f"The user's {key} is {value}"))
    return out[:_MAX_FACTS_PER_MESSAGE]


def note_stated_facts(session_ctx: "SessionContext", text: str, *, turn: int = 0) -> list[str]:
    """Extract and record, superseding any working fact with the same subject.

    Supersession matters for the exact case this exists to fix: `a = 2` now,
    `a = 5` two turns later — without it the render shows both and the model
    has to guess which is current, which is a worse failure than the one
    being fixed.
    """
    added: list[str] = []
    for subject, fact_text in extract_stated_facts(text):
        session_ctx.working_facts = [
            f for f in session_ctx.working_facts
            if not f["text"].lower().startswith(subject + " ")
            and not f["text"].lower().startswith("the " + subject + " ")
        ]
        fid = session_ctx.note_fact(fact_text, turn=turn, scope=TASK)
        if fid:
            added.append(fid)
    return added


QUESTION, ASSUMPTION, FACT = "sq", "sa", "sf"

NOT_STARTED, IN_PROGRESS, BLOCKED, DONE = "not_started", "in_progress", "blocked", "done"
TASK_STATES = {NOT_STARTED, IN_PROGRESS, BLOCKED, DONE}

# Working-fact scope. The session's own clock is TURNS, not wall time — a
# chat reopened the next morning is still mid-task, but forty more turns of
# unrelated conversation really has moved on — so TTLs are turn counts, the
# same unit LiveGraph already evicts by.
GLOBAL, TASK, SUBTASK, TEMPORARY = "global", "task", "subtask", "temporary"
SCOPES = {GLOBAL, TASK, SUBTASK, TEMPORARY}
# None = never expires by scope alone (an explicit ttl_turns still can).
# global/task facts are meant to survive the session; subtask and temporary
# ones are not, and a caller that never passes ttl_turns should still get a
# sensible default rather than an immortal "temporary" fact.
_DEFAULT_TTL_TURNS: dict[str, int | None] = {
    GLOBAL: None, TASK: None, SUBTASK: 20, TEMPORARY: 5,
}

# Context Priority — CRS-adjacent, not yet a §: when a session-level claim
# and a retrieved one disagree about the same thing, this is what decides
# which one the model is told. Lower index = wins. Fixed and documented
# rather than computed, because a priority order that could silently reorder
# itself is worse than one that is occasionally wrong in an obvious, fixable
# way.
#
#   user_command    — the current turn's own instruction. Nothing outranks
#                      what the user is asking for RIGHT NOW.
#   session_decision — a decision this session settled (LiveGraph.decisions()
#                      / a future planner's committed plan).
#   observed_state   — something the runtime itself just verified (a tool's
#                      output, a file that was actually read) rather than
#                      recalled from anywhere.
#   session_fact     — a Working Fact noted this session but not yet
#                      independently confirmed.
#   long_term_memory — a fact from a previous session. Real, but stale by
#                      construction: it was true when it was written.
#   inference        — the model's own guess, unattributed to any of the above.
PRIORITY = ["user_command", "session_decision", "observed_state",
            "session_fact", "long_term_memory", "inference"]
_RANK = {name: i for i, name in enumerate(PRIORITY)}


def higher_priority(a: str, b: str) -> str:
    """Which of two source names wins when they disagree about the same claim.

    Unknown names rank last (lowest priority) rather than raising — a new
    source added elsewhere in the runtime that forgot to register itself
    here should lose ties, not crash the turn that uses it.
    """
    return a if _RANK.get(a, len(PRIORITY)) <= _RANK.get(b, len(PRIORITY)) else b


class SessionContext:
    """One conversation's session context."""

    def __init__(self, conversation_id: str, *, persistent: bool = True):
        self.conversation_id = conversation_id
        self.persistent = persistent
        self.goal: str | None = None
        self.goal_history: list[dict] = []
        self.open_questions: list[dict] = []
        self.assumptions: list[dict] = []
        self.working_facts: list[dict] = []
        self.task_state: str = NOT_STARTED
        self.created_at = now_ms()
        self.dirty = False

    # ── goal ────────────────────────────────────────────────────────────────
    def set_goal(self, text: str, *, turn: int = 0) -> None:
        """Replace the current goal, keeping the old one in history.

        A goal transition is itself information — "we were building the
        export feature, now we're fixing the crash it caused" — which is
        why the old value is appended rather than overwritten. `render()`
        only ever shows the current one; the history exists for `snapshot()`
        and anything later that wants "what were we doing three goals ago".
        """
        text = (text or "").strip()
        if not text or text == self.goal:
            return
        if self.goal is not None:
            self.goal_history.append({"text": self.goal, "turn": turn})
        self.goal = text
        self.dirty = True

    # ── open questions ──────────────────────────────────────────────────────
    def ask(self, text: str, *, turn: int = 0) -> str | None:
        text = (text or "").strip()
        if not text:
            return None
        qid = new_id(QUESTION)
        self.open_questions.append(
            {"id": qid, "text": text, "turn": turn, "resolved": False, "answer": None})
        self.dirty = True
        return qid

    def resolve(self, question_id: str, answer: str | None = None) -> bool:
        for q in self.open_questions:
            if q["id"] == question_id and not q["resolved"]:
                q["resolved"] = True
                q["answer"] = (answer or "").strip() or None
                self.dirty = True
                return True
        return False

    def unresolved(self) -> list[dict]:
        return [q for q in self.open_questions if not q["resolved"]]

    # ── assumptions ─────────────────────────────────────────────────────────
    def assume(self, text: str, *, turn: int = 0, confidence: float = 0.5) -> str | None:
        text = (text or "").strip()
        if not text:
            return None
        confidence = max(0.0, min(1.0, confidence))
        aid = new_id(ASSUMPTION)
        self.assumptions.append({
            "id": aid, "text": text, "turn": turn,
            "confidence": confidence, "confirmed": False,
        })
        self.dirty = True
        return aid

    def confirm(self, assumption_id: str) -> bool:
        """An assumption that turned out to be true. Marked, not moved — it
        stays an Assumption in the log (that IS what happened: something
        unconfirmed became confirmed), it does not silently become a Working
        Fact with no record of ever having been a guess."""
        for a in self.assumptions:
            if a["id"] == assumption_id:
                a["confirmed"] = True
                a["confidence"] = 1.0
                self.dirty = True
                return True
        return False

    # ── working facts ───────────────────────────────────────────────────────
    def note_fact(self, text: str, *, turn: int = 0, scope: str = TASK,
                  ttl_turns: int | None = None) -> str | None:
        text = (text or "").strip()
        if not text:
            return None
        if scope not in SCOPES:
            scope = TASK
        if ttl_turns is None:
            ttl_turns = _DEFAULT_TTL_TURNS[scope]
        fid = new_id(FACT)
        self.working_facts.append({
            "id": fid, "text": text, "turn": turn, "scope": scope,
            "expires_at_turn": (turn + ttl_turns) if ttl_turns is not None else None,
            "promoted": False,
        })
        self.dirty = True
        return fid

    def prune_expired(self, current_turn: int) -> int:
        """Drop working facts whose TTL has passed. Returns how many.

        Only working facts expire. A goal, an open question, an unconfirmed
        assumption — none of those go stale on a clock; they go stale when
        something ANSWERS them (`resolve`, `confirm`, a new `set_goal`), and
        pruning them by turn count would drop a question nobody got round to
        answering yet, which is the opposite of what an open question is for.
        """
        before = len(self.working_facts)
        self.working_facts = [
            f for f in self.working_facts
            if f["expires_at_turn"] is None or f["expires_at_turn"] > current_turn
        ]
        dropped = before - len(self.working_facts)
        if dropped:
            self.dirty = True
        return dropped

    def promote(self, fact_id: str, *, turn_id: str | None = None) -> dict | None:
        """Explicitly copy one working fact into permanent Memory.

        The ONLY path from this module to `memories`. Never called on a
        schedule, never called for every fact a session accumulates — a
        caller (the `session_note` tool today; a planner later) decides
        fact-by-fact, the same judgement call `remember`'s own tool
        description already asks the model to make about facts it hears
        directly. A fact already promoted is not promoted again — its
        `memories` row would need its own conflict resolution against
        whatever changed since, which is `cognition/conflict.py`'s job, not
        this call's.

        Refused for an incognito session. `remember`'s own tool wrapper
        (tools/builtins.py) enforces this for direct calls, but that check
        lives at the tool layer, not inside `memory.remember()` itself —
        and this method calls `remember()` directly, bypassing it. An
        incognito `SessionContext` is always constructed with
        `persistent=False` (same convention `LiveGraph` uses), so checking
        that here is the same guarantee with no new dependency on
        `chat/ephemeral.py`: a session that is not itself written to disk
        has no business writing one of its facts to disk permanently.
        """
        if not self.persistent:
            return None
        target = next((f for f in self.working_facts
                        if f["id"] == fact_id and not f["promoted"]), None)
        if target is None:
            return None
        from ..memory import service as memory

        result = memory.remember(
            target["text"], category=memory.DEFAULT_CATEGORY,
            provenance=memory.INFERRED, conversation_id=self.conversation_id,
            turn_id=turn_id,
        )
        target["promoted"] = True
        self.dirty = True
        return result

    # ── task state ──────────────────────────────────────────────────────────
    def set_task_state(self, state: str) -> bool:
        if state not in TASK_STATES:
            return False
        self.task_state = state
        self.dirty = True
        return True

    def is_empty(self) -> bool:
        """True when nothing has been established yet — no goal, no
        questions, no assumptions, no facts, and task_state is still at its
        default. Used by `fork()` to refuse silently overwriting a
        conversation that already has real session context of its own."""
        return (
            self.goal is None and not self.goal_history
            and not self.open_questions and not self.assumptions
            and not self.working_facts and self.task_state == NOT_STARTED
        )

    # ── contradiction detection ─────────────────────────────────────────────
    def contradictions(self, memories: list[dict]) -> list[dict]:
        """Working facts that plausibly disagree with a live memory, right now.

        `render_for_prompt()` (memory/service.py) already does the injection-
        time half of this — it hides a memory a working fact outranks, and
        `kernel/trace.py` records that IF the turn happens to be traced. Both
        of those only fire as a side effect of a render actually happening.
        This is the standing form: callable on its own, with no turn or
        render required, so "does this conversation currently believe two
        different things" is answerable at any moment — a settings screen
        badge, a health check, a future tool the model calls to check its
        own state — not only reconstructable after the fact from a trace
        that had to have been switched on in advance.

        Returns one record per (fact, memory) pair found, not just the ids
        `cognition/conflict.py`'s own functions return — a caller showing
        this to a person needs the text of both sides, not just a way to
        look them up.
        """
        if not self.working_facts or not memories:
            return []
        from . import conflict
        from ..settings import tunables

        threshold = tunables.get('memory.duplicate_threshold')
        memory_by_id = {m["id"]: m for m in memories}
        found: list[dict] = []
        for fact in self.working_facts:
            result = conflict.resolve(
                fact["text"], memories, similarity=_similarity,
                duplicate_threshold=threshold)
            for memory_id in result.superseded_ids:
                mem = memory_by_id.get(memory_id)
                if mem is None:
                    continue
                found.append({
                    "fact_id": fact["id"], "fact_text": fact["text"],
                    "memory_id": memory_id, "memory_text": mem["text"],
                })
        return found

    # ── rendering ────────────────────────────────────────────────────────────
    def render(self) -> str:
        """A compact block for the context builder. Empty when there is
        nothing established yet — an unstarted session must not inject a
        block that says so; silence is the correct rendering of "nothing"."""
        lines: list[str] = []
        if self.goal:
            lines.append(f"Current goal: {self.goal} (status: {self.task_state})")
        unresolved = self.unresolved()
        if unresolved:
            lines.append("Open questions:")
            for q in unresolved[:10]:
                lines.append(f"  - {q['text']}")
        unconfirmed = [a for a in self.assumptions if not a["confirmed"]]
        if unconfirmed:
            lines.append("Assumptions (not yet confirmed):")
            for a in unconfirmed[:10]:
                lines.append(f"  - {a['text']} (confidence {a['confidence']:.1f})")
        if self.working_facts:
            lines.append("Established this session:")
            for f in self.working_facts[:15]:
                lines.append(f"  - {f['text']}")
        return "\n".join(lines)

    # ── checkpoint / recovery / forking ─────────────────────────────────────
    def snapshot(self) -> dict:
        """The whole state, as plain JSON-safe data — a checkpoint. `restore()`
        is the exact inverse, so `restore(x.snapshot())` is a no-op and
        `save()`/`load()` are this and nothing more, run through SQLite."""
        return {
            "goal": self.goal, "goal_history": list(self.goal_history),
            "open_questions": [dict(q) for q in self.open_questions],
            "assumptions": [dict(a) for a in self.assumptions],
            "working_facts": [dict(f) for f in self.working_facts],
            "task_state": self.task_state,
        }

    def restore(self, data: dict) -> None:
        """Roll back to a prior snapshot — session recovery after a crash, or
        an explicit "undo everything since checkpoint X"."""
        self.goal = data.get("goal")
        self.goal_history = list(data.get("goal_history") or [])
        self.open_questions = [dict(q) for q in (data.get("open_questions") or [])]
        self.assumptions = [dict(a) for a in (data.get("assumptions") or [])]
        self.working_facts = [dict(f) for f in (data.get("working_facts") or [])]
        self.task_state = data.get("task_state") or NOT_STARTED
        self.dirty = True

    # ── persistence ─────────────────────────────────────────────────────────
    def save(self) -> bool:
        """Write to primnox.db. No-op for incognito or when clean — mirrors
        `LiveGraph.save()` exactly, including the reason: a replace-wholesale
        write is both cheap (this is a handful of short lists, not a graph)
        and cannot land in a half-updated state the way a diff could."""
        if not self.persistent or not self.dirty:
            return False
        ts = now_ms()
        state = json.dumps(self.snapshot())
        with db.tx() as c:
            c.execute(
                "INSERT INTO session_context (conversation_id, state, created_at, updated_at)"
                " VALUES (?,?,?,?)"
                " ON CONFLICT(conversation_id) DO UPDATE SET state=excluded.state,"
                "                                            updated_at=excluded.updated_at",
                (self.conversation_id, state, ts, ts),
            )
        self.dirty = False
        return True

    def load(self) -> bool:
        row = db.connect().execute(
            "SELECT state FROM session_context WHERE conversation_id=?",
            (self.conversation_id,)).fetchone()
        if not row:
            return False
        self.restore(json.loads(row["state"]))
        self.dirty = False
        return True


# ── module surface ───────────────────────────────────────────────────────────
_lock = threading.RLock()
_sessions: dict[str, SessionContext] = {}


def for_conversation(conversation_id: str, *, persistent: bool = True) -> SessionContext:
    """Get a conversation's session context, restoring it from disk on first
    touch — same lazy-load reasoning as `live.for_conversation`: paying to
    restore every conversation the user has ever had, at boot, for the sake
    of the one they might reopen, is a cost every session pays for a benefit
    almost none of them get."""
    with _lock:
        s = _sessions.get(conversation_id)
        if s is None:
            s = SessionContext(conversation_id, persistent=persistent)
            if persistent:
                try:
                    s.load()
                except Exception:  # pragma: no cover - a cache must not block a chat
                    pass
            _sessions[conversation_id] = s
        return s


def save(conversation_id: str) -> bool:
    with _lock:
        s = _sessions.get(conversation_id)
    return s.save() if s else False


def evict(conversation_id: str) -> bool:
    """Drop from memory, keeping what is on disk. For closing a chat."""
    with _lock:
        s = _sessions.pop(conversation_id, None)
    if s is None:
        return False
    try:
        s.save()
    except Exception:  # pragma: no cover - defensive
        pass
    return True


def drop(conversation_id: str) -> bool:
    """Forget entirely, memory and disk. For deleting a chat."""
    with _lock:
        existed = _sessions.pop(conversation_id, None) is not None
    try:
        with db.tx() as c:
            cur = c.execute("DELETE FROM session_context WHERE conversation_id=?",
                            (conversation_id,))
            existed = existed or cur.rowcount > 0
    except Exception:  # pragma: no cover - defensive
        pass
    return existed


def fork(conversation_id: str, new_conversation_id: str, *, overwrite: bool = False) -> SessionContext:
    """Branch a session's context into a new conversation.

    Copies the CURRENT in-memory state (falling back to disk if this session
    is not loaded) into a fresh, independent `SessionContext` — the source is
    left completely untouched, matching how forking a git branch does not
    alter the branch it was cut from. Used for "explore an alternative
    without losing where we are" — a new conversation continues with the
    same goal, questions and facts, and the two can diverge from there.

    Refuses when `new_conversation_id` already has session context of its
    own (`overwrite=True` to replace it anyway). Reproduced without this
    guard: forking A onto an EXISTING conversation B silently discarded B's
    own goal and working facts with no error and no warning — the fork
    target was assumed empty and never checked. A brand-new conversation_id
    (the intended, normal use) always has an empty context, so this never
    fires on the path fork() is meant for; it only stops the destructive
    case, which is exactly what should require an explicit flag.

    The new context is dirty by construction (it has never been saved under
    its own conversation_id) and is not saved here; the caller decides when.
    """
    source = for_conversation(conversation_id)
    target = for_conversation(new_conversation_id, persistent=source.persistent)
    if not overwrite and not target.is_empty():
        raise ValueError(
            f"{new_conversation_id!r} already has its own session context — "
            "pass overwrite=True to replace it, or fork onto a fresh conversation_id")

    forked = SessionContext(new_conversation_id, persistent=source.persistent)
    forked.restore(source.snapshot())
    with _lock:
        _sessions[new_conversation_id] = forked
    return forked


def drop_all() -> None:
    """In-memory only. Used by tests between cases."""
    with _lock:
        _sessions.clear()


def active() -> list[str]:
    with _lock:
        return list(_sessions)
