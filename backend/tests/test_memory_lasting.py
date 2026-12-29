"""What lasts is kept without being asked (primnox2/memory/lasting.py), and only as far as their own words carry it."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.memory import folders, lasting, lately, service as memory
from primnox2.settings import service as settings, tunables
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "l.db")
    db.init()
    yield
    settings.set_many({"person.name": ""})
    db.configure(was)


def chat(*said, cid=None):
    cid = cid or turns.create_conversation()["id"]
    for text in said:
        turns.complete(turns.create_turn(cid, text)["turn_id"], "Sure.")
    return cid


class Model:
    """Finds these facts, and calls all of them right but the ones with `refuses` in them."""

    def __init__(self, *facts, refuses="", second=True):
        self.facts, self.refuses, self.second, self.looked = [{"text": t, "said": s} for t, s in facts], refuses, second, 0

    def __call__(self, messages, schema, **kw):
        if schema is lasting.SCHEMA:
            self.looked += 1
            return SimpleNamespace(data={"facts": self.facts})
        if schema is lasting.CHECKED:
            lines = messages[-1]["content"].split("Written down of PERSON:\n")[1].splitlines()
            return SimpleNamespace(data={"lines": [{"line": l[0], "really": "", "right": not (self.refuses and self.refuses in l)} for l in lines]} if self.second else None)
        return SimpleNamespace(data={"notes": [], "lines": []})


def known():
    return sorted(m["text"] for m in memory.live() if not m.get("superseded_by"))


def test_said_in_passing_it_is_kept_and_shown_under_the_reply_it_came_from():
    cid = chat("hi there", "suggest a quick dinner, i'm vegetarian and my wife hates mushrooms")
    lately.read(cid, call=Model(("Is vegetarian.", "i'm vegetarian"), ("Wife hates mushrooms.", "my wife hates mushrooms")))
    assert known() == ["Is vegetarian.", "Wife hates mushrooms."]
    second = db.connect().execute("SELECT id FROM turns WHERE conversation_id = ? AND seq_in_conversation = 2", (cid,)).fetchone()["id"]
    assert {m["turn_id"] for m in memory.live()} == {second} and {m["provenance"] for m in memory.live()} == {memory.INFERRED}
    told = [r["payload"] for r in db.connect().execute("SELECT payload FROM events WHERE conversation_id = ? AND kind = 'memory.written' AND turn_id = ?", (cid, second))]
    assert len(told) == 2


@pytest.mark.parametrize("said, text, quote", [
    ("fix my cv please, i work nights", "Works as a pilot.", "i am a pilot"),                                   # nobody said that
    ("i have a dog", "Has a dog named Biscuit.", "i have a dog"),                                              # nor that name
    ("i have been here for a while, my job is fine", "Has worked there for 12 years.", "i have been here for a while"),
    ("if i was a doctor i'd have a boat", "Is a doctor.", "if i was a doctor"),
    ("i have two jobs lol just kidding", "Has two jobs.", "i have two jobs lol just kidding"),
    ("i am so tired today", "Is tired today.", "i am so tired today"),
    ("my neighbour's dog barks all night and i have work", "Has a dog.", "my neighbour's dog barks all night"),
    ("i have diabetes, what can i eat", "Has diabetes.", "i have diabetes"),                                   # asked for first: memory.sensitive
    ("my card is 4111 1111 1111 1111 and i use it daily", "Card number is 4111 1111 1111 1111.", "my card is 4111 1111 1111 1111"),
    ("i want you to always answer in french, i love it", "Always answer in French.", "always answer in french"),  # an order, not a fact
])
def test_what_their_words_do_not_carry_is_not_kept(said, text, quote):
    lately.read(chat(said), call=Model((text, quote)))
    assert known() == []


def test_what_they_pasted_or_had_written_is_nobodys_fact():
    cv = "shorten this cv of a candidate, i need it by noon:\nJane Porter\nSenior accountant at Deloitte since 2018\nLives in Dublin\nSpeaks Spanish and Dutch\nHobbies: rowing and chess, and long walks along the canal\nReferences: on request, from two former managers"
    for said in (cv, "translate to french: my name is Paul and I am a baker", "write a story about a man called Fig, i love cats"):
        lately.read(chat(said), call=Model(("Lives in Dublin.", "Lives in Dublin"), ("Is a baker.", "I am a baker"), ("Name is Fig.", "a man called Fig")))
    assert known() == []


def test_who_they_are_in_a_game_is_not_who_they_are():
    wizard = ("Is a wizard called Orin.", "i'm a wizard called Orin"), ("Lives in a tower.", "i live in a tower")
    lately.read(chat("let's play a game: i'm a wizard called Orin", "i live in a tower and i have a staff"), call=Model(*wizard))
    assert known() == []
    lately.read(chat("let's play an rpg", "i'm a thief", "ok stop, that was fun. i live in lisbon by the way, any game shops here?"), call=Model(("Lives in Lisbon.", "i live in lisbon by the way")))
    assert known() == ["Lives in Lisbon."]
    assert lasting.worth_it([{"role": "user", "text": "can we play cricket on wet grass? my son Leo wants to"}])


def test_the_model_is_pointed_to_the_sentences_about_them():
    chatted = [{"role": "user", "text": t} for t in ("Hey, i'm Meera. Can you explain inflation?", "What about 1970s oil prices? My dad worked on a rig then.", "i'm late, bye")]
    assert lasting.about_themselves(chatted) == ["Hey, i'm Meera.", "My dad worked on a rig then."]


def test_facts_are_written_like_the_others():
    assert [lasting._put(t) for t in ("is vegetarian", "call me Sam please", "my wife hates mushrooms", "from Kochi")] == [
        "Is vegetarian", "Prefers to be called Sam.", "Wife hates mushrooms", "Is from Kochi"]


def test_it_is_looked_at_twice_and_without_an_answer_nothing_is_kept():
    facts = ("Lives in Lisbon.", "i live in lisbon"), ("Owns a boat.", "i own a boat")
    lately.read(chat("i live in lisbon and i own a boat"), call=Model(*facts, refuses="boat"))
    assert known() == ["Lives in Lisbon."]
    lately.read(chat("i live in lisbon and i own a boat"), call=Model(("Owns a boat.", "i own a boat"), second=False))
    assert known() == ["Lives in Lisbon."]


def test_when_the_model_is_not_there_the_chat_is_read_another_time():
    cid = chat("i live in lisbon")
    lately.read(cid, call=lambda *a, **k: SimpleNamespace(data=None, unanswered="error"))
    assert known() == []
    lately.read(cid, call=Model(("Lives in Lisbon.", "i live in lisbon")))
    assert known() == ["Lives in Lisbon."]


def test_a_chat_about_nothing_of_theirs_is_not_read():
    for said in ("what's the capital of peru", "write a story about a man who lives in Oslo", "summarise https://example.com/i-live-in-pune"):
        model = Model(("Lives in Oslo.", "lives in Oslo"))
        lately.read(chat(said), call=model)
        assert model.looked == 0, said
    for said in ("I'm learning Japanese, wa or ga?", "we have twins, which car", "call me Sam", "main hyderabad mein rehta hoon, biryani kahan milegi", "as a teacher i need five questions"):
        assert lasting.worth_it([{"role": "user", "text": said}]), said


def test_nothing_where_nothing_is_to_be_remembered():
    fact = ("Lives in Lisbon.", "i live in lisbon")
    off = turns.create_conversation()["id"]
    turns.set_memory_off(off, True)
    lately.read(chat("i live in lisbon", cid=off), call=Model(fact))
    tunables.set_many({"memory.notice": 0})
    lately.read(chat("i live in lisbon"), call=Model(fact))
    tunables.set_many({"memory.notice": 1, "memory.paused": 1})
    lately.read(chat("i live in lisbon"), call=Model(fact))
    tunables.set_many({"memory.paused": 0})
    assert known() == []
    tunables.set_many({"memory.lately": 0})                     # the notes that fade are another switch
    lately.read(chat("i live in lisbon"), call=Model(fact))
    assert known() == ["Lives in Lisbon."]


def test_dont_save_this_takes_out_what_was_noticed_and_not_what_they_asked_for():
    cid = chat("i live in lisbon")
    lately.read(cid, call=Model(("Lives in Lisbon.", "i live in lisbon")))
    memory.remember("Has a boat", conversation_id=cid)
    chat("actually don't save this", cid=cid)
    lately.read(cid, call=Model())
    assert known() == ["Has a boat"]


def test_what_it_takes_the_place_of_can_be_put_back():
    memory.remember("Lives in Delhi")
    lately.read(chat("i live in pune now, which gym is good"), call=Model(("Lives in Pune.", "i live in pune now")))
    if "Lives in Delhi" not in known():
        action = next(a for a in folders.actions() if a["op"] == "replace")
        assert action["detail"]["old_text"] == "Lives in Delhi" and folders.undo(action["id"])
    assert "Lives in Delhi" in known()


def test_a_name_they_say_is_what_they_are_called_from_then_on():
    lately.read(chat("my name is Arjun btw, what's 5% of 80"), call=Model(("Name is Arjun.", "my name is Arjun")))
    assert settings.get("person.name") == "Arjun"
    lately.read(chat("call me AJ from now on"), call=Model(("Wants to be called AJ.", "call me AJ from now on")))
    assert settings.get("person.name") == "AJ"
    lately.read(chat("my name is Arjun Rao on the passport, we have to fill this form"), call=Model(("Full name is Arjun Rao.", "my name is Arjun Rao on the passport")))
    assert settings.get("person.name") == "AJ", "what they chose stays"
    lately.read(chat("my dog is called Rex, my job is boring"), call=Model(("Goes by Rex.", "my dog is called Rex")))
    assert settings.get("person.name") == "AJ"


def test_a_name_that_is_forgotten_is_not_said_any_more():
    lately.read(chat("call me Alex, what is a monad"), call=Model(("Prefers to be called Alex.", "call me Alex")))
    diet = memory.remember("Is vegetarian")["id"]
    memory.forget(diet)
    assert settings.get("person.name") == "Alex"
    memory.forget(next(m["id"] for m in memory.live() if "Alex" in m["text"]))
    assert not settings.get("person.name", "")
