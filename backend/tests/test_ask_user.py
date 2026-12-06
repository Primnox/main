"""Primnox asking, instead of guessing.

The alternative to asking is a guess, and a guess from a small model does not
arrive labelled as one — it arrives as a confident sentence that nothing
downstream can tell apart from an instruction the user gave. This turns the most
expensive class of hallucination, an invented premise the rest of the answer is
built on, into one click.
"""
from __future__ import annotations

import threading
import time

import pytest

from primnox2.tools import builtins
from primnox2.tools.permissions import (ANSWER_TEXT, ANSWER_TIMEOUT, ANSWER_UNCLEAR, broker)
from primnox2.tools.registry import ToolContext, get, tool_names


def _ctx() -> ToolContext:
    return ToolContext(conversation_id=None, turn_id=None)


def _answer_when_asked(pick, timeout=5.0) -> threading.Thread:
    """Answer the first question that appears, the way the UI would."""
    def run():
        deadline = time.time() + timeout
        while time.time() < deadline:
            ids = broker.pending_ids()
            if ids:
                rid = ids[0]
                choice = pick(broker._pending[rid].options)
                broker.resolve(rid, choice)
                return
            time.sleep(0.02)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


# ── the tool exists and is described ─────────────────────────────────────────

def test_the_tool_is_registered():
    assert "ask_user" in tool_names()


def test_it_tells_the_model_to_prefer_asking_over_guessing():
    """The description is the only thing steering when it gets used."""
    d = get("ask_user").description.lower()
    assert "guess" in d, "nothing tells the model why to prefer this"


# ── the shape of a question ──────────────────────────────────────────────────

def test_a_question_needs_real_alternatives():
    """A model that cannot name the options does not yet know what it is
    asking, and an open 'what would you like?' just moves the work back."""
    r = builtins._ask_user({"question": "What should I do?", "options": []}, _ctx())
    assert r["status"] == "error"
    assert "2-4" in r["output"]


def test_an_empty_question_is_refused():
    r = builtins._ask_user({"question": "  ", "options": ["a", "b"]}, _ctx())
    assert r["status"] == "error"


def test_a_comma_string_of_options_is_accepted():
    """Small models send `"a, b"` where the schema says array. Refusing on a
    formatting detail wastes a step for a call that was understood."""
    _answer_when_asked(lambda opts: opts[0]["id"])
    r = builtins._ask_user({"question": "Which?", "options": "Postgres, SQLite"}, _ctx())
    assert r["status"] == "success"
    assert "Postgres" in r["output"]


# ── answering ────────────────────────────────────────────────────────────────

def test_the_chosen_option_comes_back_by_label():
    _answer_when_asked(lambda opts: opts[1]["id"])
    r = builtins._ask_user(
        {"question": "Which database?", "options": ["Postgres", "SQLite"]}, _ctx())
    assert r["status"] == "success"
    assert "SQLite" in r["output"]


def test_none_of_these_is_always_offered():
    """A question with no way to reject the framing forces a wrong answer into
    the record."""
    captured = {}

    def pick(opts):
        captured["ids"] = [o["id"] for o in opts]
        return ANSWER_UNCLEAR

    _answer_when_asked(pick)
    r = builtins._ask_user({"question": "Which?", "options": ["a", "b"]}, _ctx())
    assert ANSWER_UNCLEAR in captured["ids"]
    assert "do not pick one anyway" in r["output"].lower()


def test_an_unoffered_answer_is_not_taken_as_a_choice():
    """Resolving with a value nobody offered would put words in the user's
    mouth — the exact thing this feature exists to prevent."""
    _answer_when_asked(lambda opts: "opt_does_not_exist")
    r = builtins._ask_user({"question": "Which?", "options": ["a", "b"]}, _ctx())
    assert "a" not in r["output"].split(":")[-1].strip()[:3] or "reject" in r["output"].lower()
    assert r["status"] == "success"


def test_silence_is_reported_as_silence_not_as_a_default():
    """Nobody answered is not the same as 'they chose the first one'. The model
    must NOT act on a guess: silence is an error that blocks the dependent action."""
    import primnox2.tools.permissions as perms
    original = perms.DEFAULT_TIMEOUT_S
    perms.DEFAULT_TIMEOUT_S = 1
    try:
        r = builtins._ask_user({"question": "Which?", "options": ["a", "b"]}, _ctx())
    finally:
        perms.DEFAULT_TIMEOUT_S = original
    assert r["summary"] == "no answer"
    assert r["status"] == "error"
    assert "do not perform the action" in r["output"].lower()
    assert "best judgement" not in r["output"].lower()
    assert "a" != r["output"].strip()


# ── the property that matters most ───────────────────────────────────────────

def test_auto_approve_never_answers_a_question(monkeypatch):
    """PRIMNOX2_AUTO_APPROVE=all is a fine default for permissions — the user
    chose not to be interrupted about tools they trust. Applying it here would
    answer, on their behalf, a question asked *because the model did not know*,
    and present the invention as confirmed. Worse than the unaided guess.
    """
    import primnox2.tools.permissions as perms
    monkeypatch.setenv("PRIMNOX2_AUTO_APPROVE", "all")
    monkeypatch.setattr(perms, "DEFAULT_TIMEOUT_S", 1, raising=False)

    r = builtins._ask_user({"question": "Delete which?", "options": ["a", "b"]}, _ctx())
    assert r["summary"] == "no answer", (
        "auto-approve answered a question on the user's behalf: "
        f"{r['output']!r}")


# ── an answer in the person's own words ──────────────────────────────────────
# The options are the model's guess at the alternatives. When the right answer
# is none of them, "None of these" alone sends the model back to guess again;
# the person can say what they meant instead.

def _answer_with_text(text, timeout=5.0) -> threading.Thread:
    def run():
        deadline = time.time() + timeout
        while time.time() < deadline:
            ids = broker.pending_ids()
            if ids:
                broker.resolve(ids[0], ANSWER_TEXT, text=text)
                return
            time.sleep(0.02)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_a_typed_answer_reaches_the_model_in_the_persons_words():
    t = _answer_with_text("  the staging database, not prod  ")
    r = builtins._ask_user({"question": "Which database?", "options": ["prod", "dev"]}, _ctx())
    t.join()
    assert r["status"] == "success"
    assert "the staging database, not prod" in r["output"]
    assert "own words" in r["output"]


def test_an_empty_typed_answer_is_not_an_answer():
    """Blank text must not be reported as something the person said."""
    t = _answer_with_text("   ")
    r = builtins._ask_user({"question": "Which database?", "options": ["prod", "dev"]}, _ctx())
    t.join()
    assert r["summary"] == "none of these"


def test_a_typed_answer_is_kept_to_a_sane_length():
    t = _answer_with_text("x" * 10_000)
    r = builtins._ask_user({"question": "Which?", "options": ["a", "b"]}, _ctx())
    t.join()
    assert len(r["output"]) < 2_500


def test_text_never_turns_a_permission_into_an_allow():
    """Only questions take words: a permission given text is still denied."""
    from primnox2.tools.permissions import DENY, _Pending
    p = _Pending(None, request_id="perm1", options=[{"id": "allow_once"}], kind="permission")
    broker._pending["perm1"] = p
    try:
        broker.resolve("perm1", ANSWER_TEXT, text="yes go ahead")
        assert p.choice == DENY
    finally:
        broker._pending.pop("perm1", None)


def test_the_typed_answer_is_announced_with_the_resolution():
    """So the card can show what was said, after a reload as well."""
    from primnox2.chat import turns
    from primnox2.kernel.events import bus
    seen = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "question.resolved" else None)
    cid = turns.create_conversation()["id"]
    try:
        t = _answer_with_text("the blue one")
        builtins._ask_user({"question": "Which?", "options": ["red", "green"]},
                           ToolContext(conversation_id=cid, turn_id=None))
        t.join()
    finally:
        bus.unsubscribe(sid)
    assert seen and seen[-1]["payload"] == {"job_id": seen[-1]["payload"]["job_id"],
                                            "choice": ANSWER_TEXT, "text": "the blue one"}
