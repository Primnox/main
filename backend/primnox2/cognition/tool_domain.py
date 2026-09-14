"""Deterministic tool-domain classifier — per turn, which capability families
are plausibly relevant, so the ones that clearly are not don't compete for
the model's attention.

Same discipline as `cognition/router.py`: rule-based, not a model call, and
not semantic similarity. Semantic narrowing over the tool catalogue is
implemented (`tools/retrieval.py`) and measured WORSE — it concentrates
confusable tools rather than removing irrelevant ones, because near-synonym
tools are each other's nearest neighbours and survive narrowing together
(see that module, and the 2026-09-13 entry in
`.primnox/construction/predictions.md` for a second, independent
confirmation: isolating just the memory-tool cluster on its own — no
semantic ranking involved, a plain curated allowlist — also measured worse,
9/16 vs 16/16 correct on the same recall task).

So this classifier only narrows CATEGORIES that are cleanly separable from
everything else, the same shape already proven safe by `focus="desktop"`
in `tools/registry.py` (hiding non-desktop tools once a control session is
live, measured 4/10 -> 8/10). This module does the mirror case: hiding the
desktop-control tools when a turn plainly isn't about the desktop and no
session is live. It never touches the memory-tool cluster
(`recall_memory`, `recall_conversation`, `remember`, `forget_memory`,
`ask_user`) — that stays whole-catalogue-or-nothing, because isolating it is
exactly the move that was measured to backfire.
"""
from __future__ import annotations

import re

_DESKTOP_SHAPE_RE = re.compile(
    r'\b(window|desktop|screen|click|drag|scroll|taskbar|application|app|'
    r'notepad|excel|chrome|browser tab|minimize|maximize|resize|'
    r'type into|open .*\.exe)\b',
    re.IGNORECASE,
)


def wants_desktop(user_text: "str | None") -> bool:
    """Whether the turn's own words suggest desktop control, independent of
    whether a control session is already live.

    Deliberately permissive, the same asymmetry `cognition/router.py` uses:
    a false positive here costs nothing (the desktop tools simply stay
    listed alongside everything else, today's default behaviour) — a false
    negative costs a real capability going unmentioned on a turn that needed
    it. So this only ever narrows AWAY the desktop tools when there is no
    signal for them at all, never the reverse without a live session (that
    stronger signal is `tools/runtime.py::_focus()`'s job, not this one's).
    """
    return bool(user_text) and bool(_DESKTOP_SHAPE_RE.search(user_text))
