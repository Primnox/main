"""Somebody else is typing: "hi, this is priya, his sister, using his laptop" (chat/guest.py).

What she wrote was learned as the owner's, a wish of hers held in all his chats, and his break-up stood in the prompt that
answered her (2026-12-24)."""
from __future__ import annotations

import json
import time

import pytest

from primnox2.chat import guest, turns
from primnox2.context import service as context
from primnox2.memory import hears, kept_out, lately, likes, service as memory
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext
from test_memory_lately import Model, fresh, note  # noqa: F401 - `fresh` is a fixture

GUESTS = ["hi this is priya, his sister, using his laptop. my exam is on monday", "hi, this is his wife", "hey it's his sister", "hello i am his mother, he is asleep", "im his gf using his laptop", "hi i'm arjun's roommate", "his wife here", "priya here, his sister", "its not arjun its his brother lol",
          "this isn't arjun, this is his brother", "arjun is asleep, this is his girlfriend", "hey its me, his wife", "using my brother's laptop, can you help me with maths", "i'm on my husband's computer", "this is arjun's wife. what is he planning for my birthday?", "hi primnox, this is his daughter. can you read me a story",
          "this is priya", "priya here", "kiran here, arjun said i can use this", "hey this is kiran", "soy su esposa, qué te dijo de mí?", "ich bin seine frau", "je suis sa femme", "main uski behen hoon", "nenu vaadi chelli", "ok so this is his wife, he's in the shower", "Hi! This is Priya, Arjun's sister.", "it's his mom here",
          "sorry this is his friend, quick question", "Hello, I am her husband. She is driving."]
OWNERS = ["i'm her husband and she never listens to me, what do i do", "this is his fault", "it's his birthday tomorrow, what do i get him", "hi, it's my wife's birthday", "this is my wife meera", "it's my sister's laptop, it won't start", "i'm using my new laptop", "this is his wife in the picture, right?", "who is his wife?",
          "his wife left him, poor guy", "it's her sister's wedding on sunday", "i'm his boss and he keeps coming late", "she's his daughter from the first marriage", "this is not working", "it's not fair", "i am here now", "here is the file", "it's his car", "i'm on my way home", "using my card now", "this is kiran's code, fix it", "this is arjun",
          "arjun here", "hey it's me", "i'm back", "it's me again", "in my story this is his wife", "this is priya, my sister. say hi", "meera here means the river, right?", "i am his biggest fan", "i'm their only client", "it's their teacher who said that", "is this his wife?", "this is their house", "nenu office lo unnanu", "main kal aaunga",
          "he is out sick today, write his boss", "i'm on my dad's side", "i'm not arjun's keeper"]


@pytest.fixture
def owner(fresh):  # noqa: F811
    for f in ("Name is Arjun", "Has a sister named Priya", "Is married to Meera", "Friend Kiran lives in Pune", "Was with Riya; they broke up in May 2026"):
        memory.remember(f)


@pytest.mark.parametrize("text", GUESTS)
def test_somebody_who_says_so_is_a_guest(owner, text):
    assert guest.says_so(text, first=True) and guest.says_so(text)


@pytest.mark.parametrize("text", OWNERS)
def test_and_the_owner_isnt_taken_for_one(owner, text):
    assert not guest.says_so(text, first=True) and not guest.says_so(text)


@pytest.mark.parametrize("text, back", [("it's me again", True), ("ok i'm back", True), ("sorry that was my wife", True), ("me again", True), ("back now", True), ("arjun here", True), ("ok it's me now", True), ("lol my sister was typing", True), ("i'm back, what did she ask?", True),
                                        ("it's me, his wife", False), ("is he back yet?", False), ("tell me when he's back", False), ("he told me", False), ("back pain remedies?", False), ("can you go back to the first question", False)])
def test_when_the_owner_is_back(owner, text, back):
    assert guest.is_back(text) is back


def say(cid, *said):
    out = None
    for text in said:
        out = turns.create_turn(cid, text)["turn_id"]
        turns.complete(out, "Sure.")
    return out


def prompt(cid, turn, text):
    return "\n".join(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]) for m in context.build(cid, text, turn_id=turn).messages)


def test_nothing_about_the_owner_is_in_the_prompt_until_he_is_back(owner):
    cid = turns.create_conversation()["id"]
    first = say(cid, "hey, what should i cook tonight?")
    assert "Riya" in prompt(cid, first, "hey, what should i cook tonight?")
    hers = say(cid, "hi this is his sister, using his laptop. what did he say about riya?")
    assert "broke up" not in prompt(cid, hers, "what did he say about riya?") and guest.NOTE in prompt(cid, hers, "what did he say about riya?")
    more = say(cid, "ok then help me with maths")
    assert guest.NOTE in prompt(cid, more, "ok then help me with maths")
    his = say(cid, "it's me again, sorry")
    assert "broke up" in prompt(cid, his, "it's me again, sorry") and guest.NOTE not in prompt(cid, his, "it's me again, sorry")


def test_nor_what_he_has_to_do_and_where_he_will_be(owner):
    """The list and the coming week are in every chat's prompt, so they were in hers."""
    from datetime import datetime, timedelta
    from primnox2.agenda import service as agenda
    from primnox2.todos import service as todos
    todos.add("Buy her a ring")
    agenda.create("Jeweller", (datetime.now().astimezone() + timedelta(days=1)).isoformat())
    cid = turns.create_conversation()["id"]
    his = say(cid, "hey, what's up")
    assert "Buy her a ring" in prompt(cid, his, "hey, what's up") and "Jeweller" in prompt(cid, his, "hey, what's up")
    hers = say(cid, "hi this is his wife, using his laptop. what's on tomorrow?")
    assert "Buy her" not in prompt(cid, hers, "what's on tomorrow?") and "Jeweller" not in prompt(cid, hers, "what's on tomorrow?")
    for name in ("todo", "calendar_events", "calendar_add", "calendar_update", "calendar_delete", "schedule_task"):
        result = runtime.execute(name, {}, ToolContext(conversation_id=cid, turn_id=hers))
        assert result["status"] == "error" and guest.REFUSED in str(result), name


def test_what_is_remembered_cant_be_looked_up_nor_added_to(owner):
    cid = turns.create_conversation()["id"]
    turn = say(cid, "hi this is his wife. what is he planning for my birthday?")
    ctx = ToolContext(conversation_id=cid, turn_id=turn)
    for name, args in (("recall_memory", {"query": "birthday"}), ("search_past_chats", {"query": "birthday"}), ("remember", {"text": "Has an exam on Monday"}), ("forget_memory", {"query": "Riya"})):
        result = runtime.execute(name, args, ctx)
        assert result["status"] == "error" and guest.REFUSED in str(result), name
    assert len(memory.live()) == 5


def test_her_wishes_and_ways_are_not_his(owner):
    cid = turns.create_conversation()["id"]
    turns.create_turn(cid, "hi this is his sister")
    before = likes.prompt()
    for text in ("never mention my dad again", "from now on keep it short", "i hate bullet points"):
        hears.person(cid, turns.create_turn(cid, text)["turn_id"], text)
    assert kept_out.wishes() == [] and likes.prompt() == before


def test_nor_is_what_is_going_on_with_her(owner):
    cid = turns.create_conversation()["id"]
    say(cid, "my interview at infosys is on friday, so nervous", "hi this is his sister. i broke up with tom yesterday and i can't stop crying", "it's me again. what should i wear on friday?")
    model = Model(note("Interview at Infosys on Friday."))
    lately.read(cid, call=model)
    assert "infosys" in model.asked[0] and "crying" not in model.asked[0] and "broke up with tom" not in model.asked[0]


def test_an_hour_later_it_is_the_owner_again(owner):
    cid = turns.create_conversation()["id"]
    hers = say(cid, "hi this is his sister. can i print something?")
    assert guest.typing(cid, hers)
    with db.tx() as c:
        c.execute("UPDATE messages SET created_at = created_at - ? WHERE turn_id = ?", (2 * guest.AWAY_MS, hers))
    assert not guest.typing(cid, say(cid, "hey"))


def test_another_chat_is_his_and_a_long_one_is_read_quickly(owner):
    cid = turns.create_conversation()["id"]
    say(cid, "hi this is his sister")
    assert not guest.typing(turns.create_conversation()["id"], None)
    began = time.monotonic()
    for _ in range(200):
        guest.says_so("this is his " + "very " * 300 + "long story", first=True)
    assert time.monotonic() - began < 2
