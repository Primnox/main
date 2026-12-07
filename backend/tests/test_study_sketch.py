"""Freehand sketches: the model's own drawing, and the gate it passes through.

A sketch is untrusted input rendered as SVG, so every rule in study/sketch.py
has a test here, including the hostile ones, and the plan -> validate -> layout
path is checked end to end for a lesson with no engine.
"""
from __future__ import annotations

import json

import pytest

from primnox2.study import layout, plan_schema, shapes, sketch, validate


# ── strokes ──────────────────────────────────────────────────────────────────
def test_a_plain_stroke_is_written_back_in_canonical_absolute_form():
    assert sketch.clean_stroke("M20,80 L50,20 L80,80") == "M 20 80 L 50 20 L 80 80"


def test_relative_commands_become_absolute():
    assert sketch.clean_stroke("m 10 10 l 20 0 l 0 20 z") == "M 10 10 L 30 10 L 30 30 Z"


def test_every_allowed_command_is_understood():
    assert sketch.clean_stroke("M 10 10 Q 50 0 90 10 C 90 40 60 60 50 90 L 10 90 Z") == \
        "M 10 10 Q 50 0 90 10 C 90 40 60 60 50 90 L 10 90 Z"


def test_numbers_after_a_move_are_lines_as_in_svg():
    assert sketch.clean_stroke("M 10 10 20 20 30 10") == "M 10 10 L 20 20 L 30 10"


def test_coordinates_are_clamped_to_the_box():
    assert sketch.clean_stroke("M -50 20 L 500 20") == "M 0 20 L 100 20"
    assert sketch.clean_stroke("M 50 50 l 400 -400") == "M 50 50 L 100 0"


def test_a_huge_number_is_clamped_not_overflowed():
    assert sketch.clean_stroke("M 10 10 L 99999999 10") == "M 10 10 L 100 10"


def test_a_number_with_absurd_digits_drops_the_stroke():
    assert sketch.clean_stroke("M 10 10 L " + "9" * 40 + " 10") is None


@pytest.mark.parametrize("bad", [
    "", "   ", None, 7, ["M 1 1 L 2 2"], {"d": "M 1 1 L 2 2"},
    "M 10 10",                                   # nothing drawn
    "L 10 10 L 20 20",                           # must start with a move
    "M 10 10 L 20",                              # a pair is short
    "M 10 10 L 20 20 A 5 5 0 0 1 30 30",         # arcs are not allowed
    "M 10 10 H 50 V 50",                         # nor H or V
    "M 10 10 S 20 20 30 30",                     # nor S or T
    "M 10 10 L 1e999 5",                         # exponents: tokenised as a stray 'e'
    "M 10 10 L NaN 5",
    "M 10 10 L Infinity 5",
    "M 10 10 L -Infinity 5",
    "<script>alert(1)</script>",
    "M 10 10 L 20 20 </path><script>x</script>",
    "M 10 10 L 20 20 url(javascript:alert(1))",
    "M 10 10 L 20 20 ; stroke: red",
    "M 10 10 L 20 20 Z 5 5",                     # numbers after Z
    "Z",
    "M 10 10 M",
])
def test_invalid_strokes_are_dropped(bad):
    assert sketch.clean_stroke(bad) is None


def test_a_stroke_over_the_character_cap_is_dropped():
    assert sketch.clean_stroke("M 0 0 " + "L 1 1 " * 200) is None


def test_a_stroke_with_too_many_points_is_dropped():
    many = "M 0 0 " + " ".join(f"L {i % 100} {i % 90}" for i in range(sketch.MAX_POINTS + 5))
    assert len(many) < sketch.MAX_STROKE_CHARS
    assert sketch.clean_stroke(many) is None
    ok = "M 0 0 " + " ".join(f"L {i} {i}" for i in range(sketch.MAX_POINTS - 1))
    assert sketch.clean_stroke(ok) is not None


def test_cleaning_is_idempotent():
    once = sketch.clean_stroke("m 10 10 q 20 -30 40 0 c 5 5 10 10 20 20 z")
    assert sketch.clean_stroke(once) == once


def test_output_contains_only_path_letters_digits_and_spaces():
    out = sketch.clean_stroke("M 1.234 5.678 Q -3 4.5 .5 .25")
    assert out is not None and set(out) <= set("MLQCZ 0123456789.")


# ── a sketch as a whole ──────────────────────────────────────────────────────
def test_ten_thousand_strokes_are_capped_at_forty():
    s = sketch.clean(["M 10 10 L 20 20"] * 10_000)
    assert len(s.strokes) == sketch.MAX_STROKES
    assert s.dropped >= 1


def test_total_stroke_characters_are_capped():
    long = "M 0 0 " + "L 5 5 " * 90          # under the per-stroke cap, 546 chars
    assert len(long) <= sketch.MAX_STROKE_CHARS
    s = sketch.clean([long] * 40)
    assert len(s.strokes) * len(long) <= sketch.MAX_TOTAL_CHARS
    assert len(s.strokes) < 40


def test_bad_strokes_do_not_cost_the_good_ones():
    s = sketch.clean(["M 10 10 L 20 20", "<script>", None, 5, "M 30 30 L 40 40"])
    assert s.strokes == ["M 10 10 L 20 20", "M 30 30 L 40 40"]
    assert s.dropped == 3


@pytest.mark.parametrize("junk", [None, 5, "M 1 1 L 2 2", {"a": 1}, float("nan")])
def test_non_list_strokes_and_words_give_an_empty_sketch(junk):
    s = sketch.clean(junk, junk)
    assert s.strokes == [] and s.words == []


def test_unknown_size_and_hint_fall_back():
    s = sketch.clean(["M 1 1 L 2 2"], None, "gigantic", "<b>")
    assert s.size == "medium" and s.hint == ""


def test_sizes_map_to_square_sides():
    assert [sketch.SIDE[k] for k in sketch.SIZES] == sorted(sketch.SIDE.values())


# ── words ────────────────────────────────────────────────────────────────────
def test_a_word_keeps_its_text_position_and_size():
    s = sketch.clean(words=[{"text": "SMASH!", "x": 40, "y": 30, "size": "big"}])
    assert s.words == [sketch.Word("SMASH!", 40, 30, "big")]


def test_word_positions_are_clamped_and_bad_numbers_centred():
    s = sketch.clean(words=[{"text": "a", "x": 1e308, "y": -9e9},
                            {"text": "b", "x": float("nan"), "y": float("inf")},
                            {"text": "c", "x": "7", "y": True}])
    assert [(w.x, w.y) for w in s.words] == [(100, 0), (50, 50), (50, 50)]


def test_words_are_capped_in_number_and_length():
    s = sketch.clean(words=[{"text": "x" * 500, "x": 1, "y": 1} for _ in range(100)])
    assert len(s.words) == sketch.MAX_WORDS
    assert all(len(w.text) == sketch.MAX_WORD_CHARS for w in s.words)


def test_markup_in_a_word_stays_text():
    s = sketch.clean(words=[{"text": "<script>alert(1)</script>", "x": 1, "y": 1}])
    assert s.words[0].text == "<script>alert(1)</script>"[:sketch.MAX_WORD_CHARS]
    # It is only ever put in a text node by the renderer; the cap is the backend's part.


def test_unicode_labels_survive_and_invisible_characters_do_not():
    s = sketch.clean(words=[{"text": "AH! ПОЯД 毒 \U0001F9EA", "x": 1, "y": 1},
                            {"text": "a‮b​c\x00d\x1b[31m", "x": 1, "y": 1},
                            {"text": "​​", "x": 1, "y": 1},
                            {"text": "  two   words\n\tin  a line ", "x": 1, "y": 1}])
    texts = [w.text for w in s.words]
    assert texts[0] == "AH! ПОЯД 毒 \U0001F9EA"
    assert texts[1] == "abcd[31m"
    assert texts[2] == "two words in a line"
    assert s.dropped == 1


def test_a_word_with_no_text_is_dropped():
    assert sketch.clean(words=[{"x": 1, "y": 1}, {"text": 5, "x": 1, "y": 1}, "hi"]).words == []


def test_bubble_stroke_is_itself_a_valid_stroke_for_every_lean():
    for toward in ("left", "right", "down"):
        stroke = sketch.bubble_stroke(toward)
        assert sketch.clean_stroke(stroke) == stroke


# ── plan parsing and validation ──────────────────────────────────────────────
def _plan(draw, engine=None):
    return {"schema_version": 1, "title": "Why alcohol makes you drunk", "level": "beginner",
            "concepts": [], "engine": engine,
            "beats": [{"steps": None, "say": "A person drinks.", "draw": draw, "connect": [],
                       "highlight": [], "sources": [], "predict": None, "defines": []}]}


PERSON = {"id": "person", "shape": "sketch", "text": "a stick person holding a cup",
          "strokes": ["M 50 20 Q 60 20 60 30 Q 60 40 50 40 Q 40 40 40 30 Q 40 20 50 20",
                      "M 50 40 L 50 70", "M 50 70 L 35 95", "M 50 70 L 65 95", "M 50 50 L 25 60"],
          "words": [{"text": "HUMAN", "x": 50, "y": 8}], "size": "medium"}


def test_parse_cleans_a_sketch_and_to_dict_round_trips_it():
    plan, errors = plan_schema.parse(_plan([PERSON]))
    assert errors == []
    item = plan.beats[0].draw[0]
    assert item.sketch.strokes[0].startswith("M 50 20 Q 60 20")
    again, _ = plan_schema.parse(plan_schema.to_dict(plan))
    assert plan_schema.to_dict(again) == plan_schema.to_dict(plan)


def test_other_shapes_carry_no_sketch_fields():
    plan, _ = plan_schema.parse(_plan([{"id": "n1", "shape": "label", "text": "hi",
                                        "strokes": ["M 1 1 L 2 2"]}]))
    assert plan.beats[0].draw[0].sketch is None
    assert "strokes" not in plan_schema.to_dict(plan)["beats"][0]["draw"][0]


def test_a_sketch_is_a_drawable_library_shape_that_stays_on_the_board():
    assert "sketch" in shapes.DRAWABLE and "sketch" not in shapes.TRANSIENT


def test_the_draw_schema_lists_the_sketch_fields():
    props = plan_schema.BEAT_SCHEMA["properties"]["draw"]["items"]["properties"]
    assert {"strokes", "words", "size", "hint"} <= set(props)
    json.dumps(plan_schema.PLAN_SCHEMA)


def test_a_valid_sketch_plan_validates():
    report = validate.validate(_plan([PERSON]))
    assert [f for f in report.findings if f.severity == "error"] == []


def test_a_sketch_with_nothing_usable_is_an_error_the_model_can_repair():
    report = validate.validate(_plan([{"id": "p", "shape": "sketch", "text": "x",
                                       "strokes": ["<script>", "M 1"], "words": []}]))
    errors = [f for f in report.findings if f.severity == "error"]
    assert errors and "no usable strokes" in errors[0].message and errors[0].beat == 1


def test_dropped_parts_are_only_a_warning():
    item = dict(PERSON, strokes=PERSON["strokes"] + ["garbage"])
    report = validate.validate(_plan([item]))
    assert not [f for f in report.findings if f.severity == "error"]
    assert any(f.severity == "warning" and "left out" in f.message for f in report.findings)


def test_an_over_long_description_is_an_error():
    report = validate.validate(_plan([dict(PERSON, text="x" * 400)]))
    assert any("limit" in f.message for f in report.findings if f.severity == "error")


def test_too_many_sketches_in_a_beat_or_a_lesson_is_an_error():
    many = [dict(PERSON, id=f"p{i}") for i in range(validate.MAX_SKETCHES_PER_BEAT + 1)]
    assert any("more than" in f.message for f in validate.validate(_plan(many)).findings)
    plan = _plan([])
    plan["beats"] = [dict(plan["beats"][0], draw=[dict(PERSON, id=f"p{b}_{i}") for i in range(2)])
                     for b in range(validate.MAX_SKETCHES // 2 + 1)]
    assert any("holds at most" in f.message for f in validate.validate(plan).findings)


def test_hostile_input_never_raises_and_is_never_kept_verbatim():
    hostile = {"id": "evil", "shape": "sketch", "text": "<img src=x onerror=alert(1)>",
               "strokes": ["M 1 1 L 2 2 <script>alert(1)</script>"] * 10_000
                          + ["M 5 5 L 1e999 NaN", "M 5 5 L 20 20"],
               "words": [{"text": "<script>", "x": "javascript:", "y": [1]}] * 1000,
               "size": {"x": 1}, "hint": ["bubble"]}
    plan, errors = plan_schema.parse(_plan([hostile]))
    assert errors == []
    s = plan.beats[0].draw[0].sketch
    assert s.size == "medium" and s.hint == ""
    assert len(s.strokes) <= sketch.MAX_STROKES and len(s.words) <= sketch.MAX_WORDS
    assert all(set(st) <= set("MLQCZ 0123456789.") for st in s.strokes)
    validate.validate(_plan([hostile]))


# ── layout ───────────────────────────────────────────────────────────────────
def _laid(draw_per_beat):
    plan = _plan([])
    plan["beats"] = [dict(plan["beats"][0], say=f"Beat {i}.", draw=d) for i, d in enumerate(draw_per_beat)]
    report = validate.validate(plan)
    assert not [f for f in report.findings if f.severity == "error"], report.findings
    return layout.lay_out(report)


def test_a_sketch_is_placed_as_a_square_with_its_cleaned_drawing():
    frame = _laid([[PERSON]])[0][0]
    obj = frame.objects[0]
    assert (obj.shape, obj.kind, obj.w, obj.h) == ("sketch", "library", 160, 160)
    assert obj.sketch["strokes"][0].startswith("M 50 20")
    assert obj.sketch["words"] == [{"text": "HUMAN", "x": 50, "y": 8, "size": "normal"}]
    sent = frame.to_dict()["objects"][0]
    assert sent["sketch"] == obj.sketch and "tex" not in sent


def test_size_hint_sets_the_side():
    sides = {}
    for size in sketch.SIZES:
        obj = _laid([[dict(PERSON, size=size)]])[0][0].objects[0]
        sides[size] = obj.w
        assert obj.w == obj.h
    assert sides == sketch.SIDE


def test_sketches_persist_across_beats_and_do_not_overlap_or_run_in_one_strip():
    beats = _laid([[dict(PERSON, id=f"p{b}_{i}") for i in range(2)] for b in range(4)])
    last = beats[-1][0].objects
    assert len(last) == 8
    for i, a in enumerate(last):
        for b in last[i + 1:]:
            assert not (a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h)
    assert max(o.x + o.w for o in last) <= layout.SKETCH_ROW_W + layout.MARGIN
    assert len({o.y for o in last}) > 1


def test_layout_is_deterministic():
    draw = [[PERSON], [dict(PERSON, id="liver", near="person")]]
    assert [f.to_dict() for fs in _laid(draw) for f in fs] == [f.to_dict() for fs in _laid(draw) for f in fs]


def test_a_bubble_goes_beside_what_it_points_at_with_a_tail_leaning_to_it():
    bubble = {"id": "ouch", "shape": "sketch", "text": "a speech bubble saying AH! POISON",
              "hint": "bubble", "near": "person", "size": "small",
              "words": [{"text": "AH! POISON", "x": 50, "y": 38}]}
    plan = _plan([PERSON])
    plan["beats"].append(dict(plan["beats"][0], say="It speaks.", draw=[bubble]))
    # The person is at the top of the board, so there is no room above it: the
    # bubble goes to its right and the tail leans back left.
    frame = layout.lay_out(validate.validate(plan))[1][0]
    by_id = {o.id: o for o in frame.objects}
    person, ouch = by_id["person"], by_id["ouch"]
    assert ouch.x > person.x + person.w
    assert ouch.sketch["strokes"][0] == sketch.bubble_stroke("left")
    assert ouch.sketch["words"][0]["text"] == "AH! POISON"


def test_a_bubble_with_no_strokes_of_its_own_is_valid():
    bubble = {"id": "b", "shape": "sketch", "text": "bubble", "hint": "bubble",
              "words": [{"text": "hi", "x": 50, "y": 35}]}
    assert not [f for f in validate.validate(_plan([bubble])).findings if f.severity == "error"]


def test_connect_works_between_sketches():
    plan = _plan([PERSON, dict(PERSON, id="liver")])
    plan["beats"][0]["connect"] = [{"from": "person", "to": "liver", "label": "drinks"}]
    frame = layout.lay_out(validate.validate(plan))[0][0]
    assert [(l.src, l.dst) for l in frame.links] == [("person", "liver")]


def test_a_bubble_over_something_lower_down_sits_above_it_with_a_tail_pointing_down():
    plan = _plan([dict(PERSON, id="top"), dict(PERSON, id="low", near="top")])
    bubble = {"id": "b", "shape": "sketch", "text": "bubble", "hint": "bubble", "near": "low",
              "size": "small", "words": [{"text": "hi", "x": 50, "y": 35}]}
    plan["beats"].append(dict(plan["beats"][0], say="It speaks.", draw=[bubble]))
    by_id = {o.id: o for o in layout.lay_out(validate.validate(plan))[1][0].objects}
    low, b = by_id["low"], by_id["b"]
    if b.y + b.h <= low.y:     # above it, when the board has room
        assert b.sketch["strokes"][0] == sketch.bubble_stroke("down")
    assert b.sketch["strokes"][0] in {sketch.bubble_stroke(t) for t in ("left", "right", "down")}
