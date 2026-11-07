"""The brief: what a model call is told to keep in mind, rebuilt from state.

Local models lose the thread of a conversation, and putting the whole history
back in front of them does not fix it. The brief is the small thing that does:
the goal, the focus, the questions still open, what has been established and
the conventions in force, in a fixed shape and a fixed budget. Main chat sends
it with its recent turns (context/service.py), after them and ahead of the new
message, in place of the session block it used before. The state it reads is
`cognition/session.py`.

Built by code from state, never by a model. Two properties matter more than the
wording:

  It fits. The budget is `drift.brief_tokens`. Over it, items go in a fixed
  order: the oldest facts, then settled questions, then memory entries. The
  goal, the focus, the question being answered and the conventions are never
  dropped. If they alone are over budget they are shortened, not removed.

  It is stable. The text is a function of the state and nothing else: no turn
  numbers, no times, no ids that change, labels that do not move. The local
  model reuses its cache only while the start of the prompt is unchanged, so a
  brief that changed on every turn would make it re-read everything after it on
  every turn. Equal state gives an equal brief, character for character. It is
  placed after the history for the same reason: the history then stays a prefix
  of the last prompt however the state changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

HEADER = "Kept in mind for this conversation:"
# Below this a shortened item says nothing, so a brief that still does not fit
# is reported over budget rather than cut to stubs.
_MIN_KEEP = 24
_ELLIPSIS = "…"

# Sections in the order they are written, with how each is introduced. A
# single-line section reads "Label: text"; a list section is a heading and bullets.
_SECTIONS: tuple[tuple[str, str, bool], ...] = (
    ("goal", "Goal", True),
    ("focus", "Focus", True),
    ("conventions", "Conventions and constraints", False),
    ("current", "Question being answered now", True),
    ("open", "Open questions", False),
    ("settled", "Settled questions", False),
    ("facts", "Established, oldest first", False),
    ("memory", "From memory", False),
)


@dataclass
class Question:
    label: str
    text: str
    answer: str | None = None


@dataclass
class Fact:
    text: str
    unconfirmed: bool = False


@dataclass
class BriefState:
    """Everything a brief can say. Empty parts are left out of the text."""
    goal: str | None = None
    status: str | None = None
    focus: str | None = None
    conventions: list[str] = field(default_factory=list)
    current_question: str | None = None
    open_questions: list[Question] = field(default_factory=list)       # oldest first
    settled_questions: list[Question] = field(default_factory=list)    # oldest first
    facts: list[Fact] = field(default_factory=list)                    # oldest first
    memory: list[str] = field(default_factory=list)                    # most relevant first


@dataclass
class Brief:
    text: str
    tokens: int
    budget: int
    # How many items of each kind were dropped to fit.
    dropped: dict[str, int] = field(default_factory=dict)
    # Whether anything kept had to be shortened, and whether the brief still
    # does not fit (only when the never-dropped parts alone are over budget).
    shortened: bool = False
    over_budget: bool = False


@dataclass
class _Line:
    section: str
    text: str


def _lines(state: BriefState) -> list[_Line]:
    out: list[_Line] = []
    goal = state.goal
    if goal and state.status:
        goal = f"{goal} (status: {state.status})"
    for section, value in (("goal", goal), ("focus", state.focus), ("current", state.current_question)):
        if value and value.strip():
            out.append(_Line(section, " ".join(value.split())))
    out += [_Line("conventions", " ".join(c.split())) for c in state.conventions if c and c.strip()]
    out += [_Line("open", f"{q.label}: {' '.join(q.text.split())}") for q in state.open_questions]
    for q in state.settled_questions:
        said = f" -> {' '.join(q.answer.split())}" if q.answer else ""
        out.append(_Line("settled", f"{q.label}: {' '.join(q.text.split())}{said}"))
    for f in state.facts:
        out.append(_Line("facts", " ".join(f.text.split()) + (" (unconfirmed)" if f.unconfirmed else "")))
    out += [_Line("memory", " ".join(m.split())) for m in state.memory if m and m.strip()]
    return out


def render(lines: list[_Line]) -> str:
    """The brief's text for these lines. Empty when there are none."""
    if not lines:
        return ""
    parts = [HEADER]
    for section, label, single in _SECTIONS:
        mine = [ln.text for ln in lines if ln.section == section]
        if not mine:
            continue
        if single:
            parts.append(f"{label}: {mine[0]}")
        else:
            parts.append(f"{label}:\n" + "\n".join(f"- {t}" for t in mine))
    return "\n".join(parts)


def _drop_one(lines: list[_Line], section: str, *, oldest_first: bool, keep: int) -> bool:
    """Remove one line of a section, the first or the last, leaving at least
    `keep` of it. False when nothing more can go."""
    idx = [i for i, ln in enumerate(lines) if ln.section == section]
    if len(idx) <= keep:
        return False
    lines.pop(idx[0] if oldest_first else idx[-1])
    return True


def build(state: BriefState, *, budget_tokens: int | None = None) -> Brief:
    """The brief for `state`, within `budget_tokens` (`drift.brief_tokens` when unset)."""
    from ..settings import tunables

    budget = int(budget_tokens if budget_tokens is not None else tunables.get("drift.brief_tokens"))
    chars_per_token = float(tunables.get("context.chars_per_token"))
    limit = int(budget * chars_per_token)

    lines = _lines(state)
    dropped = {"facts": 0, "settled": 0, "memory": 0, "open": 0}

    def over() -> bool:
        return len(render(lines)) > limit

    # The order the spec gives: the oldest facts, then settled questions, then
    # memory (least relevant first, as it arrives most relevant first). Open
    # questions go only after those three are gone, and the newest of them
    # stays: a brief with no question left would lose what the reply has to answer.
    steps = (("facts", True, 0), ("settled", True, 0), ("memory", False, 0), ("open", True, 1))
    for section, oldest_first, keep in steps:
        while over() and _drop_one(lines, section, oldest_first=oldest_first, keep=keep):
            dropped[section] += 1

    shortened = False
    while over():
        # What is left is never dropped, so shorten it: the longest line gives
        # up the excess, down to a floor.
        longest = max(lines, key=lambda ln: len(ln.text), default=None)
        if longest is None or len(longest.text) <= _MIN_KEEP:
            break
        excess = len(render(lines)) - limit
        new_length = max(_MIN_KEEP, len(longest.text) - excess)
        longest.text = longest.text[: new_length - len(_ELLIPSIS)].rstrip() + _ELLIPSIS
        shortened = True

    text = render(lines)
    return Brief(text=text, tokens=_tokens(text, chars_per_token), budget=budget,
                 dropped={k: v for k, v in dropped.items() if v},
                 shortened=shortened, over_budget=len(text) > limit)


def _tokens(text: str, chars_per_token: float) -> int:
    return max(1, int(len(text) / chars_per_token)) if text else 0


# ── from a conversation's state ──────────────────────────────────────────────
def state_from_session(ctx, *, focus: str | None = None, conventions: list[str] | None = None,
                       current_question: str | None = None,
                       memory: list[str] | None = None) -> BriefState:
    """A session context (cognition/session.py) read as a BriefState.

    Question labels are positions in the session's question list, which only
    grows, so Q3 is Q3 for as long as the conversation lasts, whatever has been
    answered or dropped from the brief since. Unconfirmed assumptions are
    written with the facts, marked as such, in the order they were noted."""
    from .session import NOT_STARTED

    open_q: list[Question] = []
    settled: list[Question] = []
    for i, q in enumerate(ctx.open_questions):
        question = Question(f"Q{i + 1}", q["text"], q.get("answer"))
        (settled if q["resolved"] else open_q).append(question)

    noted = [(f["turn"], Fact(f["text"])) for f in ctx.working_facts]
    noted += [(a["turn"], Fact(a["text"], unconfirmed=True)) for a in ctx.assumptions if not a["confirmed"]]
    noted.sort(key=lambda pair: pair[0])      # stable: facts before assumptions of the same turn

    return BriefState(
        goal=ctx.goal, status=ctx.task_state if ctx.task_state != NOT_STARTED else None,
        focus=focus, conventions=list(conventions or []), current_question=current_question,
        open_questions=open_q, settled_questions=settled, facts=[f for _, f in noted],
        memory=list(memory or []))


def for_session(ctx, *, budget_tokens: int | None = None, **parts) -> Brief:
    """The brief for a conversation's session context. `parts` are the optional
    focus, conventions, current_question and memory of `state_from_session`."""
    return build(state_from_session(ctx, **parts), budget_tokens=budget_tokens)
