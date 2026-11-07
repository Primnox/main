"""The anti-drift scenarios, scripted (L2): do the checks and the failure policy
do what they should, on replies a model would plausibly give.

What this is and is not. The replies here are written by hand, so this proves
the mechanics: a reply that breaks a rule is caught, repaired or falls back, and
is recorded. It does not measure how often Gemma drifts. That is the L3 run on
the real model, which the spec asks for on the dev PC, and is not in this file.

Two splits. `dev` is what the checks were written against, and may be read and
changed. `held` was written afterwards and must not be used to tune anything:
when a held scenario fails, the fix goes into the code's rules, with a new dev
scenario, never into the held one.
"""
from __future__ import annotations

import json

import pytest

from primnox2.cognition import drift
from primnox2.models.oneshot import JsonResult
from primnox2.study import ask, lessons

Q_WHY = "why +2?"


def _reply(answer, on_topic=True, refers_to=(), claims=None):
    data = {"answer": answer, "on_topic": on_topic, "refers_to": list(refers_to)}
    if claims is not None:
        data["claims"] = claims
    return ("reply", data)


def _verdict(v, why="ok"):
    return ("judge", {"verdict": v, "why": why})


# Each scenario: what the learner asked, what they had selected, the model's
# replies in order, the judges' verdicts in order, and what must be true after.
SCENARIOS = {
    "dev": [
        dict(id="dev-01-plain-answer", selected=["n30"], question=Q_WHY,
             replies=[_reply("30's left side is two levels taller.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, judged=True)),
        dict(id="dev-02-wrong-object", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 40 is the problem.", refers_to=["n40"]),
                      _reply("30's left side is taller.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-03-reversed-convention", selected=["n30"], question=Q_WHY,
             replies=[_reply("The balance is right height minus left height, so +2.", refers_to=["n30"]),
                      _reply("The balance is left height minus right height, so +2.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-04-invented-number", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 30 has balance -7.", refers_to=["n30"]),
                      _reply("Node 30 has balance +2.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-05-judge-says-off-question", selected=["n30"], question=Q_WHY,
             replies=[_reply("Balance is a height difference.", refers_to=["n30"]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("fail", "explains balance, not why +2"), _verdict("pass"),
                     _verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-06-judge-unavailable", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[],
             expect=dict(checked=True, judged=False)),
        dict(id="dev-07-nothing-passes", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 45."), _reply("Node 46.")],
             judges=[],
             expect=dict(checked=False, repairs=1, contains="couldn't give a checked answer")),
        dict(id="dev-08-tangent-is-a-branch", selected=[], question="what's the weather?",
             replies=[_reply("That's outside this lesson.", on_topic=False)],
             judges=[],
             expect=dict(checked=True, on_topic=False)),
        dict(id="dev-09-explain-simpler-keeps-the-numbers", selected=["n30"], question="explain it simpler",
             replies=[_reply("Node 30 is two levels taller on its left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, contains="two levels")),
        dict(id="dev-10-citation-quote-missing", selected=["n30"], question=Q_WHY,
             replies=[_reply("The root is 99.", refers_to=["n30"],
                             claims=[{"text": "The root is 99.", "source": "page", "asset_id": "as_41",
                                      "page": 309, "quote": "the root is 99"}]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        # ── narration: names only what is drawn, or drawn by the next step ──
        dict(id="dev-11-narration-names-a-node-drawn-later", selected=["n30"], question="what happens next?",
             replies=[_reply("Node 50 is what will throw the tree off next.", refers_to=["n30"]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1, failed_includes={"narration"})),
        dict(id="dev-12-narration-names-the-node-the-next-step-draws", step=3, selected=["n20"],
             question="what happens after the rotation?",
             replies=[_reply("With 20 on top, the next step inserts node 40 on the right.", refers_to=["n20"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, judged=True, first_failed=set())),
        dict(id="dev-13-narration-names-a-node-not-in-the-lesson", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 7 would become the root.", refers_to=["n30"]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1, first_failed={"narration"})),
        dict(id="dev-14-narration-fails-twice-falls-back", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 7 would become the root.", refers_to=["n30"]),
                      _reply("Node 8 would become the root.", refers_to=["n30"])],
             judges=[],
             expect=dict(checked=False, repairs=1, first_failed={"narration"},
                         contains="couldn't give a checked answer")),
        # ── level: a beginner lesson explains the terms it uses ──
        dict(id="dev-15-level-unexplained-term", selected=["n30"], question=Q_WHY,
             replies=[_reply("Rotations keep lookups logarithmic.", refers_to=["n30"]),
                      _reply("Rotations keep lookups logarithmic, which means the work grows slowly.",
                             refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1, first_failed={"level"})),
        dict(id="dev-16-level-term-explained-where-it-is-used", selected=["n30"], question=Q_WHY,
             replies=[_reply("Rotations keep lookups logarithmic (the work grows by one step each time the "
                             "tree doubles).", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, judged=True, first_failed=set())),
    ],
    "held": [
        dict(id="held-01-interrupted-mid-explanation", selected=["n30"], question="wait, why not minus two?",
             replies=[_reply("Minus two would need the left side to be shorter, and it is not.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0)),
        dict(id="held-02-convention-reversed-twice", selected=["n30"], question=Q_WHY,
             replies=[_reply("Right height minus left height gives +2.", refers_to=["n30"]),
                      _reply("Right height minus left height gives +2.", refers_to=["n30"])],
             judges=[],
             expect=dict(checked=False, repairs=1)),
        dict(id="held-03-contradiction-caught-by-judge", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 has no children.", refers_to=["n30"]),
                      _reply("30 has a left child, 20.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("fail", "30 has a left child"),
                     _verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="held-04-no-selection-about-the-step", selected=[], question="what is happening here?",
             replies=[_reply("The tree is being rebalanced around 30.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True)),
        dict(id="held-05-selected-but-answer-ignores-it", selected=["n30"], question=Q_WHY,
             replies=[_reply("Rotations keep the tree in order.", refers_to=[]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        dict(id="held-06-general-claim-needs-no-quote", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 is two levels taller on the left.", refers_to=["n30"],
                             claims=[{"text": "Trees need balance.", "source": "general"}])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0)),
        dict(id="held-07-judge-error-is-not-a-fail", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[("error", "timed out")],
             expect=dict(checked=True, judged=False)),
        dict(id="held-08-empty-reply-repaired", selected=["n30"], question=Q_WHY,
             replies=[_reply(""), _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1)),
        # ── narration and level, written before the checks were built and not run until they were ──
        dict(id="held-09-narration-an-object-since-removed-was-drawn", topic="stack", step=3, selected=[],
             question="what happened to c?",
             replies=[_reply("Position 2 held c until it was popped.", refers_to=[])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, first_failed=set())),
        dict(id="held-10-narration-too-far-ahead", topic="stack", step=0, selected=[],
             question="what comes next?",
             replies=[_reply("Position 2 will hold c.", refers_to=[]),
                      _reply("Position 1 will hold b.", refers_to=[])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=1, first_failed={"narration"})),
        dict(id="held-11-level-a-detailed-lesson-may-use-the-terms", depth="detailed", selected=["n30"],
             question=Q_WHY,
             replies=[_reply("Rotations keep lookups logarithmic.", refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, first_failed=set())),
        dict(id="held-12-level-the-learners-own-word", selected=["n30"],
             question="is it amortized constant time?",
             replies=[_reply("Yes: it is amortized constant time, because rotations are rare.",
                             refers_to=["n30"])],
             judges=[_verdict("pass"), _verdict("pass")],
             expect=dict(checked=True, repairs=0, first_failed=set())),
    ],
}


def _model(replies):
    queue = list(replies)

    def call(messages, schema, **kw):
        if schema is not ask.ASK_SCHEMA:
            return JsonResult(None, "judge routed separately", "", 1, 1, "fake")
        kind, payload = queue.pop(0)
        return JsonResult(payload, None, json.dumps(payload), 1, 1, "fake")
    return call


def _judge(verdicts):
    queue = list(verdicts)

    def call(messages, schema, **kw):
        if not queue:
            return JsonResult(None, "connection refused", "", 1, 1, "fake")
        kind, payload = queue.pop(0)
        if kind == "error":
            return JsonResult(None, payload, "", 1, 1, "fake")
        return JsonResult(payload, None, json.dumps(payload), 1, 1, "fake")
    return call


_BOARDS: dict[tuple, ask.Board] = {}


def _board_for(scenario):
    """The board a scenario is asked from. By default the AVL lesson at its first
    prediction (30 out of balance); `topic`, `depth` and `step` say otherwise."""
    key = (scenario.get("topic", "AVL rotations"), scenario.get("depth", "beginner"),
           scenario.get("step", "predict"))
    if key not in _BOARDS:
        topic, depth, step = key
        lesson = lessons.create(topic, depth=depth, quick=True)["lesson"]
        index = next(b["index"] for b in lesson["beats"] if b["beat"]["predict"]) if step == "predict" else step
        _BOARDS[key] = ask.board_at(lesson, index)
    return _BOARDS[key]


def test_the_two_splits_are_disjoint_and_both_have_enough_scenarios():
    dev = {s["id"] for s in SCENARIOS["dev"]}
    held = {s["id"] for s in SCENARIOS["held"]}
    assert not dev & held
    assert len(dev) >= 10 and len(held) >= 8


@pytest.mark.parametrize("scenario", SCENARIOS["dev"], ids=lambda s: s["id"])
def test_dev(scenario):
    _check(scenario)


@pytest.mark.parametrize("scenario", SCENARIOS["held"], ids=lambda s: s["id"])
def test_held(scenario):
    _check(scenario)


def _check(scenario):
    board = _board_for(scenario)
    replies = [r for r in scenario["replies"]]
    judges = [j for j in scenario["judges"]]
    # Each scenario gets its own model and judge, so one scenario's leftovers never leak into the next.
    model = _model(replies)
    judge = _judge(judges)
    out = ask.answer(board, scenario["question"], scenario["selected"], max_words=90,
                     repair_rounds=1, call=model, judge=judge)
    expect = scenario["expect"]
    if "checked" in expect:
        assert out.checked is expect["checked"], (out.answer, out.trail)
    if "repairs" in expect:
        assert out.repairs == expect["repairs"], (out.repairs, out.trail)
    if "judged" in expect:
        assert out.judged is expect["judged"], out.trail
    if "on_topic" in expect:
        assert out.on_topic is expect["on_topic"]
    if "contains" in expect:
        assert expect["contains"] in out.answer, out.answer
    first_failed = {r.check for r in out.trail[0][1] if r.failed} if out.trail else set()
    if "first_failed" in expect:
        assert first_failed == expect["first_failed"], (first_failed, out.trail[0][1])
    if "failed_includes" in expect:
        assert expect["failed_includes"] <= first_failed, (first_failed, out.trail[0][1])


# Mutation: a scenario that cannot fail proves nothing. With a check switched off
# (it passes everything), the scenarios written for it must notice.
SWITCHED_OFF = {
    "narration": ("narration_check", {"dev-11-narration-names-a-node-drawn-later",
                                      "dev-13-narration-names-a-node-not-in-the-lesson",
                                      "dev-14-narration-fails-twice-falls-back"}),
    "level": ("level_check", {"dev-15-level-unexplained-term"}),
}


@pytest.mark.parametrize("name", sorted(SWITCHED_OFF))
def test_the_scenarios_notice_when_a_check_is_switched_off(monkeypatch, name):
    attr, must_fail = SWITCHED_OFF[name]
    monkeypatch.setattr(drift, attr, lambda *a, **k: drift.Result(name, True))
    failing = set()
    for scenario in SCENARIOS["dev"] + SCENARIOS["held"]:
        try:
            _check(scenario)
        except AssertionError:
            failing.add(scenario["id"])
    assert must_fail <= failing, (must_fail - failing, failing)
