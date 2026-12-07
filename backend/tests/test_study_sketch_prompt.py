"""The sketch prompt: its worked examples are real, and the hand-drawn path
through the pipeline (no engine, a fake model that draws) ends in a laid-out
lesson."""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace

from primnox2.study import generate, layout, plan_schema, prompts, sketch, validate


def _beats():
    return copy.deepcopy(prompts.SKETCH_EXAMPLE_BEATS)


def _plan_of(beats):
    full = [dict(b, steps=None, predict=None) for b in beats]
    return {"schema_version": 1, "title": "Why alcohol makes you drunk", "level": "beginner",
            "concepts": [], "engine": None, "beats": full}


def test_the_prompt_examples_pass_the_real_validator_with_nothing_dropped():
    report = validate.validate(_plan_of(_beats()))
    assert report.findings == []
    for beat in report.plan.beats:
        for item in beat.draw:
            assert item.sketch.dropped == 0
            assert not item.sketch.empty


def test_the_prompt_examples_lay_out_and_the_bubble_gets_its_outline():
    frames = layout.lay_out(validate.validate(_plan_of(_beats())))
    ids = {o.id: o for o in frames[1][0].objects}
    assert set(ids) == {"person", "liver", "poison"}
    assert ids["poison"].sketch["strokes"][0].startswith("M 12 4")
    assert ids["person"].sketch["strokes"] == _clean(prompts.SKETCH_EXAMPLE_BEATS[0]["draw"][0]["strokes"])


def _clean(strokes):
    return [sketch.clean_stroke(s) for s in strokes]


def test_examples_stay_inside_the_advice_the_prompt_gives():
    for beat in _beats():
        for item in beat["draw"]:
            assert len(item["strokes"]) <= 20
            for stroke in item["strokes"]:
                nums = [float(t) for t in stroke.replace(",", " ").split() if t[0].isdigit()]
                assert all(5 <= n <= 95 for n in nums), stroke


def test_the_sketching_prompt_teaches_the_format_and_is_used_with_no_engine():
    msgs = prompts.narration_messages(title="t", level="beginner", brief=None, goal="g", steps=[],
                                      drawn=["person"], sources=None, max_words=40, sketching=True)
    system = msgs[0]["content"]
    for needle in ("sketch", "strokes", "M (move)", "100 x 100", "bubble", "words", "person"):
        assert needle in system or needle in msgs[1]["content"]
    assert "person" in msgs[1]["content"]
    plain = prompts.narration_messages(title="t", level="beginner", brief=None, goal="g", steps=[],
                                       drawn=[], sources=None, max_words=40)
    assert "M (move)" not in plain[0]["content"] and "sketch" not in plain[0]["content"]


def test_the_outline_prompt_sends_living_things_and_history_to_hand_drawing():
    text = prompts.outline_messages("why alcohol makes you drunk", level="beginner", brief=None,
                                    sources=None, max_objects=8, max_beats=6)[0]["content"]
    assert "biology" in text and "null" in text and "freehand" in text


def test_the_narration_schema_accepts_sketch_fields():
    props = prompts.NARRATION_SCHEMA["properties"]["draw"]["items"]["properties"]
    assert {"strokes", "words", "size", "hint"} <= set(props)
    json.dumps(prompts.NARRATION_SCHEMA)


def test_a_hand_drawn_lesson_runs_end_to_end_with_a_fake_model():
    calls = []
    beats = _beats()

    def fake(messages, schema, **kw):
        calls.append(kw.get("max_tokens"))
        if schema is plan_schema.OUTLINE_SCHEMA:
            data = {"title": "Why alcohol makes you drunk", "concepts": ["alcohol"], "engine": None,
                    "beat_goals": ["A person drinks", "The liver fights back"]}
        else:
            beat = beats[len(calls) - 2]
            data = {k: beat[k] for k in ("say", "draw", "connect", "highlight", "sources", "defines")}
        return SimpleNamespace(ok=True, data=data, raw=json.dumps(data), error=None, model="fake")

    result = generate.generate_plan("why alcohol makes you drunk", call=fake)
    assert result.outcome == "ok", result.failures
    drawn = [d["id"] for b in result.plan["beats"] for d in b["draw"]]
    assert drawn == ["person", "liver", "poison"]
    assert calls[1:] == [generate.Limits().sketch_beat_tokens] * 2
    assert result.plan["beats"][1]["draw"][0]["strokes"][0].startswith("M 20 40")


def test_ask_describes_a_sketch_by_what_it_shows_and_says():
    from primnox2.study import ask
    obj = {"id": "poison", "shape": "sketch", "kind": "library", "text": "a speech bubble",
           "sketch": {"strokes": [], "words": [{"text": "AH!"}, {"text": "POISON"}]}}
    assert ask.describe(None, None, obj) == "poison: a hand drawing of a speech bubble, lettered “AH! POISON”."


def test_the_committed_sketch_sample_is_what_the_pipeline_makes_today():
    """packages/ui's hand-drawn sample lesson must not drift from the frame
    format: regenerate with scripts/study_suite/sample_sketch.py."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("sample_sketch", root / "scripts/study_suite/sample_sketch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = json.loads((root / "packages/ui/src/study/sample-sketch-lesson.json").read_text("utf-8"))
    assert module.lesson() == committed
