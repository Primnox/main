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


# ── the notice, kept ─────────────────────────────────────────────────────────
# The notice is not stored on its own: it is the failed checks of the turn, read
# back from `drift_checks`, minus the ones the learner dismissed.
def _now() -> int:
    return int(time.time() * 1000)


def test_a_failed_check_comes_back_as_the_same_notice_after_a_reload(convo, notices):
    turn = turns.create_turn(convo, "what is 2+2?")
    drift.check_chat_turn(convo, turn["turn_id"], "what is 2+2?", "The weather is nice.",
                          call=_judge(("fail", "off topic"), ("pass", "ok")), now_ms=_now())
    time.sleep(0.05)
    shown = next(e["payload"] for e in notices if e.get("turn_id") == turn["turn_id"])
    kept = drift.notices_for(convo)
    assert kept == {turn["turn_id"]: shown}
    assert kept[turn["turn_id"]]["message"] == drift.NOTICE_MESSAGE
    assert kept[turn["turn_id"]]["checks"] == ["answers"]
    assert kept[turn["turn_id"]]["reasons"] == ["The reply does not address the question. off topic"]


def test_every_failed_check_of_a_turn_is_in_its_notice(convo, monkeypatch):
    monkeypatch.setattr(drift, "_session_facts", lambda conversation_id: ["The user has 3 cats."])
    turn = turns.create_turn(convo, "q")
    drift.check_chat_turn(convo, turn["turn_id"], "q", "a", call=_judge(("fail", "no"), ("fail", "says 4")),
                          now_ms=_now())
    notice = drift.notices_for(convo)[turn["turn_id"]]
    assert notice["checks"] == ["answers", "contradiction"]
    assert len(notice["reasons"]) == 2


def test_a_reply_that_passed_or_was_not_judged_has_no_notice_to_come_back(convo):
    ok = turns.create_turn(convo, "hi")
    drift.check_chat_turn(convo, ok["turn_id"], "hi", "hello", call=_judge(("pass", "ok"), ("pass", "ok")),
                          now_ms=_now())
    unjudged = turns.create_turn(convo, "hi again")
    drift.check_chat_turn(convo, unjudged["turn_id"], "hi again", "hello", call=_judge(), now_ms=_now())
    assert drift.notices_for(convo) == {}


def test_notices_are_per_conversation(convo):
    other = turns.create_conversation("Another chat")["id"]
    turn = turns.create_turn(convo, "q")
    drift.check_chat_turn(convo, turn["turn_id"], "q", "a", call=_judge(("fail", "no"), ("pass", "ok")),
                          now_ms=_now())
    assert drift.notices_for(other) == {}
    assert list(drift.notices_for(convo)) == [turn["turn_id"]]


def test_a_dismissed_notice_stays_dismissed(convo):
    turn = turns.create_turn(convo, "q")
    drift.check_chat_turn(convo, turn["turn_id"], "q", "a", call=_judge(("fail", "no"), ("pass", "ok")),
                          now_ms=_now())
    assert drift.dismiss_notice(turn["turn_id"], now_ms=_now()) == 1
    assert drift.notices_for(convo) == {}
    # Twice is the same as once: a double click is not an error.
    assert drift.dismiss_notice(turn["turn_id"], now_ms=_now()) == 0
    assert drift.notices_for(convo) == {}


def test_dismissing_a_notice_does_not_change_what_the_diagnostics_count(convo):
    now = _now()
    turn = turns.create_turn(convo, "q")
    before = drift.summary(30, now_ms=now)["checks"]["answers"]["failed"]
    drift.check_chat_turn(convo, turn["turn_id"], "q", "a", call=_judge(("fail", "no"), ("pass", "ok")), now_ms=now)
    drift.dismiss_notice(turn["turn_id"], now_ms=now)
    assert drift.summary(30, now_ms=now)["checks"]["answers"]["failed"] == before + 1


def test_dismissing_one_turns_notice_leaves_the_others(convo):
    first, second = turns.create_turn(convo, "one"), turns.create_turn(convo, "two")
    for t in (first, second):
        drift.check_chat_turn(convo, t["turn_id"], "q", "a", call=_judge(("fail", "no"), ("pass", "ok")),
                              now_ms=_now())
    drift.dismiss_notice(first["turn_id"], now_ms=_now())
    assert list(drift.notices_for(convo)) == [second["turn_id"]]


def test_a_notice_ages_out_with_the_rest_of_the_record(convo):
    turn = turns.create_turn(convo, "q")
    drift.check_chat_turn(convo, turn["turn_id"], "q", "a", call=_judge(("fail", "no"), ("pass", "ok")),
                          now_ms=_now() - 40 * 86_400_000)
    drift.prune(30, now_ms=_now())
    assert drift.notices_for(convo) == {}


def test_an_incognito_chat_writes_no_check_rows_and_has_no_notice():
    cid = turns.create_conversation("Private", incognito=True)["id"]
    turn = turns.create_turn(cid, "secret question")
    assert drift.schedule_chat_turn(cid, turn["turn_id"], "secret question", "a reply",
                                    incognito=turns.is_incognito(cid)) is False
    assert db.connect().execute("SELECT COUNT(*) AS n FROM drift_checks WHERE scope_id = ?", (cid,)).fetchone()["n"] == 0
    assert drift.notices_for(cid) == {}
    # And a dismiss for it has nothing to write to.
    assert drift.dismiss_notice(turn["turn_id"], now_ms=_now()) == 0


# ── when it runs at all ──────────────────────────────────────────────────────
def test_chat_checks_are_off_unless_the_setting_turns_them_on(monkeypatch):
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
