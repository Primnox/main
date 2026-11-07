"""Narration and level, on the tutor's replies (L1): which objects a reply names,
what the board has drawn or is about to draw, and the two rule checks built on them.

No model is called. Each reply is a string, each board is the AVL, stack or
search lesson Primnox ships, or a small hand-made one."""
from __future__ import annotations

import pytest

from primnox2.study import ask, lessons, narration, validate

AVL_UNIVERSE = {"n30": "30", "n20": "20", "n10": "10", "n40": "40", "n50": "50", "n35": "35"}


def named(engine, text, universe=None):
    return narration.named_objects(engine, text, universe or {})


# ── what a reply names ───────────────────────────────────────────────────────
@pytest.mark.parametrize("text,expected", [
    ("Node 40 sits to the right of 30.", {"n40"}),
    ("Key 20 moves up.", {"n20"}),
    ("The nodes 20 and 30 swap sides.", {"n20", "n30"}),
    ("Nodes 10, 20 and 30 are in a line.", {"n10", "n20", "n30"}),
    ("30's left side is two levels taller.", {"n30"}),
    ("Look at n35 and then n40.", {"n35", "n40"}),
])
def test_an_avl_reply_names_a_node_by_key_possessive_or_id(text, expected):
    assert named("avl", text) == expected


@pytest.mark.parametrize("text", [
    "The balance is +2, so the left side is two levels taller.",
    "Insert 25 and watch what happens.",
    "That is the key idea: keep the heights close.",
    "A search then takes about n log n steps in the worst case.",
])
def test_numbers_that_are_not_nodes_are_not_names(text):
    assert named("avl", text) == set()


def test_a_singular_node_takes_one_key_so_a_following_count_is_not_a_node():
    assert named("avl", "Node 30, 2 levels taller on the left, is out of balance.") == {"n30"}


@pytest.mark.parametrize("engine", ["sorting", "search", "linear"])
def test_an_array_reply_names_a_cell_by_position(engine):
    assert named(engine, "Position 7 holds 56, and positions 5 and 6 are left.") == {"i7", "i5", "i6"}
    assert named(engine, "Look at the cell at index 3.") == {"i3"}


def test_a_search_reply_names_a_pointer_by_its_name():
    assert named("search", "Move the lo pointer up; the mid pointer is at 4.") == {"p:lo", "p:mid"}
    assert named("search", "The middle of the range is 16.") == set()


def test_a_maths_reply_names_a_line_of_the_working_by_its_number():
    assert named("maths", "Line 3 comes from line 2 by dividing both sides.") == {"f:2", "f:1"}


def test_a_diagram_reply_names_a_part_by_its_label_when_the_lesson_has_one():
    universe = {"d:cache": "Cache", "d:db": "Database", "d:app": "App", "d:a": "A"}
    assert named("diagram", "Then the cache keeps hot data near the app.", universe) == {"d:cache", "d:app"}
    assert named("diagram", "A cached copy is faster.", universe) == set()      # a word, not the part
    assert named("diagram", "That is a database call.", universe) == {"d:db"}


def test_an_id_written_out_is_a_name_on_any_engine():
    assert named("graph", "Visit v:b next, then v:c.", {"v:b": "b", "v:c": "c"}) == {"v:b", "v:c"}
    assert named(None, "Look at d:cache.", {"d:cache": "Cache"}) == {"d:cache"}


def test_a_word_that_is_only_shaped_like_an_id_is_not_a_name():
    # A note's id is a plain word the model chose; "note" and "engine" in prose are just words.
    assert named(None, "A note about the engine.", {"note": "x", "engine": "y", "ellipsis": "…"}) == set()


# ── the board knows what is drawn, what is next and what is later ────────────
@pytest.fixture(scope="module")
def avl():
    return lessons.create("AVL rotations", quick=True)["lesson"]


def test_at_the_rotation_after_the_third_insert_n40_is_the_next_object_to_be_drawn(avl):
    board = ask.board_at(avl, 3)
    assert board.seen >= {"n10", "n20", "n30"} and "n40" not in board.seen
    assert board.upcoming == {"n40"}
    assert {"n50", "n35"} <= board.later and "n40" not in board.later
    assert set(AVL_UNIVERSE) <= set(board.universe)


def test_what_was_drawn_at_an_earlier_step_still_counts_as_drawn(avl):
    board = ask.board_at(avl, 5)
    assert {"n10", "n20", "n30", "n40", "n50"} <= board.seen and board.upcoming == set()


def test_how_far_ahead_counts_as_about_to_be_drawn_is_a_tunable(avl, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_DRIFT_NARRATION_LOOKAHEAD", "0")
    assert ask.board_at(avl, 3).upcoming == set()
    monkeypatch.setenv("PRIMNOX2_DRIFT_NARRATION_LOOKAHEAD", "2")
    board = ask.board_at(avl, 3)
    assert set(board.upcoming) == {"n40", "n50"} and "n50" not in board.later


def test_the_board_remembers_the_terms_the_lesson_has_explained_so_far():
    plan_beat = lambda i, defines: {"index": i, "beat": {"say": "s", "defines": defines, "steps": [i, i]},
                                    "frames": [{"objects": [{"id": "n30", "kind": "engine", "text": "30"}]}]}
    lesson = {"title": "t", "level": "beginner", "beats": [plan_beat(0, ["invariant"]), plan_beat(1, []),
                                                           plan_beat(2, ["amortized"])]}
    assert ask.board_at(lesson, 1).defined == ["invariant"]


# ── the narration rule on a real reply ───────────────────────────────────────
def checks(board, answer, question="why?", selected=("n30",), refers=("n30",), on_topic=True):
    data = {"answer": answer, "on_topic": on_topic, "refers_to": list(refers)}
    return {r.check: r for r in ask.checks_for(board, question, list(selected), data, 90)}


def test_naming_the_object_the_next_step_draws_passes_every_check(avl):
    board = ask.board_at(avl, 3)
    out = checks(board, "20 moves up and 30 drops down; next we insert node 40 on the right.")
    assert not [r for r in out.values() if r.failed], {k: v.detail for k, v in out.items()}
    assert out["narration"].passed is True


def test_the_number_of_an_object_about_to_be_drawn_is_not_an_invented_number(avl):
    out = checks(ask.board_at(avl, 3), "Next comes 40.")
    assert out["grounded"].passed is True


def test_what_the_next_step_draws_is_named_by_id_never_by_its_label():
    """The label of a maths line is the next result, which a prediction may still be waiting for."""
    board = ask.Board(title="t", level="detailed", caption="Divide both sides by 3.", steps_so_far=["3x = 12"],
                      objects=[{"id": "f:0", "kind": "engine", "text": "3x = 12"}], engine="maths", state=None,
                      seen={"f:0"}, upcoming={"f:1"}, universe={"f:0": "3x = 12", "f:1": "x = 487"})
    prompt = ask.messages(board, "what is x?", [], 90)[1]["content"]
    assert "f:1" in prompt.split("Coming next")[1] and "487" not in prompt
    assert checks(board, "So x is 487.", selected=(), refers=())["grounded"].failed


def test_naming_an_object_the_lesson_draws_later_fails_and_says_it_comes_later(avl):
    out = checks(ask.board_at(avl, 3), "Node 35 will end up below 40.")
    r = out["narration"]
    assert r.failed and "later in the lesson" in r.detail
    assert r.detail.startswith("The answer names n35, which is not drawn")   # 40 is allowed, so only 35 is named
    assert "n40" in r.detail.split("next step draws")[1]                     # and it is what to say instead


def test_naming_an_object_that_is_not_in_the_lesson_fails_and_says_so(avl):
    r = checks(ask.board_at(avl, 2), "Node 7 would be the new root.")["narration"]
    assert r.failed and "n7" in r.detail and "not part of this lesson" in r.detail
    assert checks(ask.board_at(avl, 2), "Node 7 would be the new root.")["grounded"].passed is True


def test_the_reply_may_name_what_the_learner_named_themselves(avl):
    out = checks(ask.board_at(avl, 2), "Node 45 would go right of 30.", question="what if I add node 45?")
    assert out["narration"].passed is True


def test_a_reply_that_names_nothing_is_not_checked_for_names(avl):
    assert checks(ask.board_at(avl, 2), "The left side is taller, so the tree leans.")["narration"].passed is True


def test_a_reply_marked_off_topic_is_not_checked_for_names(avl):
    out = checks(ask.board_at(avl, 2), "Node 7 is outside this lesson.", on_topic=False, selected=(), refers=())
    assert out["narration"].passed is None and not out["narration"].failed     # not checked, not passed


def test_a_position_inside_the_ellipsis_counts_as_drawn():
    objects = [{"id": f"i{k}", "kind": "engine", "text": str(k)} for k in (0, 1, 2, 98, 99)]
    objects.append({"id": "ellipsis", "kind": "engine", "text": "…"})
    board = ask.Board(title="t", level="beginner", caption="c", steps_so_far=["s"], objects=objects,
                      engine="sorting", state=None, seen={o["id"] for o in objects},
                      universe={f"i{k}": str(k) for k in range(100)})
    inside = checks(board, "Position 50 is somewhere in the middle.", selected=(), refers=())
    outside = checks(board, "Position 150 is beyond the end.", selected=(), refers=())
    assert inside["narration"].passed is True
    assert outside["narration"].failed


# ── the level rule on a real reply ───────────────────────────────────────────
def test_a_beginner_reply_that_leans_on_a_term_it_does_not_explain_fails(avl):
    r = checks(ask.board_at(avl, 2), "Rotations keep lookups logarithmic.")["level"]
    assert r.failed and "logarithmic" in r.detail and "explain" in r.detail


def test_a_beginner_reply_that_explains_the_term_in_the_same_sentence_passes(avl):
    out = checks(ask.board_at(avl, 2), "Rotations keep lookups logarithmic (the work grows by one step "
                                      "each time the tree doubles).")
    assert out["level"].passed is True


def test_a_term_the_learner_used_is_theirs_to_hear_back(avl):
    out = checks(ask.board_at(avl, 2), "Yes, the cost is amortized.", question="is the cost amortized?")
    assert out["level"].passed is True


def test_a_detailed_lesson_may_use_the_terms():
    lesson = lessons.create("AVL rotations", depth="detailed", quick=True)["lesson"]
    r = checks(ask.board_at(lesson, 2), "Rotations keep lookups logarithmic.")["level"]
    assert r.passed is None and not r.failed


def test_a_term_the_lesson_has_already_explained_is_not_new():
    lesson = {"title": "t", "level": "beginner", "beats": [
        {"index": 0, "beat": {"say": "s", "defines": ["logarithmic"], "steps": None},
         "frames": [{"objects": [{"id": "n30", "kind": "engine", "text": "30"}]}]},
        {"index": 1, "beat": {"say": "s", "defines": [], "steps": None},
         "frames": [{"objects": [{"id": "n30", "kind": "engine", "text": "30"}]}]}]}
    assert checks(ask.board_at(lesson, 1), "That keeps it logarithmic.", selected=(), refers=())["level"].passed is True


def test_the_tutor_and_the_lesson_validator_read_the_same_glossary():
    assert validate.glossary("beginner") == validate.ADVANCED_TERMS
    assert validate.glossary("detailed") == ()


# ── the prompt says what may be named, and which terms to explain ────────────
def test_the_prompt_lists_what_comes_next_and_tells_the_model_to_name_nothing_else(avl):
    msgs = ask.messages(ask.board_at(avl, 3), "what next?", [], 90)
    assert "Coming next" in msgs[1]["content"] and "n40" in msgs[1]["content"].split("Coming next")[1]
    assert "not drawn yet" in msgs[0]["content"]


def test_a_beginner_prompt_lists_the_terms_to_explain_and_a_detailed_one_does_not(avl):
    beginner = ask.messages(ask.board_at(avl, 2), "why?", [], 90)[0]["content"]
    detailed_lesson = lessons.create("AVL rotations", depth="detailed", quick=True)["lesson"]
    detailed = ask.messages(ask.board_at(detailed_lesson, 2), "why?", [], 90)[0]["content"]
    assert "logarithmic" in beginner and "logarithmic" not in detailed
