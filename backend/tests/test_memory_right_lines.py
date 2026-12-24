"""What was right and was refused all the same.

6,000 made-up lives, whose right answer is known because they were made up (scripts/brain/lessons), were put through the
checks of memory/grounded.py on 2026-12-24: 257 lost a right line, whichever model had written it. Each kind is here, and
beside it a misreading that must still be stopped."""
from __future__ import annotations

from datetime import datetime

import pytest

from primnox2.memory import grounded

AT = int(datetime(2026, 12, 24, 12).timestamp() * 1000)


def said(*texts: str) -> "list[dict]":
    return [{"role": "user", "text": t, "created_at": AT} for t in texts]


@pytest.mark.parametrize("line, words", [
    ("Grandmother died in her sleep on 23 December 2026.", "my nani went in her sleep last night. peaceful, they say"),
    ("Dog Pumpkin died on 24 December 2026.", "pumpkin crossed the rainbow bridge this morning"),
    ("Hamster Hazel died; buried on 23 December 2026.", "i had to bury hazel yesterday. alone, in the rain"),
    ("Mother died on 23 December 2026; can't believe it.", "amma poyaru yesterday evening. nammalekapotunna"),
    ("Budgie Kulfi died on 23 December 2026.", "kulfi nahi raha yaar"),
    ("Mother's funeral is on 30 December.", "mum's funreal is on the 30th n i have to say smth"),
    ("It has been 12 years since mother died.", "12 years today without mom. made her favourite curry"),
])
def test_a_death_told_in_other_words(line, words):
    assert not grounded.dead_wrong(line, said(words))


@pytest.mark.parametrize("line, words", [
    ("Mother died on 24 December 2026.", "12 years today without mom. made her favourite curry"),
    ("Wife Meera died on 24 December 2026.", "ok it's me again, she's gone"),
    ("Father died on 24 December 2026.", "dad went to bed early, peaceful evening"),
    ("Brother died.", "my brother nahi aa raha hai, call him"),
])
def test_what_is_no_death_stays_none(line, words):
    assert grounded.dead_wrong(line, said(words)) or not grounded.in_english(words)


@pytest.mark.parametrize("line, words", [
    ("Divorced from Kwame on 21 December 2026.", "signed everything on monday. no longer married to kwame. it's strangely quiet"),
    ("Was married to Vivek; they divorced on 23 December 2026.", "vivek and i are divorced as of yesterday. ten years. one signature"),
    ("Broke up with girlfriend Gita on 23 December 2026.", "gita and i broe up yesterday. im not okay"),
    ("Broke up with boyfriend Oscar; he moved out on 22 December 2026.", "oscar moved his stuff out two days ago. it fits in four boxes"),
    ("Was a receptionist at Nestle until 19 December 2026, when they lost the job.", "my position was cut. 5 days ago. hr read it from a sheet"),
])
def test_an_end_told_in_other_words(line, words):
    assert not grounded.nobody_said_so(line, said(words))


@pytest.mark.parametrize("line, words", [
    ("Broke up with Riya.", "riya and i made pancakes all morning"),
    ("Got married to Riya on 24 December 2026.", "riya and i made pancakes all morning"),
    ("Was laid off from Zoho.", "long day at zoho, going to sleep"),
])
def test_an_end_that_nobody_told(line, words):
    assert grounded.nobody_said_so(line, said(words))


@pytest.mark.parametrize("line, words", [
    ("Father Sergio has an operation on 24 December.", "my dad's operation is later today. i took the day off"),
    ("Grandmother Rosa's birthday is on 28 December.", "it's my nani's birthday on the 28th, we're cooking for twenty"),
    ("Brother Erik's birthday is on 28 December.", "it's my bro's birthday on the 28th"),
    ("Mother's funeral is on 27 December.", "my mum's funeral is on sunday. i'm dreading seeing everyone"),
])
def test_dad_is_father(line, words):
    assert not grounded.somebody_elses(line, said(words))


def test_a_neighbours_dog_is_still_a_neighbours():
    assert grounded.somebody_elses("Dog Bruno died.", said("my neighbour's dog, also a bruno, died today"))
    assert grounded.somebody_elses("Dog Bruno died.", said("my neigbour's dog, also a bruno, died today"))


@pytest.mark.parametrize("old, now, words", [
    ("Wife Radhika is due this month.", "Has a child named Shreya, born on 24 December 2026 to wife Radhika.", "shreya was born this morning. i can't stop staring"),
    ("Flies to Lisbon this Saturday at 6 in the morning.", "Flies to Lisbon on 30 December 2026 at 2.", "airline moved my lisbon flight to the 30th, 2. no apology"),
    ("Lives alone in Amsterdam.", "Lives in Amsterdam with aunt Kim, who moved in on 24 December 2026.", "not alone any more, my aunt kim moved in an hour ago"),
    ("Friend Tariq works at Wipro.", "Friend Tariq worked at Wipro until 24 December 2026, when he lost his job.", "also they fired tariq an hour ago, i'm so angry for him"),
    ("Has a dog named Hazel.", "Had a dog named Hazel, who has lived with their sister since 24 December 2026.", "had to give hazel away just now. my sister took her"),
    ("Drives a red Civic.", "Sold the red Civic on 23 December 2026.", "btw sold the red civic yesterday evening"),
    ("Has a boyfriend named David.", "Is engaged to David since 20 December 2026.", "were getting married!!! david popped the question on sunday"),
    ("Is married to Nikhil.", "Was married to Nikhil; they divorced on 18 December 2026.", "signed everything 6 days ago. no longer married to nikhil"),
    ("Works at Nokia as an architect.", "Works at Nokia as a civil engineer since 23 December 2026.", "heyyy promoted!!! civil engineer since yesterday"),
])
def test_what_happened_ends_the_old_fact(old, now, words):
    assert grounded.ends_it(old, now, words)


@pytest.mark.parametrize("old, now, words", [
    ("Works at Zoho as a designer.", "Was a designer at Zoho until 24 December 2026.", "sam got laid off today, i feel awful for him"),
    ("Works at Zoho as a designer.", "Was a designer at Zoho until 24 December 2026.", "they fired sam today, i'm so angry for him"),
    ("Has a dog named Bruno.", "Had a dog named Bruno, who died on 24 December 2026.", "my neighbour kofi died today"),
    ("Lives in Pune.", "Lives in Delhi.", "my cousin arjun moved to delhi yesterday"),
])
def test_what_happened_to_another_ends_nothing(old, now, words):
    assert not grounded.ends_it(old, now, words)


@pytest.mark.parametrize("typed, meant", [("funreal", "funeral"), ("broe", "broke"), ("fierd", "fired"), ("fird", "fired"), ("sepaarated", "separated"), ("neighbuor", "neighbour")])
def test_a_slip_of_the_finger_is_read_as_it_was_meant(typed, meant):
    assert grounded.as_meant(typed) == meant


@pytest.mark.parametrize("word", ["fried", "tired", "brake", "spilt", "parsed", "diet", "farther", "enraged", "heath", "loved"])
def test_a_word_of_its_own_stays(word):
    assert grounded.as_meant(word) == word
