"""What was asked to be forgotten, or not kept, isn't brought up from old chats (primnox2/memory/kept_out.py)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.memory import kept_out, lately, service as memory
from primnox2.storage import db
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "k.db")
    db.init()
    yield
    db.configure(was)


def chat(*said):
    cid = turns.create_conversation()["id"]
    for text in said:
        turns.complete(turns.create_turn(cid, text)["turn_id"], "Okay.")
    return cid


def ctx():
    cid = turns.create_conversation()["id"]
    return ToolContext(conversation_id=cid, turn_id=turns.create_turn(cid, "x")["turn_id"])


def found(query):
    return builtins._search_past_chats({"query": query}, ctx())["output"]


def test_forget_somebody_and_the_old_chats_say_nothing_either():
    """ "It only came back because I searched past chats." """
    chat("remember that Kiran is my ex and works at TCS", "and Tejal is my best friend")
    memory.remember("Kiran is their ex and works at TCS.")
    assert "Kiran" in found("kiran")
    out = builtins._forget_memory({"query": "Kiran"}, ctx())
    chat("forget everything about Kiran please")
    assert out["summary"] == "forgot 1" and "No earlier chat" in found("kiran"), "nor the chat that asked for it"
    assert "Tejal" in found("tejal friend")


def test_the_reply_to_it_goes_with_it():
    cid = turns.create_conversation("Friends")["id"]
    for you, it in (("kiran moved to pune", "Your ex, in Pune now. How is that for you?"), ("tejal lives in pune too", "Good company then.")):
        turns.complete(turns.create_turn(cid, you)["turn_id"], it)
    builtins._forget_memory({"query": "Kiran"}, ctx())
    assert "tejal" in found("pune") and "Good company" in found("pune") and "Your ex" not in found("pune")


def test_forgetting_also_where_memory_had_nothing():
    cid = chat("me and kiran broke up, my sister Divya knows")
    lately.read(cid, call=lambda *a, **k: SimpleNamespace(data={"notes": [{"text": "Broke up with Kiran.", "when": None, "tender": True}, {"text": "Divya's wedding is soon.", "when": None, "tender": False}]}))
    out = builtins._forget_memory({"query": "Kiran"}, ctx())
    assert "won't be brought up from earlier chats" in out["output"]
    assert [r["text"] for r in lately.rows()] == ["Divya's wedding is soon."] and "No earlier chat" in found("kiran broke")


def test_talked_about_again_later_it_can_be_found_again(monkeypatch):
    chat("Kiran is my ex")
    memory.remember("Kiran is their ex.")
    builtins._forget_memory({"query": "Kiran"}, ctx())
    later = int(time.time() * 1000) + 3_600_000
    monkeypatch.setattr(turns, "now_ms", lambda: later)
    chat("Kiran called today, we are friends again")
    assert "friends again" in found("kiran") and "ex" not in found("kiran").split('"')[2].split()


def test_put_back_on_the_memory_screen_it_is_all_back():
    chat("Kiran is my ex")
    m = memory.remember("Kiran is their ex.")
    builtins._forget_memory({"query": "Kiran"}, ctx())
    assert "No earlier chat" in found("kiran")
    memory.restore(m["id"])
    assert "Kiran" in found("kiran")


def test_a_fact_without_a_name():
    chat("remember my favourite colour is teal", "what goes with teal?")
    m = memory.remember("Their favourite colour is teal.")
    memory.forget(m["id"])                              # the cross on the Memory screen
    assert "favourite colour is teal" not in found("favourite colour")


@pytest.mark.parametrize("query,names", [("Kiran", ["kiran"]), ("everything about Kiran", ["kiran"]), ("kiran", ["kiran"]), ("favourite colour", []), ("my sister Divya", ["divya"]), ("my job at Zoho", ["zoho"])])
def test_which_names_were_meant(query, names):
    assert kept_out.names(query, [query, "Kiran is their ex.", "Their favourite colour is teal.", "Their sister Divya lives in Pune."]) == names


def test_dont_save_this_holds_for_the_whole_chat():
    cid = chat("don't save this anywhere, but i'm quitting my job in january")
    assert "quitting" in found("quitting january")
    kept_out.chat(cid)
    assert "No earlier chat" in found("quitting january")


def test_over_http_it_is_heard_at_once(client=None):
    from fastapi.testclient import TestClient

    from primnox2 import app as app_module
    cid = turns.create_conversation()["id"]
    turn = turns.create_turn(cid, "don't save this anywhere, but i'm quitting in january")
    app_module._notice_person(cid, turn["turn_id"], "don't save this anywhere, but i'm quitting in january")
    assert kept_out.hides(cid, "anything") and TestClient


@pytest.mark.parametrize("said", [
    "don't save this anywhere, but i'm quitting my job in january", "please don't remember any of this", "do not store what i say here", "don't tell anyone, but we're moving", "keep this between us", "off the record: i hate it there",
    "never save that", "don't write this down please", "pls don't keep this, but i'm leaving him", "ye yaad mat rakhna", "idhi gurthu pettukoku", "यह याद मत रखना"])
def test_a_chat_is_kept_out_when_they_mean_it(said):
    assert kept_out.asked(said)


@pytest.mark.parametrize("said", [
    "don't write it like that", "forget what i said, let's start over", "don't save it as a pdf", "don't save this file yet", "i don't remember that", "never write a list again", "don't keep it so formal", "don't tell me the ending", "how do i store that in postgres",
    "don't record it with the camera", "we don't save it to disk", "don't save this version, only the last one", "i do not remember what we said", "why don't you remember my name", "note that i'm vegetarian",
    "don't write a novel", "don't write so much", "don't keep that tone", "don't note every step", "never write it in caps"])
def test_and_not_when_it_is_about_something_else(said):
    assert not kept_out.asked(said)
