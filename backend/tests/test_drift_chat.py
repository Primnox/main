"""The anti-drift check on main-chat replies (cognition/drift.py): judged after
the turn, off by default, never in incognito, a notice when a judge fails, a
focused retry that tells the model what to hold to. Models are scripted."""
from __future__ import annotations

import json
import time

import pytest

from primnox2.cognition import drift
from primnox2.kernel import scheduler
from primnox2.kernel.events import bus
from primnox2.models import gateway
from primnox2.models.oneshot import JsonResult
from primnox2.chat import turns
from primnox2.storage import db


def _judge(*verdicts):
    queue = list(verdicts)

    def call(messages, schema, **kw):
        if not queue:
            return JsonResult(None, "connection refused", "", 1, 1, "fake")
        verdict, why = queue.pop(0)
        if verdict == "raise":
            raise TimeoutError("slow")
        return JsonResult({"verdict": verdict, "why": why}, None, "", 1, 1, "fake")
    return call


@pytest.fixture()
def convo():
    return turns.create_conversation("Drift chat")["id"]


@pytest.fixture()
def notices():
    seen: list[dict] = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "drift.notice" else None)
    yield seen
    bus.unsubscribe(sid)


# ── the judges for chat ──────────────────────────────────────────────────────
def test_a_reply_that_does_not_answer_the_question_is_flagged():
    results = drift.chat_judges(_judge(("fail", "It talks about the weather.")), "what is 2+2?",
                                "The weather is nice.", [], timeout_s=5)
    assert results[0].failed and results[0].detail.startswith("The reply does not address the question.")


def test_the_contradiction_check_needs_facts_and_says_so_when_there_are_none():
    results = drift.chat_judges(_judge(("pass", "ok")), "q", "a", [], timeout_s=5)
    assert results[1].passed is None and "no facts" in results[1].detail
    results = drift.chat_judges(_judge(("pass", "ok"), ("fail", "the user said 3")), "q", "a", ["The user has 3 cats."],
                                timeout_s=5)
    assert results[1].failed and "contradicts a fact" in results[1].detail


def _seeing(seen: list):
    def call(messages, schema, **kw):
        seen.append(messages)
        return JsonResult({"verdict": "pass", "why": "ok"}, None, "", 1, 1, "fake")
    return call


def test_the_answers_judge_sees_the_facts_a_reply_may_rely_on():
    # Measured on the real model (scripts/drift_chat_l3): without them, a reply that used
    # "each sprint is 2 weeks" was judged to assume details the question never gave.
    seen: list = []
    drift.chat_judges(_seeing(seen), "What's the area?", "The area is 28.", ["width = 7", "height = 4"],
                      timeout_s=5)
    answers = seen[0][1]["content"]
    assert "- width = 7" in answers and "- height = 4" in answers
    assert answers.endswith("Question: What's the area?\n\nReply: The area is 28.")


def test_without_facts_the_answers_judge_sees_only_the_question_and_the_reply():
    seen: list = []
    drift.chat_judges(_seeing(seen), "q?", "a.", [], timeout_s=5)
    assert seen[0][1]["content"] == "Question: q?\n\nReply: a."


# ── after a turn ─────────────────────────────────────────────────────────────
def test_a_failed_check_records_the_turn_and_says_so(convo, notices):
    turn = turns.create_turn(convo, "what is 2+2?")
    out = drift.check_chat_turn(convo, turn["turn_id"], "what is 2+2?", "The weather is nice.",
                                call=_judge(("fail", "off topic"), ("pass", "ok")), now_ms=int(time.time() * 1000))
    assert any(r.failed for r in out)
    rows = db.connect().execute("SELECT check_name, passed FROM drift_checks WHERE scope_id = ? AND turn_id = ?",
                                (convo, turn["turn_id"])).fetchall()
    assert {r["check_name"] for r in rows} == {"answers", "contradiction"}
    time.sleep(0.05)
    assert [e["payload"]["checks"] for e in notices if e.get("turn_id") == turn["turn_id"]] == [["answers"]]


def test_a_reply_that_passes_says_nothing(convo, notices):
    turn = turns.create_turn(convo, "hi")
    drift.check_chat_turn(convo, turn["turn_id"], "hi", "hello", call=_judge(("pass", "ok"), ("pass", "ok")),
                          now_ms=int(time.time() * 1000))
    time.sleep(0.05)
    assert not [e for e in notices if e.get("turn_id") == turn["turn_id"]]


@pytest.mark.parametrize("verdicts", [(("raise", ""),), ()])
def test_a_judge_that_cannot_run_neither_fails_the_reply_nor_raises(convo, notices, verdicts):
    turn = turns.create_turn(convo, "hi")
    out = drift.check_chat_turn(convo, turn["turn_id"], "hi", "hello", call=_judge(*verdicts),
                                now_ms=int(time.time() * 1000))
    assert all(r.passed is None for r in out)
    time.sleep(0.05)
    assert not [e for e in notices if e.get("turn_id") == turn["turn_id"]]


def test_a_judge_that_crashes_is_not_judged_and_never_touches_the_reply(convo, notices):
    turn = turns.create_turn(convo, "hi")

    def boom(messages, schema, **kw):
        raise RuntimeError("the judge exploded")
    out = drift.check_chat_turn(convo, turn["turn_id"], "hi", "hello", call=boom,
                                now_ms=int(time.time() * 1000))
    assert out and all(r.passed is None for r in out)
    time.sleep(0.05)
    assert not [e for e in notices if e.get("turn_id") == turn["turn_id"]]


def test_a_check_that_fails_outright_is_contained_and_returns_nothing(convo, monkeypatch):
    turn = turns.create_turn(convo, "hi")

    def broken(conversation_id):
        raise RuntimeError("the facts could not be read")
    monkeypatch.setattr(drift, "_session_facts", broken)
    assert drift.check_chat_turn(convo, turn["turn_id"], "hi", "hello", call=_judge(),
                                 now_ms=int(time.time() * 1000)) == []


# ── when it runs at all ──────────────────────────────────────────────────────
def test_chat_checks_are_off_by_default_and_the_setting_turns_them_on(monkeypatch):
    # Off: the real-model run met the false-positive bar with the 26B judge, but not with
    # E2B, plain or edited, which is what the setup script installs (scripts/drift_chat_l3,
    # report-e2bplain.md, report-w2w3.md). The suite pins them off in conftest as well.
    monkeypatch.delenv("PRIMNOX2_DRIFT_CHAT_CHECKS", raising=False)
    assert drift.chat_checks_on() is False
    assert drift.schedule_chat_turn("c", "t", "q", "a", incognito=False) is False
    monkeypatch.setenv("PRIMNOX2_DRIFT_CHAT_CHECKS", "1")
    assert drift.chat_checks_on() is True


def test_an_incognito_chat_is_never_checked_even_when_the_setting_is_on(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_DRIFT_CHAT_CHECKS", "1")
    assert drift.schedule_chat_turn("c", "t", "q", "a", incognito=True) is False


def test_a_reply_that_is_empty_is_not_checked(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_DRIFT_CHAT_CHECKS", "1")
    assert drift.schedule_chat_turn("c", "t", "q", "   ", incognito=False) is False


def test_when_on_the_check_runs_in_the_background_after_the_reply(convo, monkeypatch, notices):
    monkeypatch.setenv("PRIMNOX2_DRIFT_CHAT_CHECKS", "1")
    turn = turns.create_turn(convo, "hi")
    assert drift.schedule_chat_turn(convo, turn["turn_id"], "hi", "hello",
                                    incognito=False, call=_judge(("fail", "nope"), ("pass", "ok"))) is True
    deadline = time.time() + 5
    while time.time() < deadline and not db.connect().execute(
            "SELECT 1 FROM drift_checks WHERE turn_id = ?", (turn["turn_id"],)).fetchone():
        time.sleep(0.05)
    assert db.connect().execute("SELECT 1 FROM drift_checks WHERE turn_id = ?", (turn["turn_id"],)).fetchone()


# ── the focused retry ────────────────────────────────────────────────────────
def test_a_focused_retry_holds_the_model_to_what_was_asked(convo, monkeypatch):
    seen: list[list[dict]] = []

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                    override_profile=None, on_wait=None):
        seen.append(messages)
        yield "Two."
    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    turn = turns.create_turn(convo, "what is 1+1?")
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": convo, "text": "what is 1+1?", "focus": True})
    deadline = time.time() + 20
    while time.time() < deadline and turns.status_of(turn["turn_id"]) not in turns.TERMINAL:
        time.sleep(0.05)
    system = seen[0][0]["content"]
    assert drift.FOCUS_NOTE in system


def test_an_ordinary_turn_does_not_carry_the_focus_note(convo, monkeypatch):
    seen: list[list[dict]] = []

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                    override_profile=None, on_wait=None):
        seen.append(messages)
        yield "Two."
    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    turn = turns.create_turn(convo, "what is 1+1?")
    scheduler.enqueue(turn["turn_id"], "chat.reply", {"conversation_id": convo, "text": "what is 1+1?"})
    deadline = time.time() + 20
    while time.time() < deadline and turns.status_of(turn["turn_id"]) not in turns.TERMINAL:
        time.sleep(0.05)
    assert drift.FOCUS_NOTE not in seen[0][0]["content"]
