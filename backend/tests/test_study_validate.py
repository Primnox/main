"""Plan schema, shape library and validator (plan tasks 5-7).

The validator is the gate between what Gemma writes and what a learner sees.
Each rule gets a crafted bad plan and an assertion on the exact repair message,
because that message is sent back to the model verbatim: a vague one ("invalid
plan") gets the same mistake back, a precise one ("beat 2 highlights n99, which
is not drawn; drawn objects are n10, n20, n30") gets it fixed.
"""
from __future__ import annotations

import copy

import pytest

from primnox2.study import plan_schema, shapes, validate
from study_fixtures import PAGE, good_plan, page_text  # noqa: F401

def errors(report, rule=None):
    return [f for f in report.findings if f.severity == "error" and (rule is None or f.rule == rule)]


def check(plan, **kw):
    kw.setdefault("page_text", page_text)
    return validate.validate(plan, **kw)


# ── schema (task 5) ──────────────────────────────────────────────────────────
def test_a_good_plan_parses_and_validates_clean():
    report = check(good_plan())
    assert report.ok, [f.message for f in report.findings]
    assert len(report.steps) == 5
    assert [len(b) for b in report.beat_steps] == [3, 1, 1]


def test_the_schema_is_a_json_schema_object_for_the_model():
    schema = plan_schema.PLAN_SCHEMA
    assert schema["type"] == "object" and "beats" in schema["properties"]
    assert {"type", "properties"} <= set(plan_schema.BEAT_SCHEMA)


def test_a_plan_missing_its_beats_is_a_schema_error():
    plan = good_plan()
    del plan["beats"]
    report = check(plan)
    assert not report.ok and errors(report, "schema")
    assert "beats" in errors(report, "schema")[0].message


def test_a_beat_without_narration_is_a_schema_error():
    plan = good_plan()
    plan["beats"][1]["say"] = "   "
    report = check(plan)
    assert any("beat 2" in f.message.lower() and "say" in f.message for f in errors(report, "schema"))


def test_a_newer_schema_version_is_refused():
    plan = good_plan()
    plan["schema_version"] = 99
    assert errors(check(plan), "schema")


# ── shapes (task 6) ──────────────────────────────────────────────────────────
def test_every_engine_has_shapes_and_object_ids():
    from primnox2.study import engines
    for name in engines.NAMES:
        assert shapes.ENGINE_SHAPES[name], name


def test_engine_object_ids_follow_the_renderer_convention():
    state = {"tree": {"key": 20, "left": {"key": 10, "left": None, "right": None},
                      "right": None}, "balance": {}}
    assert shapes.engine_object_ids("avl", state) == {"n20", "n10"}
    assert shapes.engine_object_ids("sorting", {"array": [5, 6]}) == {"i0", "i1"}
    assert shapes.engine_object_ids("graph", {"nodes": ["a", "b"]}) == {"v:a", "v:b"}


def test_an_unknown_shape_is_named_with_the_ones_that_exist():
    plan = good_plan()
    plan["beats"][0]["draw"][0]["shape"] = "hexagon"
    found = errors(check(plan), "shape")
    assert found and "hexagon" in found[0].message and "callout" in found[0].message


def test_a_drawn_id_that_looks_like_an_engine_id_is_refused():
    plan = good_plan()
    plan["beats"][0]["draw"][0]["id"] = "n99"
    assert errors(check(plan), "shape")


def test_a_duplicate_drawn_id_is_refused():
    plan = good_plan()
    plan["beats"][2]["draw"] = [{"id": "hint", "shape": "label", "text": "once"},
                                {"id": "hint", "shape": "label", "text": "twice"}]
    assert errors(check(plan), "shape")


# ── engine and step coverage (task 7) ────────────────────────────────────────
def test_an_illegal_engine_op_carries_the_engine_message():
    plan = good_plan()
    plan["engine"]["ops"].append({"op": "insert", "args": {"key": 30}})
    found = errors(check(plan), "engine")
    assert found and "30 is already in the tree" in found[0].message


def test_an_unknown_engine_is_refused():
    plan = good_plan()
    plan["engine"]["name"] = "physics"
    assert errors(check(plan), "engine")


def test_step_ranges_must_not_run_past_the_trace():
    plan = good_plan()
    plan["beats"][2]["steps"] = [4, 9]
    found = errors(check(plan), "steps")
    assert found and "5 steps" in found[0].message


def test_step_ranges_must_run_in_order_without_overlap():
    plan = good_plan()
    plan["beats"][1]["steps"] = [2, 3]
    assert errors(check(plan), "steps")


def test_a_skipped_step_is_a_warning_not_an_error():
    plan = good_plan()
    plan["beats"][0]["steps"] = [0, 1]          # step 2 (insert 10) is never shown
    plan["beats"][0]["highlight"] = ["n20"]     # so only 30 and 20 exist by this beat
    plan["beats"][0]["connect"][0]["to"] = "n20"
    report = check(plan)
    assert report.ok
    assert any(f.rule == "steps" and f.severity == "warning" for f in report.findings)


# ── references ───────────────────────────────────────────────────────────────
def test_highlighting_something_not_drawn_names_what_is_drawn():
    plan = good_plan()
    plan["beats"][2]["highlight"] = ["n99"]
    found = errors(check(plan), "reference")
    assert found and "n99" in found[0].message and "n20" in found[0].message


def test_connecting_to_an_object_drawn_later_is_refused():
    plan = good_plan()
    plan["beats"][0]["connect"] = [{"from": "note", "to": "later", "label": ""}]
    plan["beats"][2]["draw"] = [{"id": "later", "shape": "label", "text": "x"}]
    assert errors(check(plan), "reference")


def test_a_node_that_exists_only_after_its_insert_cannot_be_highlighted_before_it():
    plan = good_plan()
    plan["engine"]["ops"] = [{"op": "insert", "args": {"key": 30}},
                             {"op": "insert", "args": {"key": 20}}]
    plan["beats"] = [
        {"steps": [0, 0], "say": "Insert 30.", "draw": [], "connect": [],
         "highlight": ["n20"], "sources": [], "predict": None, "defines": []},
        {"steps": [1, 1], "say": "Insert 20.", "draw": [], "connect": [],
         "highlight": ["n20"], "sources": [], "predict": None, "defines": []},
    ]
    found = errors(check(plan), "reference")
    assert len(found) == 1 and found[0].beat == 1


# ── citations ────────────────────────────────────────────────────────────────
def test_a_quote_that_is_not_on_the_page_is_refused():
    plan = good_plan()
    plan["beats"][1]["sources"][0]["quote"] = "AVL trees were invented in 1962 by two scientists"
    found = errors(check(plan), "citation")
    assert found and "p.312" in found[0].message


def test_a_quote_matches_regardless_of_spacing_and_case():
    plan = good_plan()
    plan["beats"][1]["sources"][0]["quote"] = "the FIRST node   whose subtrees\ndiffer in height"
    assert check(plan).ok


def test_citing_a_page_with_no_source_material_is_refused():
    report = validate.validate(good_plan(), page_text=None)
    found = errors(report, "citation")
    assert found and "no source material" in found[0].message


def test_a_too_short_quote_cannot_prove_anything():
    plan = good_plan()
    plan["beats"][1]["sources"][0]["quote"] = "the"
    assert errors(check(plan), "citation")


# ── narration and level ──────────────────────────────────────────────────────
def test_a_caption_over_the_word_limit_is_refused():
    plan = good_plan()
    plan["beats"][0]["say"] = " ".join(["word"] * 60)
    found = errors(check(plan, max_words=40), "narration")
    assert found and "60 words" in found[0].message and "40" in found[0].message


def test_a_beginner_lesson_must_explain_advanced_terms():
    plan = good_plan()
    plan["beats"][0]["say"] = "Insertion is amortized constant time."
    assert errors(check(plan), "level")
    plan["beats"][0]["defines"] = ["amortized"]
    assert not errors(check(plan), "level")


def test_a_detailed_lesson_may_use_advanced_terms():
    plan = good_plan()
    plan["level"] = "detailed"
    plan["beats"][0]["say"] = "Insertion is amortized constant time."
    assert not errors(check(plan), "level")


# ── predictions ──────────────────────────────────────────────────────────────
def test_a_prediction_whose_answer_the_engine_does_not_do_is_refused():
    plan = good_plan()
    plan["beats"][1]["predict"]["answer"] = 1
    found = errors(check(plan), "predict")
    assert found and "rotate_right" in found[0].message


def test_a_distractor_that_is_also_correct_is_refused():
    plan = good_plan()
    plan["beats"][1]["predict"]["choices"][1]["expect"] = {"kind": "rotate_right", "at": 30}
    assert errors(check(plan), "predict")


def test_a_prediction_on_the_last_beat_has_nothing_to_reveal():
    plan = good_plan()
    plan["beats"][2]["predict"] = copy.deepcopy(plan["beats"][1]["predict"])
    assert errors(check(plan), "predict")


def test_a_prediction_without_engine_checkable_answers_is_refused():
    plan = good_plan()
    for c in plan["beats"][1]["predict"]["choices"]:
        c["expect"] = None
    assert errors(check(plan), "predict")


def test_an_answer_index_out_of_range_is_refused():
    plan = good_plan()
    plan["beats"][1]["predict"]["answer"] = 5
    assert errors(check(plan), "predict")


# ── lessons without an engine ────────────────────────────────────────────────
def test_a_plan_without_an_engine_uses_library_shapes_only():
    plan = {"schema_version": 1, "title": "What a hash function does", "level": "beginner",
            "concepts": ["hash function"], "engine": None,
            "beats": [{"steps": None, "say": "A hash function turns a key into a slot number.",
                       "draw": [{"id": "key", "shape": "box", "text": "key"},
                                {"id": "slot", "shape": "box", "text": "slot 3"}],
                       "connect": [{"from": "key", "to": "slot", "label": "hash"}],
                       "highlight": ["slot"], "sources": [], "predict": None, "defines": []}]}
    report = check(plan)
    assert report.ok, [f.message for f in report.findings]
    assert report.steps == [] and report.beat_steps == [[]]


def test_a_no_engine_plan_cannot_claim_engine_steps():
    plan = good_plan()
    plan["engine"] = None
    assert errors(check(plan), "steps")


def test_findings_say_which_beat_they_are_about():
    plan = good_plan()
    plan["beats"][2]["highlight"] = ["n99"]
    found = errors(check(plan), "reference")
    assert found[0].beat == 3 and found[0].message.startswith("Beat 3")


# ── notes last one beat ──────────────────────────────────────────────────────
def test_a_note_is_wiped_after_its_beat_so_a_later_beat_cannot_point_at_it():
    plan = good_plan()
    plan["beats"][1]["highlight"] = ["note"]
    report = validate.validate(plan, page_text=page_text)
    assert any(f.rule == "reference" and f.beat == 2 and "note" in f.message
               for f in report.findings), report.findings


def test_a_box_stays_on_the_board_for_later_beats():
    plan = good_plan()
    plan["beats"][0]["draw"].append({"id": "rule", "shape": "box", "text": "Balance is left minus right"})
    plan["beats"][1]["highlight"] = ["rule"]
    report = validate.validate(plan, page_text=page_text)
    assert report.ok, report.findings


# ── a source card is never model prose ───────────────────────────────────────
def test_a_plan_cannot_draw_its_own_source_card():
    plan = good_plan()
    plan["beats"][1]["draw"] = [{"id": "book", "shape": "source_card",
                                 "text": "Knuth p.451: 'AVL trees never need more than two rotations.'"}]
    report = validate.validate(plan, page_text=page_text)
    assert not report.ok
    assert any(f.rule == "shape" and "source_card" in f.message for f in report.findings)


@pytest.mark.parametrize("shape", ["box", "label"])
def test_a_plan_cannot_redraw_an_engine_object_as_a_box_or_label(shape):
    plan = good_plan()
    plan["beats"][0]["draw"].append({"id": "node_10", "shape": shape, "text": " 10 "})
    report = validate.validate(plan, page_text=page_text)
    assert any(f.rule == "shape" and f.beat == 1 and "already draws" in f.message
               for f in report.findings), report.findings


def test_a_wiped_notes_id_can_name_a_new_note_but_a_kept_box_cannot_be_redrawn():
    plan = good_plan()
    plan["beats"][2]["draw"] = [{"id": "note", "shape": "callout", "text": "20 moved up"}]
    assert validate.validate(plan, page_text=page_text).ok
    plan = good_plan()
    plan["beats"][0]["draw"].append({"id": "rule", "shape": "box", "text": "Balance is left minus right"})
    plan["beats"][2]["draw"] = [{"id": "rule", "shape": "box", "text": "Another rule"}]
    report = validate.validate(plan, page_text=page_text)
    assert any(f.rule == "shape" and "already exists" in f.message for f in report.findings)


# Live run, 2026-11-20 ('binary search for a number that isn't in the list'):
# the step that asks "Position 6 holds 38. What happens next?" said "it is
# bigger than the target" — the answer to the question, and wrong (38 < 40);
# the next step then said it was smaller.
def _search_plan():
    from primnox2.study import skeleton
    engine = {"name": "search", "params": {"array": [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]},
              "ops": [{"op": "binary_search", "args": {"target": 40}}]}
    return skeleton.build("search", engine, beat_goals=[], level="beginner", title="Search",
                          concepts=[], max_beats=20, max_words=40)


def _beat_where(plan, kinds):
    from primnox2.study import engines
    steps = engines.run("search", [("binary_search", {"target": 40})],
                        array=[2, 5, 8, 12, 16, 23, 38, 56, 72, 91])
    for n, b in enumerate(plan["beats"]):
        if [steps[i].kind for i in range(b["steps"][0], b["steps"][1] + 1)][-1] in kinds:
            return n
    raise AssertionError(kinds)


def test_a_search_step_that_asks_may_not_give_the_comparison_away():
    plan = _search_plan()
    n = _beat_where(plan, {"mid"})
    assert plan["beats"][n]["predict"]
    plan["beats"][n]["say"] = "Only one item is left, and it is bigger than the target."
    found = [f for f in validate.validate(plan).findings if f.beat == n + 1]
    assert any("gives away" in f.message for f in found), found


def test_a_search_step_may_not_get_the_comparison_backwards():
    plan = _search_plan()
    n = _beat_where(plan, {"move_lo"})
    plan["beats"][n]["say"] = "The middle value is bigger than the target, so the left half goes."
    found = [f for f in validate.validate(plan).findings if f.beat == n + 1]
    assert any("smaller" in f.message for f in found), found


def test_a_search_caption_that_compares_correctly_passes():
    plan = _search_plan()
    n = _beat_where(plan, {"move_lo"})
    plan["beats"][n]["say"] = "That value is smaller than the target, so the target is bigger than it."
    assert not [f for f in validate.validate(plan).findings if f.beat == n + 1 and f.rule == "narration"]
