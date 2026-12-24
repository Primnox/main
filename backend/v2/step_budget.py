"""How many tool steps a question looks like it needs: 1, 2, 4 or 8.

The scheduler asks it for one thing, how early a turn's tool results are
compacted. Steps are what a turn costs. Billed tokens for one task in
Primnox's own benchmark, at more and more steps:

    steps   no cache   cached
      1          350      353
      2          848      842
      4        2,283    1,905
      8        7,032    4,376

Eight steps cost twenty times one step, not eight times, because each step
carries every earlier result forward.
"""

from __future__ import annotations

import re

_SIMPLE = re.compile(
    r"^\s*(what|who|where|when|which)\s+(is|are|was|does|do)\b|^\s*(define|explain)\b", re.I
)
_MULTI_STEP = re.compile(
    r"\brefactor\b|\bmigrate\b|\brewrite\b|\bacross the (codebase|repo|project)\b"
    r"|\bevery (file|module|test)\b|\ball the (files|modules|tests)\b|\bend[- ]to[- ]end\b"
    r"|\bthen\b.*\band\b",
    re.I,
)
_ACTION = re.compile(
    r"\b(run|deploy|install|delete|create|write|send|commit|push|fix|rename|update|implement)\b",
    re.I,
)


def predict(question: str) -> int:
    """Low when in doubt: too low costs one result's tokens, too high costs
    the difference between one step and eight on every request."""
    text = (question or "").strip()
    if not text:
        return 1
    if _MULTI_STEP.search(text):
        return 8
    if _ACTION.search(text):
        return 4     # planned, done and checked
    return 1 if _SIMPLE.match(text) else 2
