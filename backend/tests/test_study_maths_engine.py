"""The maths engine: a formula worked line by line, and a function sketched
on axes. The model names the moves; sympy makes them. These tests guard what
that promises: every line is the right maths, the model's text can't run as
code, the layout is the same every time, and every prediction has exactly
one right answer.
"""
from __future__ import annotations

import json

import pytest
import sympy as sp

from primnox2.study import ask, engines, generate, layout, prompts, service, shapes, skeleton, validate
from primnox2.study.engines import EngineError
from primnox2.study.engines.maths import parse, plain


def _run(expression, *ops):
    return engines.run("maths", [(op, args) for op, args in ops], expression=expression)


def _engine(expression, *ops):
    return {"name": "maths", "params": {"expression": expression},
            "ops": [{"op": op, "args": args} for op, args in ops]}


def _plan(engine: dict) -> dict:
    return skeleton.build("maths", engine, beat_goals=[], level="beginner", title="t", concepts=[],
                          max_beats=14, max_words=40)


LINEAR = _engine("2x + 3 = 11", ("subtract", {"value": "3"}), ("divide", {"value": "2"}))
QUADRATIC = _engine("(x + 2)(x - 3)", ("expand", {}), ("factor", {}))
PARABOLA = _engine("x^2 - 4", ("plot", {"from": -4, "to": 4}))


# ── reading what the model wrote ─────────────────────────────────────────────
@pytest.mark.parametrize("text, reads", [
    ("2x + 3", "2x + 3"),
    ("(x+2)(x-3)", "(x − 3)(x + 2)"),
    ("x^2 - 4", "x² − 4"),
    ("x²−4", "x² − 4"),
    ("3x sin(x)", "3x·sin(x)"),
    ("x^(1/2)", "√x"),
    ("(x + 3)/2", "(x + 3)/2"),
])
def test_expressions_are_read_as_a_page_writes_them(text, reads):
    assert plain(parse(text)) == reads


def test_a_number_times_a_sum_stays_as_written_so_there_is_something_to_expand():
    steps = _run("2(x + 3)", ("expand", {}))
    assert [s.state["lines"][-1]["text"] for s in steps] == ["2(x + 3)", "2x + 6"]


@pytest.mark.parametrize("text", [
    "__import__('os').system('x')", "x.real", "().__class__", "lambda: 1", "x[0]", "\"x\"",
    "exec(x)", "x; y", "x, y", "9^9^9", "2x = 3 = 4",
])
def test_text_from_the_model_is_never_run_as_python(text):
    result = engines.start("maths", {"expression": text})
    assert isinstance(result, EngineError)


def test_long_names_are_refused_with_the_functions_it_knows():
    result = engines.start("maths", {"expression": "speed * time"})
    assert isinstance(result, EngineError) and "single letters" in result.message and "sin" in result.message


# ── the moves ────────────────────────────────────────────────────────────────
def test_the_first_move_writes_the_starting_line_as_a_step_of_its_own():
    steps = _run("(x + 2)(x - 3)", ("expand", {}))
    assert [s.kind for s in steps] == ["start", "expand"]
    assert steps[0].event == "Start with (x − 3)(x + 2)."
    assert steps[0].changed == ("f:0",) and steps[1].changed == ("f:1",)


@pytest.mark.parametrize("expression, ops, last", [
    ("(x + 2)(x - 3)", [("expand", {})], "x² − x − 6"),
    ("x^2 - x - 6", [("factor", {})], "(x − 3)(x + 2)"),
    ("(x^2 - 1)/(x - 1)", [("simplify", {})], "x + 1"),
    ("2x + 3 = 11", [("subtract", {"value": "3"}), ("divide", {"value": 2})], "x = 4"),
    ("x/2 = 5", [("multiply", {"value": "2"})], "x = 10"),
    ("x - 4 = 1", [("add", {"value": "4"})], "x = 5"),
    ("x^2 - x - 6 = 0", [("solve", {"for": "x"})], "x = −2 or x = 3"),
    ("x^2 - 2 = 0", [("solve", {})], "x = −√2 or x = √2"),
    ("x^2 + 1 = 0", [("solve", {"for": "x"})], "no real solution"),
    ("v = u + a t", [("solve", {"for": "a"})], "a = (−u + v)/t"),
    ("x^3 - 2x", [("differentiate", {"by": "x"})], "3x² − 2"),
    ("y = x^3 - 3x", [("differentiate", {})], "y' = 3x² − 3"),
])
def test_each_move_is_made_by_the_engine(expression, ops, last):
    steps = _run(expression, *ops)
    assert not isinstance(steps, EngineError), steps
    assert steps[-1].state["lines"][-1]["text"] == last


def test_a_line_is_checked_against_sympy_not_the_model():
    steps = _run("(x + 2)(x - 3)", ("expand", {}), ("factor", {}))
    x = sp.Symbol("x", real=True)
    for s in steps:
        line = s.state["lines"][-1]
        assert sp.simplify(sp.sympify(line["parts"][0]) - (x + 2) * (x - 3)) == 0
    assert steps[1].state["lines"][-1]["tex"] == "x^{2} - x - 6"


@pytest.mark.parametrize("expression, ops, says", [
    ("x^2 - 4", [("expand", {})], "doesn't change"),
    ("x + 1", [("subtract", {"value": "1"})], "both sides of an equation"),
    ("2x = 4", [("divide", {"value": "0"})], "by 0"),
    ("x = 2", [("multiply", {"value": "x - x"})], "by 0"),
    ("x^2 - 4 = 0", [("solve", {"for": "y"})], "no 'y'"),
    ("x^2 - 4 = 0", [("solve", {}), ("expand", {})], "can't follow solve"),
    ("x^3 - 3x + 1 = 0", [("solve", {})], "tidy"),
    ("sin(x) = 0", [("solve", {})], "polynomial"),
    ("x^2 - 4", [("plot", {}), ("factor", {})], "after plot"),
    ("x^2 - 4", [("plot", {"from": 3, "to": -3})], "from below to"),
    ("x^2 - 4", [("plot", {"from": "a", "to": 3})], "must be a number"),
    ("x^2 - 4", [("solve", {"variable": "x"})], "takes for"),
    ("x^2 + y", [("plot", {})], "one letter"),
    ("(x+1)^12", [("expand", {})], "too long"),
])
def test_a_bad_move_is_an_error_value_that_says_what_to_do(expression, ops, says):
    result = _run(expression, *ops)
    assert isinstance(result, EngineError)
    assert says in result.message, result.message


def test_states_are_plain_json():
    for engine in (LINEAR, QUADRATIC, PARABOLA):
        for s in engines.run("maths", [(o["op"], o["args"]) for o in engine["ops"]], **engine["params"]):
            json.dumps(s.state)
            json.dumps(s.data)


# ── the sketch ───────────────────────────────────────────────────────────────
def test_a_plot_is_sketched_as_taught_crossings_and_turns_before_the_curve():
    steps = _run("x^2 - 4", ("plot", {"from": -4, "to": 4}))
    assert [s.kind for s in steps] == ["start", "axes", "crosses", "y_intercept", "turning", "curve"]
    assert steps[0].state["lines"][0]["text"] == "y = x² − 4"  # a plot starts from the function
    plot = steps[-1].state["plot"]
    assert [c["text"] for c in plot["crosses"]] == ["(−2, 0)", "(2, 0)"]
    assert plot["y_intercept"]["text"] == "(0, −4)"
    assert [(t["text"], t["how"]) for t in plot["turning"]] == [("(0, −4)", "low point")]
    assert steps[2].event == "Mark where the curve will cross the x-axis: x = −2 and x = 2."


def test_a_curve_that_misses_the_axis_says_so_and_a_cubic_turns_twice():
    misses = _run("x^2 + 1", ("plot", {"from": -3, "to": 3}))
    assert misses[2].data["result"] == "It doesn't cross the x-axis"
    cubic = _run("x^3 - 3x", ("plot", {"from": -3, "to": 3}))
    turns = cubic[-1].state["plot"]["turning"]
    assert [(t["text"], t["how"]) for t in turns] == [("(−1, 2)", "high point"), ("(1, −2)", "low point")]


def test_a_curve_that_isnt_a_polynomial_is_found_numerically_and_snapped_to_exact_values():
    steps = _run("sin(x)", ("plot", {"from": -4, "to": 4}))
    assert steps[2].data["result"] == "x = −π and x = 0 and x = π"


def test_a_pole_doesnt_squash_the_picture_and_breaks_the_curve():
    steps = _run("1/x", ("plot", {"from": -4, "to": 4}))
    plot = steps[-1].state["plot"]
    assert plot["y_to"] < 10  # not stretched to the huge values beside x = 0
    curve = next(o for o in layout.engine_scene("maths", steps[-1].state)[0] if o.id == "g:curve")
    assert curve.path.count("M") == 2  # one piece each side of the pole


# ── predictions ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("engine", [LINEAR, QUADRATIC, PARABOLA,
                                    _engine("x^2 - x - 6 = 0", ("factor", {}), ("solve", {"for": "x"})),
                                    _engine("x^3 - 3x", ("differentiate", {"by": "x"}))])
def test_every_prediction_has_exactly_one_right_answer(engine):
    plan = _plan(engine)
    report = validate.validate(plan)
    assert report.ok, report.findings
    asks = [b["predict"] for b in plan["beats"] if b["predict"]]
    assert 1 <= len(asks) <= 3
    for ask_ in asks:
        texts = [c["text"] for c in ask_["choices"]]
        assert len(set(texts)) == len(texts) >= 2


def test_wrong_answers_are_the_classic_slips_and_really_wrong():
    plan = _plan(QUADRATIC)
    expand = plan["beats"][0]["predict"]
    assert expand["question"] == "Expand (x − 3)(x + 2). What do you get?"
    assert expand["choices"][expand["answer"]]["text"] == "x² − x − 6"
    assert "x² − 6" in [c["text"] for c in expand["choices"]]  # the middle term forgotten
    factor = plan["beats"][1]["predict"]
    assert "(x − 2)(x + 3)" in [c["text"] for c in factor["choices"]]  # both signs flipped
    x = sp.Symbol("x", real=True)
    right = (x + 2) * (x - 3)
    for c in factor["choices"]:
        if c["text"] != "(x − 3)(x + 2)":
            wrong = parse(c["text"])
            assert sp.expand(wrong - right) != 0


def test_both_sides_predictions_offer_the_opposite_move_and_a_side_forgotten():
    plan = _plan(LINEAR)
    ask_ = plan["beats"][0]["predict"]
    assert ask_["question"] == "Subtract 3 from both sides of 2x + 3 = 11. What do you get?"
    assert sorted(c["text"] for c in ask_["choices"]) == ["2x + 6 = 14", "2x = 11", "2x = 8"]
    assert ask_["choices"][ask_["answer"]]["text"] == "2x = 8"


def test_the_right_answer_isnt_always_in_the_same_place():
    places = set()
    for engine in (LINEAR, QUADRATIC, PARABOLA):
        places |= {b["predict"]["answer"] for b in _plan(engine)["beats"] if b["predict"]}
    assert len(places) > 1


def test_plot_predictions_come_before_the_curve_can_give_them_away():
    plan = _plan(PARABOLA)
    steps = engines.run("maths", [("plot", {"from": -4, "to": 4})], expression="x^2 - 4")
    for b, nxt in zip(plan["beats"], plan["beats"][1:]):
        if b["predict"]:
            assert steps[nxt["steps"][0]].kind in ("crosses", "turning")
            assert "curve" not in steps[b["steps"][1]].state["plot"]["shown"]


# ── layout ───────────────────────────────────────────────────────────────────
def _scene(engine):
    steps = engines.run("maths", [(o["op"], o["args"]) for o in engine["ops"]], **engine["params"])
    return layout.engine_scene("maths", steps[-1].state)[0]


def test_working_reads_down_the_page_with_each_move_beside_its_line():
    objects = {o.id: o for o in _scene(LINEAR)}
    assert objects["f:0"].y < objects["f:1"].y < objects["f:2"].y
    assert len({objects[f"f:{k}"].x for k in range(3)}) == 1
    widest = max(objects[f"f:{k}"].x + objects[f"f:{k}"].w for k in range(3))
    assert objects["f:1:move"].x > widest and objects["f:1:move"].text == "− 3 both sides"
    assert objects["f:1:move"].y == objects["f:1"].y
    assert "f:0:move" not in objects  # the starting line was made by no move
    assert objects["f:2"].tex == "x = 4" and objects["f:2"].text == "x = 4"


def test_a_long_working_shows_its_latest_lines_and_says_how_many_came_before():
    ops = [("add", {"value": str(k)}) for k in range(1, 8)]
    steps = _run("x = 0", *ops)
    objects = {o.id: o for o in layout.engine_scene("maths", steps[-1].state)[0]}
    assert "f:0" not in objects and "f:7" in objects
    assert objects["f:earlier"].text == f"↑ {8 - layout.LINES_SHOWN} earlier"


def test_the_plot_sits_right_of_the_working_with_marks_on_the_axes():
    objects = {o.id: o for o in _scene(PARABOLA)}
    assert objects["g:grid"].x > objects["f:0"].x + objects["f:0"].w
    xaxis, yaxis = objects["g:xaxis"], objects["g:yaxis"]
    for root in ("g:root0", "g:root1"):
        assert objects[root].y + objects[root].h / 2 == pytest.approx(xaxis.y)
    turn = objects["g:turn0"]
    assert turn.x + turn.w / 2 == pytest.approx(yaxis.x)
    assert "g:yint" not in objects  # the low point is the same spot, and takes its place
    assert objects["g:turn0:label"].x > yaxis.x  # beside the axis, not across it and its ticks
    assert objects["g:root0:label"].text == "(−2, 0)"
    assert objects["g:curve"].path.startswith("M") and objects["g:curve"].text == "y = x² − 4"


def test_the_curve_appears_only_at_the_last_step():
    steps = engines.run("maths", [("plot", {"from": -4, "to": 4})], expression="x^2 - 4")
    drawn = [{o.id for o in layout.engine_scene("maths", s.state)[0]} for s in steps]
    assert ["g:curve" in d for d in drawn] == [False] * 5 + [True]
    assert "g:xaxis" not in drawn[0] and "g:xaxis" in drawn[1]


def test_frames_carry_tex_and_paths_only_for_maths():
    report = validate.validate(_plan(PARABOLA))
    last = layout.lay_out(report)[-1][-1].to_dict()
    by_id = {o["id"]: o for o in last["objects"]}
    assert by_id["f:0"]["tex"] == "y = x^{2} - 4"
    assert by_id["g:curve"]["path"] and "path" not in by_id["f:0"]
    tree = layout.lay_out(validate.validate(skeleton.build(
        "avl", {"name": "avl", "params": {}, "ops": [{"op": "insert", "args": {"key": 1}}]},
        beat_goals=[], level="beginner", title="t", concepts=[], max_beats=14, max_words=40)))
    assert all("tex" not in o and "path" not in o for o in tree[-1][-1].to_dict()["objects"])


@pytest.mark.parametrize("engine", [LINEAR, QUADRATIC, PARABOLA])
def test_a_maths_lesson_validates_and_assembles(engine):
    plan = _plan(engine)
    lesson = service.assemble(plan)
    assert lesson["beats"] and all(b["frames"] for b in lesson["beats"])


def test_engine_ids_cover_the_maths_shapes():
    for oid in ("f:0", "f:3:move", "g:curve", "g:root0", "g:xt:−2"):
        assert shapes.ENGINE_ID.match(oid)
    state = _run("x^2 - 4", ("plot", {"from": -4, "to": 4}))[-1].state
    assert shapes.engine_object_ids("maths", state) == {
        "f:0", "g:xaxis", "g:yaxis", "g:root0", "g:root1", "g:yint", "g:turn0", "g:curve"}


# ── what the model may say ───────────────────────────────────────────────────
def test_a_caption_may_not_say_a_number_the_board_hasnt_shown():
    plan = _plan(LINEAR)
    plan["beats"][0]["say"] = "We start with 2x + 3 = 11; soon we'll see x is 4."
    report = validate.validate(plan)
    assert [f.beat for f in report.findings if f.rule == "narration"] == [1]
    assert "4" in report.findings[0].message
    plan["beats"][0]["say"] = "We start with 2x + 3 = 11 and want x on its own."
    plan["beats"][2]["say"] = "Halving both sides leaves x = 4, the answer."
    assert validate.validate(plan).ok


def test_narration_on_maths_adds_no_notes_and_is_told_the_working_is_computed():
    assert "maths" in engines.NO_NOTES and "maths" not in engines.GENERAL
    msgs = prompts.narration_messages(title="t", level="beginner", brief=None, goal="", steps=["Start with x."],
                                      drawn=["f:0"], sources=None, max_words=40, can_draw=False, computed=True)
    assert "leave draw and connect empty" in msgs[0]["content"]
    assert "don't work anything out yourself" in msgs[0]["content"]
    merged = generate._merge({"say": "x", "draw": [], "connect": [], "highlight": [], "sources": [], "defines": []},
                             {"say": "s", "draw": [{"id": "n", "shape": "box", "text": "x = 5"}]}, can_draw=False)
    assert merged["draw"] == []


def test_the_outline_prompt_offers_maths():
    system = prompts.outline_messages("Solving 2x + 3 = 11", level="beginner", brief=None, sources=None,
                                      max_objects=12, max_beats=8)[0]["content"]
    assert "maths:" in system and "differentiate" in system and "plot" in system


def test_the_ask_bar_describes_lines_and_marks():
    state = _run("x^2 - 4", ("factor", {}))[-1].state
    assert ask.describe("maths", state, {"id": "f:1", "text": "(x − 2)(x + 2)"}) == \
        "f:1: line 2 of the working, (x − 2)(x + 2), made from line 1 by factor."
    plot = _run("x^2 - 4", ("plot", {"from": -4, "to": 4}))[-1].state
    assert ask.describe("maths", plot, {"id": "g:root0", "text": "(−2, 0)"}) == \
        "g:root0: where the curve crosses the x-axis, at (−2, 0)."


# ── what the model writes, tidied before it runs ─────────────────────────────
def test_a_move_that_changes_nothing_is_dropped_not_fatal():
    # Real Gemma writes the working as a page does: add 5, then "simplify" to
    # combine, which the engine has already done.
    raw = _engine("3x - 5 = 10", ("add", {"value": "5"}), ("simplify", {}), ("divide", {"value": "3"}))
    engine, problem = generate._check_engine(raw, 40)
    assert problem is None
    assert [o["op"] for o in engine["ops"]] == ["add", "divide"]


def test_after_a_repair_the_working_up_to_a_bad_move_is_kept():
    raw = _engine("3x - 5 = 10", ("add", {"value": "5"}), ("divide", {"value": "3"}),
                  ("multiply", {"value": "0"}), ("subtract", {"value": "5"}))
    engine, problem = generate._check_engine(raw, 40)
    assert engine is None and "by 0" in problem
    engine, problem = generate._check_engine(raw, 40, salvage=True)
    assert problem is None and [o["op"] for o in engine["ops"]] == ["add", "divide"]
    bad_first = _engine("x + 1", ("subtract", {"value": "1"}))
    assert generate._check_engine(bad_first, 40, salvage=True)[0] is None


@pytest.mark.parametrize("said, shown", [
    ("Solving $x - 3 = 0$ gives", "Solving x − 3 = 0 gives"),
    ("the function $y = x^2 - x - 6$ here", "the function y = x² − x − 6 here"),
    (r"so \(x = \frac{-b}{2a}\)", "so x = −b/(2a)"),
    (r"half is $\frac{1}{2}$", "half is 1/2"),
    (r"$3 \cdot 4$ stays as said", "3 · 4 stays as said"),  # re-written, never worked out
    ("it costs $5 and $6 in total", "it costs $5 and $6 in total"),  # prose dollars are left alone
])
def test_latex_in_a_caption_is_shown_as_the_board_writes_maths(said, shown):
    from primnox2.study.engines.maths import plain_caption
    assert plain_caption(said) == shown


def test_a_caption_may_not_name_an_object_by_its_id():
    # Real Gemma: "We apply the power rule to each term of f:0 to get ..."
    plan = _plan(QUADRATIC)
    plan["beats"][1]["say"] = "Expanding f:0 multiplies every term."
    report = validate.validate(plan)
    assert any("names f:0" in f.message for f in report.findings)
    plan["beats"][1]["say"] = "Expanding the first line multiplies every term."
    assert validate.validate(plan).ok


def test_a_cubic_is_framed_by_its_marks_not_squashed_by_its_ends():
    # Real Gemma plotted x³ − 3x² − 9x + 5 from −4 to 5, where it falls to −71.
    plot = _run("x^3 - 3x^2 - 9x + 5", ("plot", {"from": -4, "to": 5}))[-1].state["plot"]
    assert plot["y_from"] > -60 and plot["y_from"] < -22 < 10 < plot["y_to"]
    objects = [o for o in layout.engine_scene("maths", _run("x^3 - 3x^2 - 9x + 5", ("plot", {"from": -4, "to": 5}))[-1].state)[0]]
    labels = [o for o in objects if o.id.endswith(":label")]
    texts = [o for o in objects if o.shape == "tick"]
    for a in labels:
        for b in texts:
            if a is not b:
                assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y, (a.id, b.id)
    assert len(labels) >= 4  # crowded labels move rather than vanish, where there is room


def test_a_tick_label_gives_way_to_a_marked_point():
    state = _run("x^3 - 3x^2 - 9x + 5", ("plot", {"from": -4, "to": 5}))[-1].state
    objects = layout.engine_scene("maths", state)[0]
    dots = [o for o in objects if o.shape == "point"]
    for tick in (o for o in objects if o.shape == "tick"):
        for d in dots:
            assert tick.x + tick.w <= d.x or d.x + d.w <= tick.x or tick.y + tick.h <= d.y or d.y + d.h <= tick.y, \
                (tick.id, d.id)


def test_a_marked_point_keeps_its_label_even_where_axis_numbers_crowd_it():
    # Real Gemma's sketch of x² − 2x − 3: the y-intercept (0, −3) sits between
    # the origin's 0 and the 1 on the x-axis, and its label was left off.
    steps = _run("x^2 - 2x - 3", ("factor", {}), ("solve", {"for": "x"}), ("plot", {"from": -4, "to": 4}))
    for s in steps:
        if s.kind in ("y_intercept", "turning", "curve"):
            objects = {o.id: o for o in layout.engine_scene("maths", s.state)[0]}
            assert objects["g:yint:label"].text == "(0, −3)", s.kind
            texts = [o for o in objects.values() if o.shape == "tick"]
            for a in texts:
                for b in texts:
                    if a.id < b.id:
                        assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y
            assert "g:xname" in objects and "g:yname" in objects
