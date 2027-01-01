"""After its first reply, a chat is named by the model in a few words.

The instant name is the first message cut to length ("STOPTEST alpha beta
gamma delta…" in a Code session, a pasted log's first line in a chat). The
model's name replaces it in the background, never a name the person chose,
and a failure leaves the instant one.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

from conftest import run_turn, wait_for_turn

from primnox2.chat import titles, turns
from primnox2.kernel.events import bus


def title_of(cid: str) -> str:
    return next(c["title"] for c in turns.list_conversations(limit=500) if c["id"] == cid)


def answer(title):
    return lambda messages, schema, **kw: SimpleNamespace(data={"title": title} if title is not None else None)


def first_turn(scripted, text="my login form posts twice when I press enter, why? " * 4):
    cid = turns.create_conversation()["id"]
    scripted("Because the submit handler is bound twice.")
    assert wait_for_turn(run_turn(cid, text)) == "completed"
    return cid


def test_the_model_names_it_after_the_first_reply(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)   # the scheduler's own call is tested below
    cid = first_turn(scripted)
    assert title_of(cid).startswith("my login form posts twice")
    seen = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "conversation.titled" else None)
    try:
        assert titles.name_conversation(cid, "q", "r", call=answer('"Login form double submit."')) == "Login form double submit"
    finally:
        bus.unsubscribe(sid)
    assert title_of(cid) == "Login form double submit"
    assert [e["payload"]["title"] for e in seen] == ["Login form double submit"]
    # Named once: a later reply does not rename it again.
    assert titles.name_conversation(cid, "q", "r", call=answer("Something else")) is None
    assert title_of(cid) == "Login form double submit"


def test_a_name_the_person_chose_is_never_replaced(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    turns.rename_conversation(cid, "Form bug")
    assert titles.name_conversation(cid, "q", "r", call=answer("Login form double submit")) is None
    assert title_of(cid) == "Form bug"


def test_a_rename_during_the_call_wins(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)

    def slow(messages, schema, **kw):
        turns.rename_conversation(cid, "Mine")
        return SimpleNamespace(data={"title": "Theirs"})
    assert titles.name_conversation(cid, "q", "r", call=slow) is None
    assert title_of(cid) == "Mine"


def test_no_title_or_an_error_keeps_the_first_message_name(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    before = title_of(cid)
    assert titles.name_conversation(cid, "q", "r", call=answer(None)) is None
    assert titles.name_conversation(cid, "q", "r", call=answer("  ")) is None

    def boom(*a, **k):
        raise RuntimeError("model down")
    assert titles.name_conversation(cid, "q", "r", call=boom) is None
    assert title_of(cid) == before


def test_titles_are_cleaned():
    assert titles.clean('Title: "Fixing the login form."') == "Fixing the login form"
    assert titles.clean("**Rust lifetimes**") == "Rust lifetimes"
    assert titles.clean("x") is None and titles.clean(None) is None
    long = titles.clean("word " * 40)
    assert long.endswith("…") and len(long) <= titles.TITLE_MAX + 1


def test_incognito_chats_are_not_named(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_CHAT_SMART_TITLES", "1")
    cid = turns.create_conversation(incognito=True)["id"]
    assert titles.schedule(cid, "q", "a reply", incognito=True) is False


def test_a_finished_turn_starts_the_naming(scripted, monkeypatch):
    started = []
    monkeypatch.setattr(titles, "schedule", lambda cid, q, r, **k: started.append((cid, r)) or True)
    cid = first_turn(scripted)
    # It starts once the reply is finished, which is when the line above goes on: on a slow computer that was too early (Windows, 2027-01-01).
    deadline = time.time() + 10
    while not started and time.time() < deadline:
        time.sleep(0.02)
    assert started and started[0][0] == cid and "submit handler" in started[0][1]


def test_schedule_runs_in_the_background_and_names_it(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    monkeypatch.undo()
    monkeypatch.setenv("PRIMNOX2_CHAT_SMART_TITLES", "1")
    assert titles.schedule(cid, "q", "a reply", incognito=False, call=answer("Double form submit"))
    deadline = time.time() + 5
    while time.time() < deadline and title_of(cid) != "Double form submit":
        time.sleep(0.05)
    assert title_of(cid) == "Double form submit"


def test_it_can_be_switched_off(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    monkeypatch.undo()
    monkeypatch.setenv("PRIMNOX2_CHAT_SMART_TITLES", "0")
    assert titles.schedule(cid, "q", "a reply", incognito=False, call=answer("x y")) is False


def test_a_code_session_is_named_the_same_way(scripted, monkeypatch, tmp_path):
    """Code sessions are conversations bound to a folder: their first reply
    names them too, so the sessions list stops reading "Line 0 lorem ipsum…"."""
    from primnox2.coding import sessions
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = sessions.create(str(tmp_path))["id"]
    scripted("The handler is bound twice.")
    assert wait_for_turn(run_turn(cid, "Line 0 lorem ipsum dolor sit amet, the form posts twice")) == "completed"
    assert title_of(cid).startswith("Line 0 lorem ipsum")
    assert titles.name_conversation(cid, "q", "r", call=answer("Login form posts twice")) == "Login form posts twice"
    assert title_of(cid) == "Login form posts twice"
