"""The tutor's failure policy, end to end through a lesson's question: rules
first, the judges on a reply that passes them, repairs that name what was wrong,
a labelled fallback, and a record of every attempt. The model is scripted; the
judges are scripted separately, so each one's answer is exactly what the test says."""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.cognition import drift
from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import ask, lessons, routes


def reply(answer, on_topic=True, refers_to=(), claims=None):
    data = {"answer": answer, "on_topic": on_topic, "refers_to": list(refers_to)}
    if claims is not None:
        data["claims"] = claims
    return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


class Script:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, schema, **kw):
        self.calls.append((schema, messages))
        item = self.replies.pop(0)
        return JsonResult(None, item, "", 1, 1, "fake") if isinstance(item, str) else item


class Judge:
    """Answers the two judges in turn: `answers`, then `contradiction`, for each reply."""
    def __init__(self, *verdicts):
        self.verdicts = list(verdicts)
        self.asked = []

    def __call__(self, messages, schema, **kw):
        self.asked.append(messages[0]["content"][:40])
        if not self.verdicts:
            return JsonResult(None, "connection refused", "", 1, 1, "fake")
        verdict, why = self.verdicts.pop(0)
        return JsonResult({"verdict": verdict, "why": why}, None, "", 1, 1, "fake")


def board_at_unbalanced(lesson):
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    return ask.board_at(lesson["lesson"], step)


@pytest.fixture()
def board():
    return board_at_unbalanced(lessons.create("AVL rotations", quick=True))


def run(board, *replies, judge=None, retries=1, selected=("n30",)):
    model = Script(*replies)
    out = ask.answer(board, "why +2?", list(selected), max_words=90, repair_rounds=retries,
                     call=model, judge=judge or Judge(("pass", "ok"), ("pass", "ok")))
    return out, model


# ── rules before judges ──────────────────────────────────────────────────────
def test_a_reply_that_passes_the_rules_and_the_judges_is_shown_checked_and_judged(board):
    out, model = run(board, reply("30's left side is two levels taller than its right.", refers_to=["n30"]))
    assert out.checked and out.judged and out.repairs == 0 and len(model.calls) == 1
    names = [r.check for _, results in out.trail for r in results]
    assert {"format", "grounded", "focus", "convention", "citation", "answers", "contradiction"} <= set(names)


def test_the_judges_do_not_run_on_a_reply_the_rules_already_failed(board):
    judge = Judge()
    out, _ = run(board, reply("Node 45 is the problem.", refers_to=["n30"]),
                 reply("Node 30 is two levels taller on the left.", refers_to=["n30"]),
                 judge=judge, retries=1)
    assert out.checked and out.repairs == 1
    assert len(judge.asked) == 2                 # only the second, rule-clean reply was judged


def test_a_reply_about_the_wrong_object_is_repaired_and_the_repair_names_the_selection(board):
    out, model = run(board, reply("Node 40 is the problem.", refers_to=["n40"]),
                     reply("Node 30 is two levels taller on the left.", refers_to=["n30"]))
    assert out.checked and out.repairs == 1
    assert "selected n30" in model.calls[1][1][-1]["content"]


def test_a_reversed_convention_is_repaired_with_the_board_definition(board):
    out, model = run(board, reply("The balance is right height minus left height, so it is +2.", refers_to=["n30"]),
                     reply("The balance is left height minus right height, so it is +2.", refers_to=["n30"]))
    assert out.checked and out.repairs == 1
    assert "left height minus right height" in model.calls[1][1][-1]["content"]


def test_a_quote_that_is_not_on_its_page_is_repaired(board):
    page = {"asset_id": "as_41", "page": 309, "text": "The balance is the left height minus the right height."}
    board.material = [page]
    bad = [{"text": "The root is 99.", "source": "page", "asset_id": "as_41", "page": 309, "quote": "root is 99"}]
    good = [{"text": "The balance is left minus right.", "source": "page", "asset_id": "as_41", "page": 309,
             "quote": "the balance is the left height minus the right height"}]
    out, model = run(board, reply("The root is 99.", refers_to=["n30"], claims=bad),
                     reply("The balance is left minus right.", refers_to=["n30"], claims=good))
    assert out.checked and out.repairs == 1
    assert "is not on that page" in model.calls[1][1][-1]["content"]


# ── judges ───────────────────────────────────────────────────────────────────
def test_a_judge_that_says_the_answer_is_off_the_question_is_repaired_with_its_reason(board):
    judge = Judge(("fail", "It explains balance, not the rotation."), ("pass", "ok"),
                  ("pass", "ok"), ("pass", "ok"))
    out, model = run(board, reply("Balance is the height difference of the two children.", refers_to=["n30"]),
                     reply("Rotate right at 30: the left side is taller.", refers_to=["n30"]), judge=judge)
    assert out.checked and out.repairs == 1
    assert "It explains balance, not the rotation." in model.calls[1][1][-1]["content"]


def test_a_judge_that_cannot_run_does_not_fail_the_reply_and_the_record_says_so(board):
    out, _ = run(board, reply("30's left side is two levels taller.", refers_to=["n30"]),
                 judge=Judge())                  # no verdicts: the local model "does not answer"
    assert out.checked and not out.judged
    assert all(r.passed is None for _, rs in out.trail for r in rs if r.check in drift.JUDGE_CHECKS)


def test_a_question_that_is_off_topic_is_not_judged_as_an_answer(board):
    judge = Judge()
    out, _ = run(board, reply("That's outside this lesson; it is about AVL trees.", on_topic=False), judge=judge,
                 selected=())
    assert out.checked and out.on_topic is False and judge.asked == []


# ── failure policy ───────────────────────────────────────────────────────────
def test_no_repairs_means_a_reply_that_fails_goes_straight_to_the_board(board):
    out, model = run(board, reply("Node 45 is the problem.", refers_to=["n30"]), retries=0)
    assert not out.checked and out.repairs == 0 and len(model.calls) == 1
    assert board.facts["n30"] in out.answer and "couldn't give a checked answer" in out.answer


def test_nothing_selected_and_no_checked_answer_asks_the_learner_which_part_they_mean(board):
    out, _ = run(board, reply("Node 45 is the problem."), retries=0, selected=())
    assert not out.checked and out.answer.endswith("Can you point at the part of the drawing you mean?")


def test_every_attempt_is_kept_in_the_trail_with_its_results(board):
    out, _ = run(board, reply("Node 45."), reply("Node 46."), retries=1)
    assert [attempt for attempt, _ in out.trail] == [0, 1]
    assert all(any(r.failed for r in results) for _, results in out.trail)


# ── the record, through a question asked of a lesson ─────────────────────────
def test_asking_a_lesson_writes_each_attempt_and_the_summary_counts_them(monkeypatch):
    lesson = lessons.create("AVL rotations", quick=True)
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    model = Script(reply("Node 45 is the problem.", refers_to=["n30"]),
                   reply("Node 30 is two levels taller on the left.", refers_to=["n30"]))
    monkeypatch.setattr(ask.oneshot, "complete_json",
                        lambda messages, schema, **kw: model(messages, schema, **kw)
                        if schema is ask.ASK_SCHEMA else JsonResult(None, "judge off", "", 1, 1, "fake"))
    branch = lessons.ask(lesson["id"], "why +2?", ["n30"], step)
    rows = db.connect().execute(
        "SELECT attempt, check_name, passed FROM drift_checks WHERE scope_id = ? AND turn_id = ?",
        (lesson["id"], branch["id"])).fetchall()
    assert {r["attempt"] for r in rows} == {0, 1}
    assert any(r["check_name"] == "grounded" and r["passed"] == 0 for r in rows)
    assert any(r["check_name"] == "answers" and r["passed"] is None for r in rows)
    assert branch["checked"] is True

    app = FastAPI()
    app.include_router(routes.router)
    summary = TestClient(app).get("/drift/summary?days=30").json()
    assert summary["checks"]["grounded"]["failed"] >= 1
    assert summary["checks"]["answers"]["not_judged"] >= 1


# Live run, 2026-11-20: with no model to answer, the board-facts fallback read
# "i4: position 4 holds 5.." — every fact already ends in a full stop, and the
# join added another — and a setup error sat in brackets mid-sentence.
def test_the_facts_fallback_reads_as_clean_sentences(board):
    from primnox2.models import oneshot
    out = ask.answer(board, "why", ["n30"], max_words=90, repair_rounds=0,
                     call=Script(oneshot.NO_LOCAL_MODEL))
    assert ".." not in out.answer and ".)" not in out.answer
    assert out.answer.startswith(oneshot.NO_LOCAL_MODEL)
    nothing_picked = ask.answer(board, "wat", [], max_words=90, repair_rounds=0,
                                call=Script("connection refused"))
    assert ".." not in nothing_picked.answer
    assert "(connection refused)" in nothing_picked.answer
