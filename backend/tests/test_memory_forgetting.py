"""What "forget X" is about (memory/forgetting.py).

"Forget everything about Kiran" left four facts of nine, "forget april" took the exam in April along with the sister, and
"forget my weight" found nothing: 13 of 18 such wishes went wrong (2026-12-24)."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.memory import forgetting, kept_out, service as memory
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext
from test_memory_lately import fresh  # noqa: F401 - a fixture

KIRAN = ["Has a friend named Kiran", "Friend Kiran lives in Pune", "Friend Kiran works at Zoho", "Kiran's birthday is on 4 March", "Kiran likes cricket", "Kiran owes them 2,000 rupees", "Kiran has a dog named Max", "Plays chess with Kiran on Sundays", "Kiran is allergic to nuts"]
APRIL = ["Has a sister named April", "Sister April lives in Pune", "April's birthday is on 4 January"]
WILL, BROTHER, BOSS = ["Has a friend named Will", "Friend Will is a nurse"], ["Has a brother named Rahul", "Brother Rahul lives in Delhi"], ["Boss is named Rahul", "Boss Rahul is strict"]
RIYA = ["Is dating Riya", "Girlfriend Riya loves jazz", "Riya's birthday is on 4 March"]
DEV = ["Lives with roommate Dev", "Roommate Dev snores"]


def forget(said, query):
    cid = turns.create_conversation("Forget")["id"]
    return builtins._forget_memory({"query": query}, ToolContext(conversation_id=cid, turn_id=turns.create_turn(cid, said)["turn_id"]))["output"]


@pytest.mark.parametrize("facts, said, query, gone", [
    (KIRAN + ["Lives in Goa"], "forget everything about kiran", "Kiran", KIRAN), (KIRAN, "forget that kiran owes me 2000", "Kiran owes 2,000 rupees", ["Kiran owes them 2,000 rupees"]),
    (APRIL + ["Exam is in April 2027"], "forget april", "April", APRIL), (APRIL + ["Exam is in April 2027"], "forget everything about my sister april", "april", APRIL), (WILL + ["Contract will end on 3 March 2027"], "forget will", "will", WILL),
    (BROTHER + BOSS, "forget everything about my boss rahul", "Rahul", BOSS), (BROTHER + BOSS, "forget everything about my boss rahul", "boss Rahul", BOSS),
    (["Is married to Meera", "Wife Meera's birthday is on 4 March", "Wife Meera is a doctor"], "forget my wife's birthday", "wife's birthday", ["Wife Meera's birthday is on 4 March"]),
    (["Works at Zoho as a designer", "Lives in Pune"], "forget where i work", "where I work", ["Works at Zoho as a designer"]), (["Works at Zoho as a designer", "Lives in Pune"], "forget my job", "job", ["Works at Zoho as a designer"]),
    (["Lives in Pune, flat 402", "Works at Zoho"], "forget my address", "address", ["Lives in Pune, flat 402"]), (["Is 29 years old", "Lives in Pune"], "forget my age", "age", ["Is 29 years old"]),
    (["Weighs 92 kg", "Son Kiran weighs 20 kg"], "forget my weight", "weight", ["Weighs 92 kg"]), (["Phone number is 98480 22338", "Phone is a Pixel 7"], "forget my phone number", "phone number", ["Phone number is 98480 22338"]),
    (["Has a dog named Bruno", "Bruno eats rice", "Has a cat named Miso"], "forget my dog", "dog", ["Has a dog named Bruno", "Bruno eats rice"]), (DEV + ["Runs a dev server at home"], "forget my roommate", "roommate", DEV),
    (["Was with Riya; they broke up in May 2026", "Riya's birthday is on 4 March", "Has a sister named Priya"], "forget my ex", "ex", ["Was with Riya; they broke up in May 2026", "Riya's birthday is on 4 March"]), (RIYA, "forget my girlfriend", "girlfriend", RIYA),
    (["Drinks coffee every morning", "Likes coffee ice cream", "Lives in Pune"], "forget what i said about coffee", "coffee", ["Drinks coffee every morning", "Likes coffee ice cream"]),
    (["Is planning a trip to Goa in January", "Owns a house in Goa"], "forget the goa trip", "Goa trip", ["Is planning a trip to Goa in January"]), (["Is vegetarian", "Lives in Pune"], "forget that i'm vegetarian", "vegetarian", ["Is vegetarian"]),
    (["Has a friend named Kiran", "Has a friend named Asha"], "forget my friend", "friend", []), (["Lives in Pune", "Has a friend named Kiran"], "forget everything", "everything", []), (["Has a friend named Kiran", "Lives in Pune"], "forget everything about sunil", "Sunil", []),
    (["Has a sister named Priya", "Sister Priya is getting divorced", "Sister Priya lives in Pune"], "forget what i told you about my sister's divorce", "sister's divorce", ["Sister Priya is getting divorced"]),
    (["Name is Arjun Rao", "Has a friend named Kiran"], "forget my name", "name", ["Name is Arjun Rao"]), (["Mother's birthday is on 3 May", "Birthday is on 4 March 1998"], "forget my birthday", "birthday", ["Birthday is on 4 March 1998"]),
    (["Mother Lakshmi's birthday is on 3 May", "Birthday is on 4 March 1998", "Mother Lakshmi lives in Guntur"], "forget my mom's birthday", "mom's birthday", ["Mother Lakshmi's birthday is on 3 May"]),
    (["Is allergic to penicillin", "Is allergic to nuts"], "forget the penicillin allergy", "penicillin allergy", ["Is allergic to penicillin"]), (["Hostel room is 204", "Hostel locker is 17", "Favourite colour is teal"], "forget my hostel room", "hostel room", ["Hostel room is 204"])])
def test_all_of_it_and_nothing_else(fresh, facts, said, query, gone):
    for f in facts:
        memory.remember(f)
    forget(said, query)
    assert {m["text"] for m in memory.live()} == set(facts) - set(gone)


def test_who_is_one_of_two_is_taken_out_of_the_list(fresh):
    for f in ("Has two brothers, Ravi and Kiran", "Brother Kiran lives in Pune"):
        memory.remember(f)
    forget("forget everything about kiran", "Kiran")
    assert [m["text"] for m in memory.live()] == ["Has a brother named Ravi"]


@pytest.mark.parametrize("text, names, left", [("Has three kids: Asha, Mira and Dev", {"mira"}, "Has two kids: Asha and Dev"), ("Has two sons, Ravi and Kiran", {"ravi", "kiran"}, None), ("Friend Kiran lives in Pune", {"kiran"}, None), ("Has two children named Asha and Mira.", {"asha"}, "Has a child named Mira.")])
def test_a_list_without_one(text, names, left):
    assert forgetting.without(text, names) == left


def test_who_was_meant_is_not_brought_up_from_old_chats(fresh):
    memory.remember("Was with Riya; they broke up in May 2026")
    forget("forget my ex", "ex")
    assert "riya" in kept_out.names_kept_out()


def test_a_model_that_tidies_up_by_itself_gets_no_further_than_the_nearest(fresh):
    for f in KIRAN:
        memory.remember(f)
    forget("what a day", "Kiran")
    assert len([m for m in memory.live()]) >= len(KIRAN) - 5


@pytest.mark.parametrize("said, gone", [
    ("forget that kiran owes me money", ["Kiran owes them 2,000 rupees"]), ("forget kiran's birthday", ["Kiran's birthday is on 4 March"]), ("forget where kiran lives", ["Friend Kiran lives in Pune"]), ("can you forget what i said about kiran and the money", ["Kiran owes them 2,000 rupees"]),
    ("please forget kiran", KIRAN), ("forget everything about my friend kiran from pune", KIRAN), ("forget kiran, he was a terrible friend", KIRAN), ("kiran? forget him. forget everything about kiran", KIRAN)])
def test_their_own_words_say_how_much_where_a_model_says_only_who(fresh, said, gone):
    """Of "forget that kiran owes me money" a model made "Kiran", and all of him would have gone."""
    for f in KIRAN:
        memory.remember(f)
    forget(said, "Kiran")
    assert {m["text"] for m in memory.live()} == set(KIRAN) - set(gone)
