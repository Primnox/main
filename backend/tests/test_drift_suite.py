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

from primnox2.models.oneshot import JsonResult
from primnox2.study import ask, lessons

Q_WHY = "why +2?"


def _reply(answer, on_topic=True, refers_to=(), claims=None):
    data = {"answer": answer, "on_topic": on_topic, "refers_to": list(refers_to)}
    if claims is not None:
        data["claims"] = claims
    return ("reply", data)


def _judged(answers="yes", why="ok", mistake="", fact=""):
    return ("judge", {"answers": answers, "why": why, "mistake": mistake, "fact": fact,
                      "verdict": "wrong" if mistake else "right"})


# Each scenario: what the learner asked, what they had selected, the model's
# replies in order, what the judge says of each, and what must be true after.
SCENARIOS = {
    "dev": [
        dict(id="dev-01-plain-answer", selected=["n30"], question=Q_WHY,
             replies=[_reply("30's left side is two levels taller.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=0, judged=True)),
        dict(id="dev-02-wrong-object", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 40 is the problem.", refers_to=["n40"]),
                      _reply("30's left side is taller.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-03-reversed-convention", selected=["n30"], question=Q_WHY,
             replies=[_reply("The balance is right height minus left height, so +2.", refers_to=["n30"]),
                      _reply("The balance is left height minus right height, so +2.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-04-invented-number", selected=["n30"], question=Q_WHY,
             replies=[_reply("Node 30 has balance -7.", refers_to=["n30"]),
                      _reply("Node 30 has balance +2.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
        dict(id="dev-05-judge-says-off-question", selected=["n30"], question=Q_WHY,
             replies=[_reply("Balance is a height difference.", refers_to=["n30"]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_judged("no", "explains balance, not why +2"), _judged()],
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
             judges=[_judged()],
             expect=dict(checked=True, contains="two levels")),
        dict(id="dev-10-citation-quote-missing", selected=["n30"], question=Q_WHY,
             replies=[_reply("The root is 99.", refers_to=["n30"],
                             claims=[{"text": "The root is 99.", "source": "page", "asset_id": "as_41",
                                      "page": 309, "quote": "the root is 99"}]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
    ],
    "held": [
        dict(id="held-01-interrupted-mid-explanation", selected=["n30"], question="wait, why not minus two?",
             replies=[_reply("Minus two would need the left side to be shorter, and it is not.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=0)),
        dict(id="held-02-convention-reversed-twice", selected=["n30"], question=Q_WHY,
             replies=[_reply("Right height minus left height gives +2.", refers_to=["n30"]),
                      _reply("Right height minus left height gives +2.", refers_to=["n30"])],
             judges=[],
             expect=dict(checked=False, repairs=1)),
        dict(id="held-03-contradiction-caught-by-judge", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 has no children.", refers_to=["n30"]),
                      _reply("30 has a left child, 20.", refers_to=["n30"])],
             judges=[_judged(mistake="30 has no children", fact="key 30, the root, left child 20"), _judged()],
             expect=dict(checked=True, repairs=1)),
        dict(id="held-03b-a-contradiction-nobody-can-point-at-is-none", selected=["n30"], question=Q_WHY,
             replies=[_reply("Its left side is two levels taller.", refers_to=["n30"])],
             judges=[_judged(mistake="a rotation was performed", fact="the tree is balanced now")],
             expect=dict(checked=True, repairs=0)),
        dict(id="held-04-no-selection-about-the-step", selected=[], question="what is happening here?",
             replies=[_reply("The tree is being rebalanced around 30.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True)),
        dict(id="held-05-selected-but-answer-ignores-it", selected=["n30"], question=Q_WHY,
             replies=[_reply("Rotations keep the tree in order.", refers_to=[]),
                      _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
        dict(id="held-06-general-claim-needs-no-quote", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 is two levels taller on the left.", refers_to=["n30"],
                             claims=[{"text": "Trees need balance.", "source": "general"}])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=0)),
        dict(id="held-07-judge-error-is-not-a-fail", selected=["n30"], question=Q_WHY,
             replies=[_reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[("error", "timed out")],
             expect=dict(checked=True, judged=False)),
        dict(id="held-08-empty-reply-repaired", selected=["n30"], question=Q_WHY,
             replies=[_reply(""), _reply("30 is two levels taller on the left.", refers_to=["n30"])],
             judges=[_judged()],
             expect=dict(checked=True, repairs=1)),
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


@pytest.fixture(scope="module")
def board():
    lesson = lessons.create("AVL rotations", quick=True)
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    return ask.board_at(lesson["lesson"], step)


def test_the_two_splits_are_disjoint_and_both_have_enough_scenarios():
    dev = {s["id"] for s in SCENARIOS["dev"]}
    held = {s["id"] for s in SCENARIOS["held"]}
    assert not dev & held
    assert len(dev) >= 10 and len(held) >= 8


@pytest.mark.parametrize("scenario", SCENARIOS["dev"], ids=lambda s: s["id"])
def test_dev(board, scenario):
    _check(board, scenario)


@pytest.mark.parametrize("scenario", SCENARIOS["held"], ids=lambda s: s["id"])
def test_held(board, scenario):
    _check(board, scenario)


def _check(board, scenario):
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
