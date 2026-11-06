"""Shared study-pipeline fixtures: one known-good AVL plan and its source page.

A helper module rather than a conftest fixture because the plan is plain data
that each test mutates for its own case; importing a fresh `good_plan()` keeps
those mutations from leaking between tests.
"""
from __future__ import annotations

PAGE = ("13.2 Restoring balance. After an insertion, walk back up from the new node. "
        "The first node whose subtrees differ in height by two is where balance must be "
        "restored. If the key went into the outer side, one rotation is enough.")


def page_text(asset_id: str, page: int) -> str | None:
    return PAGE if (asset_id, page) == ("as_41", 312) else None


def good_plan() -> dict:
    """Insert 30, 20, 10: steps 0 insert 30, 1 insert 20, 2 insert 10,
    3 unbalanced at 30, 4 rotate right at 30."""
    return {
        "schema_version": 1,
        "title": "AVL rotations",
        "level": "beginner",
        "concepts": ["AVL tree", "balance factor", "rotation"],
        "engine": {"name": "avl", "params": {},
                   "ops": [{"op": "insert", "args": {"key": k}} for k in (30, 20, 10)]},
        "beats": [
            {"steps": [0, 2], "say": "We insert 30, then 20, then 10.",
             "draw": [{"id": "note", "shape": "callout", "text": "Each new key goes left"}],
             "connect": [{"from": "note", "to": "n10", "label": ""}],
             "highlight": ["n10"], "sources": [], "predict": None, "defines": []},
            {"steps": [3, 3], "say": "Node 30 is now out of balance.",
             "draw": [], "connect": [], "highlight": ["n30"],
             "sources": [{"asset_id": "as_41", "page": 312,
                          "quote": "The first node whose subtrees differ in height by two"}],
             "predict": {"question": "Which move fixes 30?",
                         "choices": [{"text": "Rotate right at 30",
                                      "expect": {"kind": "rotate_right", "at": 30}},
                                     {"text": "Rotate left at 30",
                                      "expect": {"kind": "rotate_left", "at": 30}}],
                         "answer": 0},
             "defines": []},
            {"steps": [4, 4], "say": "Rotate right at 30, and 20 moves up.",
             "draw": [], "connect": [], "highlight": ["n20"], "sources": [],
             "predict": None, "defines": []},
        ],
    }
