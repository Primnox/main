"""What a chat is called in the list (chat/titles.py): at once its first words, then a name from its model, kept up as the chat goes on.

Written anew with the feature (2027-01-01). A chat that began with "hi" had been "Casual greeting exchange" for good.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from conftest import run_turn, wait_for_turn

from primnox2.chat import tiles, titles, turns
from primnox2.kernel.events import bus
from primnox2.models import oneshot
from primnox2.storage import db

LONG = "my login form posts twice when I press enter, why? " * 4


def title_of(cid: str) -> str:
    return db.connect().execute("SELECT title FROM conversations WHERE id = ?", (cid,)).fetchone()["title"]


@pytest.fixture
def quiet(monkeypatch):
    """No naming but what the test asks for."""
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    monkeypatch.setattr(titles, "begun", lambda *a, **k: False)


@pytest.fixture
def chat(scripted, quiet):
    """A chat, and the next thing said in it."""
    cid = turns.create_conversation()["id"]

    def say(text, reply="Because the submit handler is bound twice."):
        scripted(reply)
        assert wait_for_turn(run_turn(cid, text)) == "completed"
        return turns.current_turn_number(cid)

    return SimpleNamespace(id=cid, say=say)


def says(answer, asked=None):
    def ask(cid, words):
        if asked is not None:
            asked.append(words)
        return answer
    return ask


# ── the first name ──────────────────────────────────────────────────────────

def test_it_has_its_first_words_at_once_and_then_a_name(chat):
    n = chat.say(LONG)
    assert title_of(chat.id).startswith("my login form posts twice")
    seen = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "conversation.titled" else None)
    try:
        assert titles.name(chat.id, n, ask=says('"Login form double submit."')) == "Login form double submit"
    finally:
        bus.unsubscribe(sid)
    assert title_of(chat.id) == "Login form double submit"
    assert [e["payload"]["title"] for e in seen] == ["Login form double submit"]
    assert titles.given(chat.id)[1:] == ("model", 1)


def test_a_greeting_is_not_asked_about_and_the_next_thing_said_is(chat):
    asked = []
    n = chat.say("hi", "Hi! What can I help you with?")
    assert titles.name(chat.id, n, ask=says("Casual greeting", asked)) is None
    assert asked == [] and title_of(chat.id) == "hi"
    n = chat.say("how do i make biryani for 6 ppl", "Soak 3 cups of basmati...")
    assert titles.name(chat.id, n, ask=says("Biryani for six", asked)) == "Biryani for six"
    assert "Person: hi" in asked[0] and "biryani for 6" in asked[0]


@pytest.mark.parametrize("said,nothing", [
    ("hi", True), ("Hey there!!", True), ("yo sup", True), ("what’s up", True), ("ok thanks 👍", True), ("test 123", True), ("नमस्ते", True),
    ("hi, my wifi is slow", False), ("biryani", False), ("मौसम", False), ("2+2?", False), ("thanks, now the second one", False)])
def test_what_says_nothing_yet(said, nothing):
    assert titles.nothing_yet([said]) is nothing


def test_the_model_may_say_that_there_is_nothing_to_go_by_and_is_asked_again(chat):
    n = chat.say("so, about that thing", "Which thing?")
    assert titles.name(chat.id, n, ask=says("-")) is None
    assert titles.given(chat.id)[1] == "words" and titles.due("words", 0, 2)


def test_no_answer_leaves_the_first_words_and_another_chance(chat):
    n = chat.say(LONG)
    assert titles.name(chat.id, n, ask=says(None)) is None
    assert titles.given(chat.id)[1:] == ("words", 0) and title_of(chat.id).startswith("my login form")


# ── who gave it ─────────────────────────────────────────────────────────────

def test_a_name_the_person_gave_is_never_changed(chat):
    n = chat.say(LONG)
    turns.rename_conversation(chat.id, "Ravi’s site")
    assert titles.given(chat.id)[1] == "person"
    assert not any(titles.due("person", 0, r) for r in range(1, 200))
    asked = []
    assert titles.schedule(chat.id) is False and asked == [] and title_of(chat.id) == "Ravi’s site" and n


def test_a_rename_while_it_is_asked_wins(chat):
    n = chat.say(LONG)

    def meanwhile(cid, words):
        turns.rename_conversation(chat.id, "Mine")
        return "The model’s"

    assert titles.name(chat.id, n, ask=meanwhile) is None
    assert title_of(chat.id) == "Mine" and titles.given(chat.id)[1] == "person"


def test_names_from_before_this_was_written_down(chat):
    """The first words are nobody's choice. Anything else may be the person's own, and is taken for it."""
    chat.say(LONG)
    with db.tx() as c:
        c.execute("DELETE FROM conversation_names WHERE conversation_id = ?", (chat.id,))
    assert titles.given(chat.id)[1] == "words"
    with db.tx() as c:                  # as the web cuts it: in the middle of a word
        c.execute("UPDATE conversations SET title = ? WHERE id = ?", (LONG[:39] + "…", chat.id))
    assert titles.given(chat.id)[1] == "words"
    with db.tx() as c:
        c.execute("UPDATE conversations SET title = 'Wedding list' WHERE id = ?", (chat.id,))
    assert titles.given(chat.id)[1] == "person"


# ── later ───────────────────────────────────────────────────────────────────

def test_it_is_looked_at_again_as_the_chat_grows_and_not_at_every_reply():
    looked, at = [], 1
    for replies in range(2, 70):
        if titles.due("model", at, replies):
            looked.append(replies)
            at = replies
    assert looked == list(titles.LOOK_AGAIN)


def test_looked_at_again_it_is_shown_its_name_and_keeps_it(chat):
    n = chat.say(LONG)
    titles.name(chat.id, n, ask=says("Login form double submit"))
    asked = []
    for more in ("and on mobile?", "ok", "one more thing"):
        n = chat.say(more)
    assert titles.name(chat.id, n, ask=says("Login form double submit", asked)) is None
    assert "Its name now: Login form double submit" in asked[0]
    assert titles.given(chat.id) == ("Login form double submit", "model", 4)
    assert titles.name(chat.id, n, ask=says("Goa trip budget")) == "Goa trip budget"


def test_an_old_chat_with_no_name_gets_one_when_it_goes_on():
    assert titles.due("words", 0, 40)
    assert not titles.due("words", 40, 41), "and isn't asked about at every reply when there is nothing to go by"


# ── when they ask for it ────────────────────────────────────────────────────

def test_auto_rename_changes_even_a_name_of_their_own(chat):
    chat.say(LONG)
    turns.rename_conversation(chat.id, "asdf")
    asked = []
    assert titles.now(chat.id, ask=says("Login form double submit", asked))["title"] == "Login form double submit"
    assert "Its name now" not in asked[0], "they want another one, not this one kept"
    assert titles.given(chat.id)[1] == "model"


def test_auto_rename_says_why_not(chat):
    empty = turns.create_conversation()["id"]
    with pytest.raises(titles.NoName, match="nothing in this chat"):
        titles.now(empty, ask=says("x y"))
    chat.say(LONG)
    with pytest.raises(titles.NoName, match="didn’t answer"):
        titles.now(chat.id, ask=says(None))
    secret = turns.create_conversation(incognito=True)["id"]
    with pytest.raises(titles.NoName, match="incognito"):
        titles.now(secret, ask=lambda *a: pytest.fail("it was asked about"))
    with pytest.raises(KeyError):
        titles.now("conv_nowhere")


def test_over_http(chat, monkeypatch):
    from fastapi.testclient import TestClient

    import primnox2.app as app_module
    chat.say(LONG)
    monkeypatch.setattr(titles, "_ask", says("Login form double submit"))
    client = TestClient(app_module.app)
    assert client.post(f"/conversations/{chat.id}/name").json() == {"id": chat.id, "title": "Login form double submit"}
    assert client.post("/conversations/conv_nowhere/name").status_code == 404
    monkeypatch.setattr(titles, "_ask", says(None))
    assert client.post(f"/conversations/{chat.id}/name").status_code == 409


# ── what comes back ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,name", [
    ('"Vite out of memory."', "Vite out of memory"), ("Name: Goa trip budget\nIt fits.", "Goa trip budget"), ("**Rain haiku**", "Rain haiku"),
    ("बहन की शादी का भाषण", "बहन की शादी का भाषण"), ("-", None), ("—", None), ("", None), (None, None), ({"a": 1}, None),
    ("Call 98765 43210 back", None), ("Mail to ravi@example.com", None), ("x" * 300, None)])
def test_names_are_cleaned(raw, name):
    assert titles.clean(raw) == name


def test_a_long_one_is_cut_at_a_word():
    got = titles.clean("A name that goes on for rather longer than there is room in the list")
    assert len(got) <= titles.NAME_MAX + 1 and got.endswith("…") and not got[:-1].endswith(" ")


def test_what_is_shown_of_a_long_chat_is_how_it_began_and_how_it_stands():
    said = [("person" if n % 2 == 0 else "primnox", f"line {n} " + "x" * 2000) for n in range(40)]
    words = titles.script(said)
    assert "line 0 " in words and "line 39 " in words and "line 10 " not in words
    assert len(words) < 4000


# ── when ────────────────────────────────────────────────────────────────────

@pytest.fixture
def real(monkeypatch):
    monkeypatch.setattr(titles, "wanted", lambda: True)
    monkeypatch.setattr(tiles, "wanted", lambda: False)
    asked = []
    monkeypatch.setattr(titles, "_ask", says("Login form double submit", asked))
    return asked


def _named(cid, name, within=5.0):
    ends = time.monotonic() + within
    while title_of(cid) != name and time.monotonic() < ends:
        time.sleep(0.02)
    return title_of(cid) == name


def test_a_cloud_model_names_it_while_the_reply_is_being_written(scripted, real, monkeypatch):
    monkeypatch.setattr(oneshot, "on_this_pc", lambda cid: False)
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = turns.create_conversation()["id"]
    scripted("Because the submit handler is bound twice.")
    assert wait_for_turn(run_turn(cid, LONG)) == "completed"
    assert _named(cid, "Login form double submit"), "its beginning alone is enough: what is done at its end is left out here"


def test_a_model_on_this_pc_is_asked_after_it(scripted, real, monkeypatch):
    monkeypatch.setattr(oneshot, "on_this_pc", lambda cid: True)
    cid = turns.create_conversation()["id"]
    scripted("Because the submit handler is bound twice.")
    assert wait_for_turn(run_turn(cid, LONG)) == "completed"
    assert _named(cid, "Login form double submit")
    assert len(real) == 1 and "Primnox: Because" in real[0]


def test_switched_off_nobody_is_asked(scripted, real, monkeypatch):
    monkeypatch.setattr(titles, "wanted", lambda: False)
    cid = turns.create_conversation()["id"]
    scripted("Because.")
    assert wait_for_turn(run_turn(cid, LONG)) == "completed"
    time.sleep(0.1)
    assert real == [] and title_of(cid).startswith("my login form")


def test_an_incognito_chat_is_never_asked_about(real):
    cid = turns.create_conversation(incognito=True)["id"]
    assert titles.schedule(cid, incognito=True) is False
    titles.begun(cid)
    time.sleep(0.1)
    assert real == []


def test_deleted_with_the_chat(chat):
    chat.say(LONG)
    turns.rename_conversation(chat.id, "Mine")
    turns.delete_conversation(chat.id)
    assert db.connect().execute("SELECT 1 FROM conversation_names WHERE conversation_id = ?", (chat.id,)).fetchone() is None


# ── between the PC and the web ──────────────────────────────────────────────

def test_who_gave_the_name_goes_along(chat, monkeypatch):
    from primnox2.sync import shape
    monkeypatch.setattr(shape, "goes", lambda u, c: True)
    chat.say(LONG)
    assert "named" not in shape._conversation("u", chat.id)
    turns.rename_conversation(chat.id, "Mine")
    assert shape._conversation("u", chat.id)["named"] == "person"
