"""Every built-in lesson's drawing passes the harness's readability checks.

scripts/harness/drawing.py judges a frame from its data — off-canvas shapes,
overlaps, text the renderer would shrink below a readable size, prose that
spills its box, links to nothing, blank nodes, squashed frames, overlong
captions. The built-in lessons need no model, so every one of them, at both
depths and in both styles, is checked here on every run.

The checker is also tested against frames broken on purpose, so a check that
silently stopped firing would fail here rather than pass everything.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from primnox2.study import lessons
from primnox2.study.plan_schema import LEVELS

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "harness" / "drawing.py"
_spec = importlib.util.spec_from_file_location("harness_drawing", _PATH)
drawing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(drawing)


@pytest.mark.parametrize("style", lessons.STYLES)
@pytest.mark.parametrize("depth", LEVELS)
@pytest.mark.parametrize("key", sorted(lessons.BUILT_IN))
def test_built_in_lesson_drawings_are_readable(key, depth, style):
    made = lessons.create(lessons.BUILT_IN[key]["title"], depth=depth, style=style, quick=True)
    lesson = lessons.get(made["id"])
    result = drawing.check_lesson(lesson)
    problems = [f"step {s['index']}: {p}" for s in result["steps"] for p in s["problems"]]
    assert not problems, "\n".join(problems)
    assert result["steps"], "a built-in lesson with no steps"


def _node(id_, x, y, w=48, h=48, text="1", shape="tree_node"):
    return {"id": id_, "shape": shape, "x": x, "y": y, "w": w, "h": h, "text": text}


@pytest.mark.parametrize("frame, expected", [
    ({"objects": [_node("a", 0, 0), _node("b", 20, 20)], "links": [], "highlight": [],
      "width": 200, "height": 200}, "overlap"),
    ({"objects": [_node("a", 180, 0)], "links": [], "highlight": [], "width": 200, "height": 200},
     "off-canvas"),
    ({"objects": [_node("a", 0, 0, text="Bartholomew")], "links": [], "highlight": [],
      "width": 200, "height": 200}, "tiny text"),
    ({"objects": [_node("a", 0, 0, text="")], "links": [], "highlight": [], "width": 200,
      "height": 200}, "blank"),
    ({"objects": [_node("a", 0, 0)], "links": [{"src": "a", "dst": "zz"}], "highlight": [],
      "width": 200, "height": 200}, "dangling"),
    ({"objects": [_node("a", 0, 0)], "links": [], "highlight": ["ghost"], "width": 200,
      "height": 200}, "dangling"),
    ({"objects": [_node("a", 0, 0)], "links": [], "highlight": [], "width": 2000, "height": 100},
     "squashed"),
    ({"objects": [_node("a", 0, 0, w=120, h=24, shape="callout",
                        text="a long callout that will never fit in one short line of box")],
      "links": [], "highlight": [], "width": 200, "height": 200}, "spill"),
])
def test_the_checker_catches_each_kind_of_unreadable_frame(frame, expected):
    assert any(p.startswith(expected) for p in drawing.check_frame(frame)), drawing.check_frame(frame)


# Live run, 2026-11-20: nearly every diagram lesson came back with "tiny text"
# problems — "Right-angled triangle shrinks to 9.2px to fit a 130px shape" —
# for labels the renderer draws on two lines at full size. The checker
# measured them as one line; a learner never saw small text there.
def test_a_part_label_drawn_on_two_lines_is_not_tiny_text():
    from primnox2.study import layout
    for label in ("Right-angled triangle", "Two short sides", "Light-dependent reactions"):
        w, h = layout._part_size(label)
        frame = {"objects": [_node("p", 0, 0, w=w, h=h, text=label, shape="part")],
                 "links": [], "highlight": [], "width": 400, "height": 200}
        assert not [p for p in drawing.check_frame(frame) if p.startswith("tiny text")], label


def test_one_long_word_squeezed_into_a_part_is_still_tiny_text():
    frame = {"objects": [_node("p", 0, 0, w=72, h=40, text="Electroencephalography", shape="part")],
             "links": [], "highlight": [], "width": 400, "height": 200}
    assert any(p.startswith("tiny text") for p in drawing.check_frame(frame))


def test_the_text_form_names_visit_order_and_the_queue():
    made = lessons.create("Breadth-first search", quick=True)
    beats = sorted(lessons.get(made["id"])["lesson"]["beats"], key=lambda b: b["index"])
    text = drawing.describe(beats[2]["frames"][-1])
    assert "graph node a [v:a] (visited, badge 1)" in text
    assert "queue slot c [h:0]" in text and "queue slot d [h:1]" in text and "label front [h:end]" in text
