"""Cognition: the Memory Conflict Engine.

Uses the exact word-overlap similarity `memory/service.py` already uses
(Jaccard on lowercased word sets) so these tests reflect what actually
happens when this is wired into `remember()`, not an idealized similarity
function nobody runs.
"""
from __future__ import annotations

import re

from primnox2.cognition.conflict import CONFLICT_FLOOR, resolve

_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def test_an_unrelated_memory_is_just_new():
    result = resolve(
        "I use Postgres for the database",
        [{"id": "m1", "text": "my favorite color is blue"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "new"
    assert result.superseded_ids == []


def test_a_plausible_update_supersedes_the_old_memory():
    """The exact motivating case: a preference that changed."""
    result = resolve(
        "I switched to Rust for this project",
        [{"id": "m1", "text": "I prefer Rust for this project"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "supersede"
    assert result.superseded_ids == ["m1"]


def test_a_near_identical_restatement_is_left_to_the_duplicate_check():
    """remember()'s own duplicate check runs BEFORE this and short-circuits
    on an exact restatement — this module must not re-flag what scores at
    or above that same threshold as a conflict, or a duplicate would
    "supersede" an identical copy of itself."""
    result = resolve(
        "I prefer Rust for this project",
        [{"id": "m1", "text": "I prefer Rust for this project"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "new"
    assert result.superseded_ids == []


def test_a_weak_coincidental_overlap_does_not_conflict():
    result = resolve(
        "I use a MacBook",
        [{"id": "m1", "text": "I use Postgres for storage"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "new"


def test_multiple_similar_memories_all_get_superseded():
    result = resolve(
        "the project's database is SQLite now",
        [
            {"id": "m1", "text": "the project's database is Postgres"},
            {"id": "m2", "text": "the project's database is MySQL"},
            {"id": "m3", "text": "my favorite food is pizza"},
        ],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "supersede"
    assert set(result.superseded_ids) == {"m1", "m2"}


def test_the_conflict_floor_is_a_real_boundary():
    """Score exactly at the floor counts as a conflict; just under it does not
    — confirms the comparison is inclusive on the low end, matching how a
    real word-overlap score would land on either side by chance."""
    assert CONFLICT_FLOOR == 0.5

    def fixed_low(a, b):
        return 0.49

    def fixed_at_floor(a, b):
        return 0.5

    low = resolve("x", [{"id": "m1", "text": "y"}], similarity=fixed_low, duplicate_threshold=0.85)
    at_floor = resolve("x", [{"id": "m1", "text": "y"}], similarity=fixed_at_floor, duplicate_threshold=0.85)
    assert low.action == "new"
    assert at_floor.action == "supersede"


def test_two_facts_about_different_tools_are_not_a_conflict():
    """Regression guard for the real boundary that set CONFLICT_FLOOR: these
    two sentences share only stopwords ("I", "use", "for", "the") and score
    0.4 — a floor of 0.35 would have superseded "Postgres for the main
    database" the moment "Redis for the job queue" was remembered, even
    though a user can use both for different things. Mirrors
    test_memory.py::test_similar_but_different_facts_are_both_kept, which
    only checks the row count survives; this checks the ACTION is right,
    not just that nothing got deleted (this module never deletes rows)."""
    result = resolve(
        "I use Redis for the job queue",
        [{"id": "m1", "text": "I use Postgres for the main database"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert result.action == "new"
    assert result.superseded_ids == []


def test_no_candidates_is_just_new():
    result = resolve("anything", [], similarity=_similarity, duplicate_threshold=0.85)
    assert result.action == "new"
    assert result.superseded_ids == []


# ── overrides() — the many-callers form ──────────────────────────────────────
def test_overrides_collects_ids_across_multiple_new_texts():
    from primnox2.cognition.conflict import overrides

    candidates = [
        {"id": "m1", "text": "the project's database is Postgres"},
        {"id": "m2", "text": "my favorite food is pizza"},
    ]
    ids = overrides(
        ["the project's database is SQLite now", "my favorite food is sushi"],
        candidates, similarity=_similarity, duplicate_threshold=0.85,
    )
    assert ids == {"m1", "m2"}


def test_overrides_with_no_matches_is_empty():
    from primnox2.cognition.conflict import overrides

    ids = overrides(
        ["something entirely unrelated"],
        [{"id": "m1", "text": "the project's database is Postgres"}],
        similarity=_similarity, duplicate_threshold=0.85,
    )
    assert ids == set()


def test_overrides_with_no_new_texts_is_empty():
    from primnox2.cognition.conflict import overrides

    ids = overrides([], [{"id": "m1", "text": "anything"}],
                    similarity=_similarity, duplicate_threshold=0.85)
    assert ids == set()
