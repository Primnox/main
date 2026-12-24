"""Somebody goes by another name now, or was written wrongly (memory/renamed.py).

"My son Rohan is Riya now, she's my daughter" was kept as one more child, and nobody was allowed to put her in his place: the
next chat would have asked how Rohan is doing (2026-12-24)."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.memory import folders, hears, kept_out, lately, renamed, service as memory
from primnox2.storage import db
from test_memory_lately import fresh  # noqa: F401 - a fixture

LIFE = ["Has a son named Rohan", "Son Rohan is in class 9; his teacher is Mrs. Iyer", "Rohan's birthday is on 4 March", "Has a son named Kiran", "Son Kiran is in class 4", "Has two sons, Rohan and Kiran", "Drove Rohan to football on Sundays until May 2026", "Friend Asha lives in Pune"]
HERS = {"Has a daughter named Riya", "Daughter Riya is in class 9; her teacher is Mrs. Iyer", "Riya's birthday is on 4 March", "Has a son named Kiran", "Son Kiran is in class 4", "Has two kids, Riya and Kiran", "Drove Riya to football on Sundays until May 2026", "Friend Asha lives in Pune"}


def left():
    return {m["text"].rstrip(".") for m in memory.live() if not m.get("superseded_by")}


@pytest.fixture
def life(fresh):  # noqa: F811
    for f in LIFE:
        memory.remember(f)


@pytest.mark.parametrize("said", ["my son rohan is called riya now, she's my daughter", "rohan changed her name to riya. she is my daughter now", "Rohan is Riya now, she's my daughter", "call her riya from now on, not rohan. she's my daughter", "her name is riya now, not rohan", "my son rohan goes by riya now. she wants pink walls"])
def test_in_their_own_words_all_of_it_is_hers(life, said):
    assert renamed.heard(said) == 5 and left() == HERS


def test_kept_by_a_model_too_and_the_old_name_only_where_it_says_so(life):
    memory.remember("Has a daughter named Riya, formerly Rohan")
    assert left() == HERS - {"Has a daughter named Riya"} | {"Has a daughter named Riya, formerly Rohan"}


def test_each_change_has_an_undo(life):
    from fastapi.testclient import TestClient

    from primnox2.app import app
    renamed.heard("my son rohan is called riya now, she's my daughter")
    listed = [a for a in TestClient(app).get("/memories/organised").json()["actions"] if a["op"] == "rename"]
    assert len(listed) == 5 and all(a["can_undo"] for a in listed) and any("Changed “Has a son named Rohan” to “Has a daughter named Riya”" in a["text"] for a in listed)
    for a in listed:
        assert folders.undo(a["id"])
    assert left() == set(LIFE)


def test_a_wrong_spelling_is_put_right_everywhere(fresh):
    for f in ("Has a daughter named Aisha", "Daughter Aisha is 3 years old", "Aisha loves drums"):
        memory.remember(f)
    assert renamed.heard("it's ayesha not aisha", "Aisha turns 4 soon, doesn't she?") == 3 and left() == {"Has a daughter named Ayesha", "Daughter Ayesha is 3 years old", "Ayesha loves drums"}


def test_the_same_name_and_another_word(fresh):
    for f in ("Has a boyfriend named Sam", "Boyfriend Sam likes his coffee black", "Has a friend named Sam"):
        memory.remember(f)
    memory.remember("Has a girlfriend named Sam")
    assert left() == {"Has a girlfriend named Sam", "Girlfriend Sam likes her coffee black", "Has a friend named Sam"}


def test_a_friend_of_that_name_is_somebody_else(life):
    memory.remember("Friend Rohan plays chess")
    memory.remember("Rohan likes cricket")
    assert renamed.heard("rohan goes by ro now") == 0           # which one?
    assert renamed.heard("my son rohan goes by riya now, she's my daughter") == 3
    assert {"Friend Rohan plays chess", "Rohan likes cricket", "Daughter Riya is in class 9; her teacher is Mrs. Iyer"} <= left()


@pytest.mark.parametrize("said", ["rohan is sick now", "rohan goes by bus now", "is rohan called riya now?", "it's kiran not rohan who broke the window", "rohan is now taller than me", "rohan is called up for the match now", "it's tuesday not monday", "she's happy now, not sad", "call him now, not later", "rohan is home now",
                                  "Rohan is Captain now", "my name is aria not arjun", "it's not rohan", "rohan is now at school", "my name is on the list, not rohan", "rohan is my son, not my brother"])
def test_nothing_else_is_a_new_name(life, said):
    assert renamed.heard(said) == 0 and left() == set(LIFE)


def test_who_isnt_to_be_mentioned_isnt_under_the_new_name(life):
    kept_out.heard("never mention rohan again")
    renamed.heard("rohan is called riya now, she's my daughter")
    assert "riya" in kept_out.silenced() and "Riya" not in memory.render_for_prompt(said="hey")


def test_the_notes_and_the_folder_go_along(life):
    cid = turns.create_conversation()["id"]
    with db.tx() as c:
        c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES ('l1', ?, 'Son Rohan has his board exam on 5 January.', NULL, 0, 1, 9999999999999)", (cid,))
    folder = folders.new_folder("Rohan", "person", link="son")
    turn = turns.create_turn(cid, "rohan is called riya now, she's my daughter")["turn_id"]
    hears.person(cid, turn, "rohan is called riya now, she's my daughter")
    assert lately.rows()[0]["text"] == "Daughter Riya has her board exam on 5 January."
    assert folders.folder(folder["id"])["name"] == "Riya" and "Rohan" in folders.folder(folder["id"])["aliases"]


@pytest.mark.parametrize("fact, said", [("Has a daughter named Riya, formerly Rohan", "never call her rohan again"), ("Has a daughter named Riya (formerly Rohan)", "please don't use her old name"), ("Has a daughter named Riya, who was called Rohan before", "don't use the name rohan")])
def test_a_name_that_isnt_to_be_said_is_taken_out_and_she_stays(fresh, fact, said):
    memory.remember(fact)
    kept_out.heard(said)
    assert left() == {"Has a daughter named Riya"} and "rohan" in kept_out.silenced() and "Riya" in memory.render_for_prompt(said="hey")


@pytest.mark.parametrize("said", ["don't call her priya, she hates it", "don't call her now", "stop calling her names", "never call him back"])
def test_but_not_the_name_she_has(fresh, said):
    memory.remember("Has a sister named Priya")
    kept_out.heard(said)
    assert kept_out.silenced() == set() and "Priya" in memory.render_for_prompt(said="hey")


@pytest.mark.parametrize("new, old", [("Boss is Li, previously Anil", "Boss Anil plays cricket"), ("Friend Asha is coming, not Mira", "Friend Mira lives in Pune"), ("Friend Asha works at Zoho, previously Google", "Works at Google"), ("Has a friend named Mira, not Asha's sister", "Has a friend named Asha")])
def test_another_one_is_not_a_new_name(fresh, new, old):
    memory.remember(old)
    memory.remember(new)
    assert old in left()


@pytest.mark.parametrize("said, reply, renames", [("no, her name is riya, not priya. she's in accounts", "Shall I write to Priya?", False), ("it's kiran not karan who broke it", "Karan broke the window?", False), ("it's ayesha not aisha", "", False), ("my daughter's name is ayesha, not aisha", "", True), ("it's ayesha, not aisha", "Aisha will love that.", True)])
def test_a_name_put_right_is_theirs_only_when_it_is_plain_whose(fresh, said, reply, renames):
    """Said of a colleague, "her name is riya, not priya" had renamed the sister."""
    for f in ("Has a daughter named Aisha", "Has a sister named Priya", "Friend Karan lives in Pune", "Has a friend named Kiran"):
        memory.remember(f)
    assert bool(renamed.heard(said, reply)) is renames
