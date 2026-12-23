"""The Cognitive Router — per turn, before retrieval runs: which domains are
even in scope.

Deliberately NOT a model call. Asking an LLM "should this turn search the
codebase?" costs a full round trip on every single turn, for a question that
does not need reasoning to answer — and it would hand the exact judgement
this whole package exists to take away from the model right back to it (see
`cognition/__init__.py`). This is a fast, deterministic, rule-based
classifier instead: cheaper, and — because it is code, not a generation —
inspectable and testable in a way "the model decided" never is.

This is intentionally the coarse half of the defense, not the only half.
`knowledge.query()` (privacy/mirror.py-style stopwords + a match-count
ceiling) still does the fine-grained rejection inside the corpus domain
itself — a message containing "files" can legitimately open the corpus
domain here and still come back empty from `knowledge.query()`, because
"files" alone was never specific enough to seed anything there either. The
router's job is narrower: don't spend a corpus lookup on a turn that gives
no signal it wants one, and make WHY a domain was or wasn't in scope
something a later turn (or a developer) can ask about — not guess at.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# The domains `context/service.py::_retrieve()` currently has sources for.
# `user_memory`, `conversation`, `session` and `documents` are granted
# unconditionally below — see the note on that in `route()` — so this list
# exists mainly to give `corpus` something to be checked against, and to be
# the one place a sixth domain gets added when a sixth source does.
DOMAINS = {"user_memory", "conversation", "session", "documents", "corpus"}

# Signals that a turn is plausibly ABOUT code or this project, not just
# passing through an everyday word that happens to also be a common
# substring in source. Deliberately permissive — false positives here cost
# one wasted (and still separately gated) corpus lookup; false negatives
# cost a real answer the corpus domain could have given. See the module
# docstring for why that asymmetry is fine: this is the coarse filter, not
# the only one.
_CODE_SHAPE_RE = re.compile(
    r'[a-z_][0-9]*\(\)'              # a call shape, by its end: foo(), f2()
    r'|\b[a-z_][a-z0-9_]{2,}_[a-z0-9_]+\b'  # snake_case identifiers
    r'|\.[a-z]{1,4}\b'               # a file extension: .py .ts .tsx .md
    r'|`[^`]+`',                     # an inline code span
    re.IGNORECASE,
)

_CODE_TERMS = {
    "function", "class", "method", "module", "import", "codebase", "repo",
    "repository", "implementation", "bug", "error", "exception", "traceback",
    "stack trace", "code", "source", "commit", "branch", "pull request",
    "endpoint", "api", "database", "schema", "query", "variable", "parameter",
    "return", "async", "await", "decorator", "interface", "component",
    "knowledge graph", "the graph",
}


@dataclass
class RoutingDecision:
    domains: set[str]
    reason: str


def route(user_text: str) -> RoutingDecision:
    """Which domains this turn's retrieval is allowed to touch.

    `user_memory`, `conversation`, `session` and `documents` are granted
    every turn, unconditionally — restricting them would need the same kind
    of intent signal `corpus` is checked for below, and none of the four has
    this bug's failure mode to begin with: memory is small and injected
    whole (see the note in `_retrieve()`), the conversation graph is, by
    construction, already scoped to the one conversation it came from,
    session context (cognition/session.py) is smaller still — a goal, a
    handful of open questions, a handful of working facts — and `documents`
    (assets/service.py::search_conversation()) is scoped to assets attached
    somewhere in THIS conversation specifically, the same reasoning that
    keeps `conversation` safe. `corpus` is the only domain that can pull in
    content from OUTSIDE what this
    conversation or this user already established, which is exactly what
    went wrong.
    """
    domains = {"user_memory", "conversation", "session", "documents"}
    text = user_text.lower()

    if _CODE_SHAPE_RE.search(user_text):
        domains.add("corpus")
        return RoutingDecision(domains, "code-shaped token in the message (call, identifier, "
                                        "extension, or inline code span)")

    for term in _CODE_TERMS:
        if term in text:
            domains.add("corpus")
            return RoutingDecision(domains, f"mentions {term!r}")

    return RoutingDecision(domains, "no code/project signal — corpus stays out of scope")
