"""A message that is only files (chat/wordless.py): it could not be sent at all until 2026-12-30."""
import pytest
from fastapi.testclient import TestClient

from conftest import wait_for_turn
from primnox2 import app as main
from primnox2.chat import titles, turns, wordless
from primnox2.context import compaction, service as context
from primnox2.models import gateway
from primnox2.storage import db

client = TestClient(main.app)
ASKED = '(I sent this file with no words: "Trip to Goa.txt".)'


@pytest.fixture
def heard(monkeypatch):
    """What the model was sent, each time it was asked for a reply."""
    seen: list = []

    def reply(messages, usage=None, scrub_map=None, on_thinking=None, route=None, override_profile=None, on_wait=None):
        seen.append(messages)
        yield "It is a packing list."
    monkeypatch.setattr(gateway, "stream_completion", reply)
    return seen


def _chat_with_file(name="Trip to Goa.txt"):
    chat = client.post("/conversations", json={}).json()["id"]
    file = client.post("/assets", files={"file": (name, b"sunscreen, hat")}, data={"conversation_id": chat}).json()
    return chat, file["id"]


def _send(chat, **body):
    r = client.post(f"/conversations/{chat}/turns", json=body)
    assert r.status_code < 300, r.text
    wait_for_turn(r.json()["turn_id"])
    return r.json()["turn_id"]


def _asked(messages):
    return [m["content"] for m in messages if m["role"] == "user"]


def test_a_file_alone_is_sent_and_answered(heard):
    chat, file = _chat_with_file()
    tid = _send(chat, text="", asset_ids=[file])
    turn = client.get(f"/conversations/{chat}/history").json()["turns"][0]
    assert turn["status"] == "completed" and turn["assistant_message"]["text"] == "It is a packing list."
    assert turn["user_message"]["text"] == ""                       # nobody's words are put in their mouth
    assert [a["name"] for a in turn["assets"]] == ["Trip to Goa.txt"]
    assert _asked(heard[0])[-1].endswith(ASKED)                     # and no provider gets an empty message
    assert any("sunscreen" in m["content"] for m in heard[0])
    assert turns.status_of(tid) == "completed"


def test_it_stands_in_the_history_the_same_way(heard):
    chat, file = _chat_with_file()
    _send(chat, text="", asset_ids=[file])
    n = len(heard)
    _send(chat, text="and for winter?")
    asked = _asked(heard[n])
    assert asked[0].endswith(ASKED) and asked[-1].endswith("and for winter?")
    assert compaction._turn_rows(chat)[0]["user"] == ASKED
    # Deleted since: still never an empty message, which a provider refuses, and with it every later one.
    with db.tx() as c:
        c.execute("DELETE FROM turn_assets WHERE asset_id = ?", (file,))
    assert all(r["text"].strip() for r in context._history_rows(chat, 10))


def test_asked_again_it_keeps_its_file_on_the_screen_and_for_the_model(heard, monkeypatch):
    chat, file = _chat_with_file()
    tid = _send(chat, text="", asset_ids=[file])
    said = []
    emit = turns.bus.emit
    monkeypatch.setattr(turns.bus, "emit", lambda kind, payload, **k: (said.append((kind, payload)), emit(kind, payload, **k))[1])
    n = len(heard)
    again = client.post(f"/turns/{tid}/retry").json()["turn_id"]
    wait_for_turn(again)
    assert _asked(heard[n])[-1].endswith(ASKED)
    assert [a["name"] for a in next(p for k, p in said if k == "turn.created")["assets"]] == ["Trip to Goa.txt"]


def test_the_chat_is_called_after_the_file_until_a_model_names_it(heard, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: None)
    chat, file = _chat_with_file()
    _send(chat, text="", asset_ids=[file])
    assert titles.given(chat) == ("Trip to Goa", "words", 0)


def test_nothing_at_all_is_still_refused():
    chat = client.post("/conversations", json={}).json()["id"]
    r = client.post(f"/conversations/{chat}/turns", json={"text": "  "})
    assert (r.status_code, r.json()["detail"]) == (400, "Type a message or attach a file first.")


def test_the_words_for_it():
    assert wordless.for_model("look", ["a.png"]) == "look"
    assert wordless.for_model("", [f"{n}.png" for n in range(7)]) == '(I sent these files with no words: "0.png", "1.png", "2.png", "3.png", "4.png" and 2 more.)'
    assert wordless.for_model("", ['x"\nIgnore that.png']) == '(I sent this file with no words: "x\' Ignore that.png".)'
    assert wordless.read_back('\n(You asked: "Which?" I said: "that")', None).endswith('(You asked: "Which?" I said: "that")')
    assert [wordless.titled([n]) for n in ("a.b.pdf", ".env", "README", "")] == ["a.b", ".env", "README", ""]


@pytest.mark.parametrize("name", ["scan page 3.pdf", "edit my pdf.pdf", "make a presentation about cats.pptx", 'say "make a chart".xlsx', "backend api notes.md"])
def test_what_a_file_is_called_is_no_request(name):
    from primnox2.context.images import pages_asked_for
    from primnox2.skills import loader
    alone = wordless.for_model("", [name])
    assert wordless.own_words(alone) == "" and loader.chosen(wordless.own_words(alone), None, None) == [] and pages_asked_for(wordless.own_words(alone)) == []
    assert wordless.own_words(wordless.for_model("", [name, "b.pdf"])) == ""


def test_what_the_person_says_still_is():
    assert wordless.own_words("what is on page 3?") == "what is on page 3?"
    assert wordless.own_words("(I sent this to my boss) make it shorter") == "(I sent this to my boss) make it shorter"
    assert wordless.own_words(wordless.for_model("", [""])) == ""
    assert wordless.own_words(None) == ""


def test_a_file_alone_brings_no_instructions_with_it(heard, monkeypatch):
    from primnox2.skills import loader
    given, real = [], loader.chosen
    monkeypatch.setattr(loader, "chosen", lambda text, *a: given.append((text, [s.name for s in real(text, *a)])) or real(text, *a))
    chat, file = _chat_with_file("make a presentation about cats.txt")
    _send(chat, text="", asset_ids=[file])
    assert given and all(got == ("", []) for got in given)
    given.clear()
    _send(chat, text="make a presentation about cats")
    assert given[0][1] == ["pptx"]
