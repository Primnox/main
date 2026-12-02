"""Generation, repair, fallback and the service (plan tasks 12-13).

The model is scripted: each test hands `generate_plan` a fake `call` that
answers outline and narration requests from a queue. What is under test is
everything around the model: the skeleton code builds, the validation of each
beat, the repair loop, the fallback to computed captions, and that a lesson
always comes out playable.
"""
from __future__ import annotations

import json

import pytest

from primnox2.models.oneshot import JsonResult
from primnox2.study import generate, plan_schema, prompts, service, skeleton, validate
from primnox2.storage import db
from study_fixtures import PAGE

AVL_OUTLINE = {"title": "AVL rotations", "concepts": ["AVL tree", "rotation"],
               "engine": {"name": "avl", "params": {},
                          "ops": [{"op": "insert", "args": {"key": k}} for k in (30, 20, 10)]},
               "beat_goals": ["Build the tree", "See the imbalance", "Fix it"]}


def narration(say, **extra):
    return {"say": say, "draw": [], "connect": [], "highlight": [], "sources": [],
            "defines": [], **extra}


class Script:
    """A fake `complete_json`: outline answers and narration answers in order."""

    def __init__(self, outlines, narrations):
        self.outlines = list(outlines)
        self.narrations = list(narrations)
        self.calls = []

    def __call__(self, messages, schema, **kw):
        self.calls.append((schema, messages))
        queue = self.outlines if schema is plan_schema.OUTLINE_SCHEMA else self.narrations
        item = queue.pop(0) if queue else narration("Fallback narration.")
        if isinstance(item, str):
            return JsonResult(None, item, "", 1, 5, "fake")
        return JsonResult(item, None, json.dumps(item), 1, 5, "fake")


def limits(**kw):
    base = dict(max_words=40, repair_rounds=1, max_objects=40, max_beats=14, timeout_s=10)
    base.update(kw)
    return generate.Limits(**base)


# ── skeleton ─────────────────────────────────────────────────────────────────
def test_avl_steps_split_before_each_insert_and_before_the_rotation():
    from primnox2.study import engines
    steps = engines.run("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
    beats = skeleton.partition("avl", steps, max_beats=14)
    kinds = [[steps[i].kind for i in b] for b in beats]
    assert kinds == [["insert"], ["insert"], ["insert", "unbalanced"], ["rotate_right"]]


def test_a_double_rotation_stays_in_one_reveal_beat():
    from primnox2.study import engines
    steps = engines.run("avl", [("insert", {"key": k}) for k in (30, 10, 20)])
    beats = skeleton.partition("avl", steps, max_beats=14)
    assert [steps[i].kind for i in beats[-1]] == ["rotate_left", "rotate_right"]


def test_the_beat_cap_merges_beats_rather_than_dropping_steps():
    from primnox2.study import engines
    steps = engines.run("avl", [("insert", {"key": k}) for k in range(12)])
    beats = skeleton.partition("avl", steps, max_beats=4)
    assert len(beats) <= 4
    assert sorted(i for b in beats for i in b) == list(range(len(steps)))


def test_the_skeleton_predicts_the_rotation_with_a_single_right_answer():
    skel = skeleton.build("avl", AVL_OUTLINE["engine"], beat_goals=[], level="beginner",
                          title="AVL", concepts=[], max_beats=14, max_words=40)
    report = validate.validate(skel)
    assert report.ok, [f.message for f in report.findings]
    predicted = [b for b in skel["beats"] if b["predict"]]
    assert len(predicted) == 1 and "30" in predicted[0]["predict"]["question"]


def test_skeleton_captions_come_from_the_engine():
    skel = skeleton.build("avl", AVL_OUTLINE["engine"], beat_goals=[], level="beginner",
                          title="AVL", concepts=[], max_beats=14, max_words=40)
    assert "Insert 30" in skel["beats"][0]["say"]
    assert "out of balance" in skel["beats"][2]["say"]


def test_binary_search_gets_a_prediction_at_each_look():
    engine = {"name": "search", "params": {"array": [1, 3, 5, 7, 9, 11, 13]},
              "ops": [{"op": "binary_search", "args": {"target": 11}}]}
    skel = skeleton.build("search", engine, beat_goals=[], level="beginner", title="Search",
                          concepts=[], max_beats=20, max_words=40)
    assert validate.validate(skel).ok
    assert sum(1 for b in skel["beats"] if b["predict"]) >= 2


# ── generation ───────────────────────────────────────────────────────────────
def test_a_good_run_produces_a_valid_plan_and_streams_every_beat():
    script = Script([AVL_OUTLINE], [narration(f"Narrated beat {i}.") for i in range(4)])
    seen = []
    result = generate.generate_plan("AVL rotations", limits=limits(), call=script,
                                    on_beat=lambda i, plan: seen.append(i))
    assert result.outcome == "ok" and result.report.ok
    assert len(result.plan["beats"]) == 4 and seen == [0, 1, 2, 3]
    assert result.plan["beats"][0]["say"] == "Narrated beat 0."


def test_the_model_cannot_overwrite_steps_or_predictions():
    bad = narration("Narrated.", steps=[0, 4], predict=None)
    script = Script([AVL_OUTLINE], [narration("a"), narration("b"), bad, narration("d")])
    result = generate.generate_plan("AVL", limits=limits(), call=script)
    assert result.plan["beats"][2]["steps"] == [2, 3]
    assert result.plan["beats"][2]["predict"] is not None


def test_a_failing_beat_is_repaired_with_the_exact_findings():
    fake_quote = narration("Node 30 tips over.",
                           sources=[{"asset_id": "as_41", "page": 312, "quote": "Invented in 1962."}])
    fixed = narration("Node 30 tips over.",
                      sources=[{"asset_id": "as_41", "page": 312,
                                "quote": "The first node whose subtrees differ in height by two"}])
    script = Script([AVL_OUTLINE], [narration("a"), narration("b"), fake_quote, fixed, narration("d")])
    result = generate.generate_plan(
        "AVL", limits=limits(), call=script,
        sources=[{"asset_id": "as_41", "page": 312, "text": PAGE}])
    assert result.outcome == "ok" and result.repairs == 1
    repair_prompt = script.calls[4][1][-1]["content"]
    assert "not on p.312" in repair_prompt


def test_a_beat_that_fails_every_repair_keeps_its_computed_caption():
    long_ = narration(" ".join(["word"] * 80))
    script = Script([AVL_OUTLINE], [narration("a"), long_, long_, narration("c"), narration("d")])
    result = generate.generate_plan("AVL", limits=limits(), call=script)
    assert result.report.ok and result.fallback_beats == 1
    assert "Insert 20" in result.plan["beats"][1]["say"]
    assert result.outcome == "fallback"


def test_an_illegal_outline_op_is_repaired_once():
    bad = json.loads(json.dumps(AVL_OUTLINE))
    bad["engine"]["ops"].append({"op": "insert", "args": {"key": 30}})
    script = Script([bad, AVL_OUTLINE], [narration(str(i)) for i in range(4)])
    result = generate.generate_plan("AVL", limits=limits(), call=script)
    assert result.report.ok and len(result.plan["engine"]["ops"]) == 3
    assert "already in the tree" in script.calls[1][1][-1]["content"]


def test_an_outline_that_stays_illegal_becomes_a_lesson_without_an_engine():
    bad = json.loads(json.dumps(AVL_OUTLINE))
    bad["engine"]["ops"].append({"op": "insert", "args": {"key": 30}})
    script = Script([bad, bad], [narration(str(i)) for i in range(3)])
    result = generate.generate_plan("AVL", limits=limits(), call=script)
    assert result.report.ok and result.plan["engine"] is None
    assert len(result.plan["beats"]) == len(AVL_OUTLINE["beat_goals"])


def test_too_many_engine_ops_are_cut_to_the_limit():
    big = json.loads(json.dumps(AVL_OUTLINE))
    big["engine"]["ops"] = [{"op": "insert", "args": {"key": k}} for k in range(50)]
    script = Script([big], [])
    result = generate.generate_plan("AVL", limits=limits(max_objects=6), call=script)
    assert len(result.plan["engine"]["ops"]) == 6


def test_a_topic_without_an_engine_is_built_from_its_goals():
    outline = {"title": "Hash functions", "concepts": ["hashing"], "engine": None,
               "beat_goals": ["What a hash is", "Why collisions happen"]}
    script = Script([outline], [
        narration("A hash turns a key into a slot.",
                  draw=[{"id": "key", "shape": "box", "text": "key", "near": None}]),
        narration("Two keys can land in one slot.")])
    result = generate.generate_plan("Hash functions", limits=limits(), call=script)
    assert result.report.ok and result.plan["engine"] is None
    assert len(result.plan["beats"]) == 2


def test_no_model_means_a_failed_result_not_an_exception():
    script = Script(["No local model is selected."], [])
    result = generate.generate_plan("AVL", limits=limits(), call=script)
    assert result.outcome == "failed" and result.plan is None
    assert "local model" in result.reason


def test_stopping_partway_keeps_a_playable_plan():
    script = Script([AVL_OUTLINE], [narration("a"), narration("b"), narration("c"), narration("d")])
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    result = generate.generate_plan("AVL", limits=limits(), call=script, cancelled=stop)
    assert result.outcome == "partial" and result.report.ok
    assert len(result.plan["beats"]) == 4
    assert "Insert 10" in result.plan["beats"][2]["say"], "unfinished beats keep computed captions"


def test_a_depth_change_renarrates_without_touching_the_engine():
    script = Script([AVL_OUTLINE], [narration(str(i)) for i in range(4)])
    first = generate.generate_plan("AVL", limits=limits(), call=script)
    again = Script([], [narration(f"Detailed {i}.") for i in range(4)])
    detailed = generate.renarrate(first.plan, level="detailed", limits=limits(), call=again)
    assert detailed.plan["engine"] == first.plan["engine"]
    assert [b["steps"] for b in detailed.plan["beats"]] == [b["steps"] for b in first.plan["beats"]]
    assert detailed.plan["level"] == "detailed"
    assert detailed.plan["beats"][0]["say"] == "Detailed 0."
    assert all(s is not plan_schema.OUTLINE_SCHEMA for s, _ in again.calls)


def test_prompts_list_the_engines_and_the_shapes():
    msgs = prompts.outline_messages("AVL rotations", level="beginner", brief=None, sources=None,
                                    max_objects=20, max_beats=10)
    text = " ".join(m["content"] for m in msgs)
    assert "avl" in text and "binary_search" in text
    beat = prompts.narration_messages(title="AVL", level="beginner", brief=None, goal="",
                                      steps=["Insert 30."], drawn=["n30"], sources=None,
                                      max_words=40)
    btext = " ".join(m["content"] for m in beat)
    assert "callout" in btext and "40" in btext and "n30" in btext


# ── service ──────────────────────────────────────────────────────────────────
@pytest.fixture
def clean_runs():
    with db.tx() as c:
        c.execute("DELETE FROM study_plan_runs")
    yield
    with db.tx() as c:
        c.execute("DELETE FROM study_plan_runs")


def test_build_plan_streams_frames_and_records_a_run(clean_runs, fresh_db):
    events = []
    script = Script([AVL_OUTLINE], [narration(str(i)) for i in range(4)])
    out = service.build_plan("AVL rotations", call=script,
                             emit=lambda kind, payload: events.append((kind, payload)))
    assert out["outcome"] == "ok"
    kinds = [k for k, _ in events]
    assert kinds[0] == "lesson.plan_ready" and kinds.count("lesson.beat") == 4
    beat0 = next(p for k, p in events if k == "lesson.beat")
    assert beat0["index"] == 0 and beat0["frames"] and beat0["duration_s"] > 0
    row = db.connect().execute("SELECT * FROM study_plan_runs").fetchone()
    assert row["outcome"] == "ok" and row["beats"] == 4 and row["engine"] == "avl"


def test_build_plan_failure_emits_a_fallback_event_and_records_it(clean_runs, fresh_db):
    events = []
    script = Script(["No local model is selected."], [])
    out = service.build_plan("AVL", call=script,
                             emit=lambda kind, payload: events.append((kind, payload)))
    assert out["outcome"] == "failed"
    assert [k for k, _ in events] == ["lesson.fallback"]
    assert "local model" in events[0][1]["reason"]
    row = db.connect().execute("SELECT outcome FROM study_plan_runs").fetchone()
    assert row["outcome"] == "failed"


# ── junk from the model never escapes as an exception ────────────────────────
@pytest.mark.parametrize("engine", [
    {"name": "search", "params": {"array": [1, 3, 5, 7]},
     "ops": [{"op": "binary_search", "args": {"target": "5"}}]},
    {"name": "graph", "params": {"nodes": ["a", "b"], "edges": [["a"]]},
     "ops": [{"op": "bfs", "args": {"start": "a"}}]},
    {"name": "avl", "params": ["keys"], "ops": [{"op": "insert", "args": [1]}]},
    {"name": "linear", "params": {"kind": ["stack"]}, "ops": [{"op": ["push"], "args": {}}]},
])
def test_an_outline_the_engines_cant_run_still_gives_a_lesson(engine):
    bad = {**AVL_OUTLINE, "engine": engine}
    out = generate.generate_plan("t", level="beginner", brief=None, sources=None,
                                 limits=limits(), call=Script([bad, bad], []))
    assert out.outcome in ("ok", "fallback")
    assert out.plan is not None and out.plan["engine"] is None


def test_a_search_prediction_says_what_it_is_looking_for():
    from primnox2.study import engines
    steps = engines.run("search", [("binary_search", {"target": 23})], array=[2, 5, 8, 12, 16, 23, 38])
    ask = next(s for s in steps if s.kind == "mid")
    reveal = steps[steps.index(ask) + 1]
    assert skeleton.predict("search", ask, reveal)["question"].startswith("We're looking for 23.")


# Live run, 2026-11-20: "प्रकाश संश्लेषण क्या है" (what is photosynthesis) got a
# lesson entirely in English, with no word about it: no prompt said which
# language to write in. Each stage now says to follow the learner's.
def test_every_study_prompt_says_to_write_in_the_learners_language():
    from primnox2.study import ask, lessons, prompts
    outline = prompts.outline_messages("प्रकाश संश्लेषण क्या है", level="beginner", brief=None,
                                       sources=None, max_objects=8, max_beats=6)
    narrations = [prompts.narration_messages(title="t", level="beginner", brief=None, goal="g",
                                             steps=[], drawn=[], sources=None, max_words=40,
                                             can_draw=can_draw) for can_draw in (True, False)]
    board = ask.board_at(lessons.create("AVL rotations", quick=True)["lesson"], 0)
    tutor = ask.messages(board, "ye kya hai?", [], 60)
    for msgs in (outline, *narrations, tutor):
        assert "language" in msgs[0]["content"].lower(), msgs[0]["content"][:120]


# Live run, 2026-11-20: a diagram's asked-about arrow is a step of its own (the
# question comes before it), and the model narrated it by describing the part
# again — "Water comes up from the roots…", then "Water flows from the roots…".
# An arrow-only step is told it is about the arrow.
def test_an_arrow_only_diagram_step_is_told_to_explain_the_link():
    parts = ["sun", "leaf", "water", "sugar"]
    ops = [{"op": "add", "args": {"id": parts[0], "label": "Sunlight"}}]
    for prev, part in zip(parts, parts[1:]):
        ops += [{"op": "add", "args": {"id": part, "label": part.title()}},
                {"op": "connect", "args": {"from": prev, "to": part, "label": "feeds"}}]
    outline = {"title": "Photosynthesis", "concepts": [], "beat_goals": [],
               "engine": {"name": "diagram", "params": {}, "ops": ops}}
    words = ["Sunlight reaches green cells first.", "Leaves hold tiny openings underneath.",
             "Roots pull moisture upward steadily.", "Sugar stores energy for later growth.",
             "Chlorophyll absorbs mostly red light.", "Oxygen leaves through those openings.",
             "Night pauses the light reactions.", "Starch keeps surplus sugar safely."]
    script = Script([outline], [narration(w) for w in words])
    result = generate.generate_plan("photosynthesis", limits=limits(), call=script)
    from primnox2.study import engines
    steps = engines.run("diagram", [(o["op"], o["args"]) for o in ops])
    arrow_only = [b for b in result.plan["beats"]
                  if all(steps[k].kind == "connect" for k in range(b["steps"][0], b["steps"][1] + 1))]
    assert arrow_only, [b["steps"] for b in result.plan["beats"]]
    hinted = [m for schema, m in script.calls if schema is not plan_schema.OUTLINE_SCHEMA
              and "describing the parts again" in m[1]["content"]]
    assert len(hinted) == len(arrow_only)
    assert all("arrow" in m[1]["content"].lower() for m in hinted)


# ── narration in runs (drawing.narration_batch) ──────────────────────────────
def batch(*says, **extra):
    return {"beats": [narration(s, **extra) for s in says]}


def test_a_run_of_beats_comes_from_one_call():
    script = Script([AVL_OUTLINE], [batch("A.", "B.", "C.", "D.")])
    seen = []
    result = generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script,
                                    on_beat=lambda i, plan: seen.append(i))
    assert len(script.calls) == 2, "the outline and one call for all four beats"
    assert script.calls[1][0] is prompts.BATCH_SCHEMA
    assert result.outcome == "ok" and result.report.ok and seen == [0, 1, 2, 3]
    assert [b["say"] for b in result.plan["beats"]] == ["A.", "B.", "C.", "D."]


def test_a_run_never_overwrites_steps_or_predictions():
    odd = {"beats": [narration("A.", steps=[4], predict=None) for _ in range(4)]}
    result = generate.generate_plan("AVL", limits=limits(narration_batch=4),
                                    call=Script([AVL_OUTLINE], [odd]))
    assert result.plan["beats"][2]["steps"] == [2, 3]
    assert result.plan["beats"][2]["predict"] is not None


def test_the_beats_of_a_run_are_written_in_the_size_asked_for():
    script = Script([AVL_OUTLINE], [batch("A.", "B."), batch("C.", "D.")])
    result = generate.generate_plan("AVL", limits=limits(narration_batch=2), call=script)
    assert [s is prompts.BATCH_SCHEMA for s, _ in script.calls] == [False, True, True]
    assert [b["say"] for b in result.plan["beats"]] == ["A.", "B.", "C.", "D."]


def test_a_beat_of_a_run_that_fails_the_checks_is_written_again_on_its_own():
    long_ = " ".join(["word"] * 80)
    script = Script([AVL_OUTLINE], [batch("A.", long_, "C.", "D."), narration("B, rewritten.")])
    result = generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script)
    assert len(script.calls) == 3, "outline, the run, then only the one beat"
    assert script.calls[2][0] is prompts.NARRATION_SCHEMA
    assert [b["say"] for b in result.plan["beats"]] == ["A.", "B, rewritten.", "C.", "D."]
    assert result.outcome == "ok" and result.fallback_beats == 0


def test_a_beat_of_a_run_that_fails_its_repair_too_keeps_its_computed_caption():
    long_ = " ".join(["word"] * 80)
    script = Script([AVL_OUTLINE], [batch("A.", long_, "C.", "D."), narration(long_), narration(long_)])
    result = generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script)
    assert result.report.ok and result.fallback_beats == 1 and result.outcome == "fallback"
    assert "Insert 20" in result.plan["beats"][1]["say"]
    assert result.plan["beats"][0]["say"] == "A."


def test_a_reply_without_beats_turns_the_rest_back_into_one_call_per_beat():
    script = Script([AVL_OUTLINE], [{"oops": 1}])
    result = generate.generate_plan("AVL", limits=limits(narration_batch=2), call=script)
    schemas = [s for s, _ in script.calls]
    assert schemas.count(prompts.BATCH_SCHEMA) == 1, "it does not try a second run"
    assert schemas.count(prompts.NARRATION_SCHEMA) == 4
    assert result.report.ok and result.outcome == "ok"
    assert any("one by one" in f for f in result.failures)


def test_a_failed_call_for_a_run_still_gives_a_playable_lesson():
    script = Script([AVL_OUTLINE], ["The model didn't answer."])
    result = generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script)
    assert result.report.ok and len(result.plan["beats"]) == 4
    assert any("The model didn't answer." in f for f in result.failures)


def test_a_run_is_given_each_beats_computed_steps_and_the_pages_once():
    script = Script([AVL_OUTLINE], [batch("A.", "B.", "C.", "D.")])
    generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script,
                           sources=[{"asset_id": "as_41", "page": 312, "text": PAGE}])
    system, user = [m["content"] for m in script.calls[1][1]]
    assert "exactly 4 entries" in system
    assert user.count(PAGE[:40]) == 1, "source pages are sent once, not once per beat"
    for k in range(1, 5):
        assert f"Beat {k} of the lesson" in user
    assert "Insert 20" in user


def test_stopping_partway_through_a_run_keeps_the_rest_computed():
    script = Script([AVL_OUTLINE], [batch("A.", "B.", "C.", "D.")])
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    result = generate.generate_plan("AVL", limits=limits(narration_batch=4), call=script, cancelled=stop)
    assert result.outcome == "partial" and result.report.ok
    assert result.plan["beats"][0]["say"] == "A."
    assert "Insert 20" in result.plan["beats"][1]["say"]


def test_a_depth_change_can_renarrate_in_one_call_too():
    first = generate.generate_plan("AVL", limits=limits(), call=Script([AVL_OUTLINE], [narration(str(i)) for i in range(4)]))
    again = Script([], [batch("W.", "X.", "Y.", "Z.")])
    detailed = generate.renarrate(first.plan, level="detailed", limits=limits(narration_batch=4), call=again)
    assert len(again.calls) == 1
    assert [b["say"] for b in detailed.plan["beats"]] == ["W.", "X.", "Y.", "Z."]


def test_which_models_write_in_runs_when_the_setting_is_automatic(monkeypatch):
    from primnox2.models import oneshot
    auto = limits(narration_batch=0)
    assert generate.batch_size(auto, Script([], []), 9) == 9, "any model that is not the local one"
    monkeypatch.setattr(oneshot, "active_is_local", lambda: True)
    assert generate.batch_size(auto, oneshot.complete_json_any, 9) == 1, "a local model starts sooner"
    monkeypatch.setattr(oneshot, "active_is_local", lambda: False)
    assert generate.batch_size(auto, oneshot.complete_json_any, 9) == 9
    assert generate.batch_size(limits(narration_batch=1), Script([], []), 9) == 1
    assert generate.batch_size(limits(narration_batch=5), oneshot.complete_json_any, 3) == 3


def test_the_setting_is_on_automatic_unless_code_builds_its_own_limits():
    assert generate.Limits.from_tunables().narration_batch == 0
    assert generate.Limits().narration_batch == 1
