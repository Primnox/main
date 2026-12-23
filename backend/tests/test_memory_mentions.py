"""What it has brought up by itself today isn't brought up again (primnox2/memory/mentions.py)."""
from __future__ import annotations

import pytest

from primnox2.memory import mentions, service as memory
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path                                   # the other tests go on with theirs
    db.configure(tmp_path / "m.db")
    db.init()
    mentions.forget()
    for fact in ("Their dog's name is Bruno.", "Their dog Bruno's birthday is 23 December.", "Their dog Bruno only eats chicken.", "Lives in Pune.", "Is allergic to peanuts."):
        memory.remember(fact)
    yield
    db.configure(was)
    mentions.forget()


@pytest.mark.parametrize("said", ["hmm", "good morning", "lol", "bored", "i hate mondays", "k", "nvm", "👍", "what's up", "test", "thanks", "how are you", "tell me something interesting", "?", "hiiii", "soooo bored"])
def test_small_talk(said):
    assert mentions.small_talk(said)


@pytest.mark.parametrize("said", ["what can bruno eat", "snack ideas", "plan my evening", "weather", "capital of peru", "how old is he", "help me", "my dog died", "no milk today", "sunday plans", "what's up with my code",
                                  "where are you", "good restaurants tonight", "i hate my job"])
def test_no_small_talk(said):
    assert not mentions.small_talk(said)


def test_the_birthday_is_mentioned_once():
    """It said so to "hmm", "good morning", "lol", "bored" and "i hate mondays", in five chats of one hour."""
    assert "Bruno" in memory.render_for_prompt(said="good morning")
    memory.brought_up("good morning", "Morning. Bruno's three today, worth a bit of chicken.")
    again = memory.render_for_prompt(said="bored")
    assert "Bruno" not in again and "Pune" in again and "peanuts" in again
    assert "Bruno" in memory.render_for_prompt(said="what can my dog eat")          # asked about, it knows


def test_what_keeps_somebody_safe_is_always_there():
    memory.brought_up("bored", "How about baking? No peanuts, I remember.")
    assert "peanuts" in memory.render_for_prompt(said="bored")


def test_an_answer_to_a_question_uses_nothing_up():
    memory.brought_up("what can bruno eat", "Bruno only eats chicken.")
    assert "Bruno" in memory.render_for_prompt(said="hmm")


def test_the_next_day_it_may_again(monkeypatch):
    memory.brought_up("good morning", "Morning. Bruno's three today.")
    later = mentions.time.monotonic() + mentions.QUIET_S + 1
    monkeypatch.setattr(mentions.time, "monotonic", lambda: later)
    assert "Bruno" in memory.render_for_prompt(said="good morning")
