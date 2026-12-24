"""Names that are words too: April, Will, Hope, Asha (memory/kept_out.py).

"Never mention will again" was over with "i will go tomorrow", and "never mention april again" hid the exam in April: every one
of 104 such wishes failed one way or another (2026-12-24)."""
from __future__ import annotations

import pytest

from primnox2.memory import kept_out, service as memory
from test_memory_lately import fresh  # noqa: F401 - a fixture

NAMES = [                       # the name, a fact with the word in it, and a sentence with the word in it
    ("April", "Exam is in April 2027", "what's the weather like in april"), ("May", "Was born in May 1998", "may i ask you something"), ("June", "Rent goes up in June", "flights in june please"),
    ("Hope", "Has given up hope of a refund", "hope you're well"), ("Grace", "Was given a grace period of ten days", "write it with more grace"), ("Will", "Contract will end on 3 March 2027", "i will go tomorrow"),
    ("Mark", "Got a good mark in maths", "mark this as done"), ("Joy", "Finds joy in gardening", "so much joy today"), ("Rose", "Likes rose tea", "prices rose again"), ("Angel", "Collects angel figures", "you're an angel"),
    ("Lucky", "Lucky number is 7", "lucky me"), ("Sunny", "Prefers sunny rooms", "is it sunny tomorrow"), ("Happy", "Is happy with the new flat", "i'm so happy"),
    ("Prince", "Likes the Little Prince", "who is the prince of monaco"), ("King", "Likes Stephen King novels", "who was the first king of france"), ("Dev", "Runs a dev server at home", "start the dev server"),
    ("Ram", "Laptop has 16 GB of RAM", "how much ram do i need"), ("Max", "Spends at most 500 a month, max", "max 100 words please"), ("Rich", "Likes rich chocolate cake", "make the text rich"),
    ("Bill", "Pays the electricity bill online", "split the bill"), ("Art", "Loves modern art", "tell me about art"), ("Chase", "Has a card from Chase", "chase the invoice"), ("Frank", "Likes frank answers", "be frank"),
    ("Dawn", "Wakes up before dawn", "when is dawn tomorrow"), ("Faith", "Lost faith in the bank", "have faith"), ("Summer", "Spends every summer in Goa", "summer dresses"), ("Autumn", "Loves autumn in Berlin", "autumn colours"),
    ("Violet", "Painted the room violet", "violet or blue?"), ("Ivy", "Grows ivy on the balcony", "how to remove ivy"), ("Olive", "Cooks with olive oil", "olive oil or butter"),
    ("Amber", "Has an amber necklace", "amber alert meaning"), ("Ruby", "Writes Ruby at work", "ruby syntax for a loop"), ("Crystal", "Collects crystal glasses", "crystal clear"),
    ("Star", "Is learning star photography", "star the repo"), ("Destiny", "Plays Destiny 2 on Fridays", "is destiny real"), ("Patience", "Has no patience for queues", "thanks for your patience"),
    ("Miles", "Runs ten miles on Sundays", "how many miles is 5 km"), ("Chance", "Took a chance on a startup", "any chance of rain"), ("Blue", "Likes blue walls", "make it blue"),
    ("Sky", "Loves the night sky", "why is the sky blue"), ("River", "Lives near the river", "longest river"), ("Rain", "Hates rain", "rain tomorrow?"), ("Baby", "Friend Kiran's baby is due in May 2027", "baby names please"),
    ("Honey", "Is out of honey", "honey or sugar"), ("Asha", "Works with an ASHA worker programme", "asha bhosle songs"), ("Shanti", "Stays at Hotel Shanti in Goa", "om shanti meaning"),
    ("Khushi", "Watches Khushi on TV", "khushi in english"), ("Jyoti", "Buys Jyoti cooking oil", "jyoti cnc share price"), ("Cookie", "Sells cookie boxes", "set a cookie"), ("Ginger", "Drinks ginger tea", "ginger or garlic"),
    ("Pepper", "Likes black pepper", "pepper or salt"), ("Coco", "Bakes with coco powder", "coco movie review")]
CANT_BE_TOLD = {"Has a card from Chase", "Plays Destiny 2 on Fridays", "Watches Khushi on TV", "Buys Jyoti cooking oil"}


def shown(said):
    return memory.render_for_prompt(said=said)


@pytest.mark.parametrize("name, fact, sentence", NAMES)
@pytest.mark.parametrize("small", [True, False])
def test_the_name_is_meant_and_not_the_word(fresh, name, fact, sentence, small):
    hers = [f"Has a sister named {name}", f"Sister {name} lives in Pune", f"{name}'s birthday is on 4 January"]
    for f in [*hers, fact]:
        memory.remember(f)
    called = name.lower() if small else name
    kept_out.heard(f"never mention {called} again")
    assert not [f for f in hers if f in shown("gift ideas for the weekend?")] and not [f for f in hers if f in shown(sentence)]
    assert fact in shown("gift ideas for the weekend?") or fact in CANT_BE_TOLD
    for asked in (f"how is {called} doing?", f"{called} called me today", f"what should i give {called}?"):
        assert hers[1] in shown(asked)


@pytest.mark.parametrize("word, text, is_her", [
    ("april", "Sister April has an exam in April", True), ("april", "Moves in April 2027", False), ("april", "The 3 April deadline", False), ("april", "i met april yesterday", True), ("april", "the april report", False), ("will", "Will is a nurse", True), ("will", "The flat will be ready", False),
    ("king", "Likes Stephen King novels", False), ("king", "Friend King plays chess", True), ("ram", "Laptop has 16 GB of RAM", False), ("ram", "Uncle Ram lives in Guntur", True), ("ruby", "Writes Ruby at work", False), ("ruby", "Daughter Ruby is four", True), ("rose", "Rose left him", True), ("rose", "Prices rose again", False),
    ("mark", "mark said no", True), ("mark", "mark the date", False), ("grace", "with grace and care", False), ("joy", "me n joy broke up", True), ("dev", "dev is my roommate", True), ("dev", "start dev and build", False)])
def test_by_what_stands_around_it(word, text, is_her):
    assert kept_out.about(text, {word}) is is_her
