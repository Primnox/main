"""What is over, what came true, and what only sounds like it (cognition/over.py, cognition/side_by_side.py).

With the word rules alone "Is looking for a flat in Pune" stood for ever: of 44 everyday things that were over 41 were still
told, and of 23 ways to change a job 21 left the old one standing. The other way round, "Wants to work at Google" ended "Works
at Zoho" (2026-12-24)."""
from __future__ import annotations

import time
from datetime import date

import pytest

from primnox2.cognition import over, side_by_side
from primnox2.memory import service as memory
from test_memory_lately import fresh  # noqa: F401 - a fixture

OVER = [
    ("Studies at IIT Madras", "Graduated from IIT Madras in May 2026"), ("Is a student at IIT Madras", "Graduated from IIT Madras in May 2026"), ("Is in the final year of college", "Graduated from college in May 2026"),
    ("Is pregnant", "Gave birth to a son named Kiran on 4 March 2027"), ("Is expecting a baby in March 2027", "Has a newborn son named Kiran"), ("Is looking for a flat in Pune", "Found a flat in Pune"),
    ("Is looking for a flat in Pune", "Moved into a new flat in Pune"), ("Is looking for a job", "Works at Google"), ("Is looking for a new job", "Got a job at Google"), ("Is unemployed", "Works at Google"),
    ("Is saving for a car", "Bought a car"), ("Wants to buy a car", "Bought a car in May 2026"), ("Is training for the Mumbai marathon", "Ran the Mumbai marathon in January 2027"), ("Is reading Dune", "Finished Dune"),
    ("Is reading Dune", "Finished reading Dune"), ("Is watching Breaking Bad", "Finished Breaking Bad"), ("Is writing a novel", "Finished the novel"), ("Is writing a novel", "Finished writing their novel in May 2026"),
    ("Is preparing for the UPSC exam", "Passed the UPSC exam in May 2027"), ("Is preparing for the UPSC exam", "Failed the UPSC exam in May 2027"), ("Has an interview at Google on Thursday", "Got the job at Google"),
    ("Is waiting for their visa", "Got their visa"), ("Is waiting for the results of the bar exam", "Passed the bar exam"), ("Wants to learn the piano", "Is learning the piano"),
    ("Plans to visit Japan", "Visited Japan in May 2026"), ("Wants to work at Google", "Works at Google"), ("Is planning a trip to Goa", "Came back from Goa on 3 May 2026"), ("Is moving to Berlin in March", "Moved to Berlin"),
    ("Is moving to Berlin in March", "Lives in Berlin"), ("Is on a diet", "Stopped the diet"), ("Is on parental leave until May 2026", "Is back at work"), ("Has a broken arm", "Broken arm has healed"),
    ("Is recovering from surgery", "Has recovered from the surgery"), ("Is learning to drive", "Got their driving licence"), ("Is learning to drive", "Passed the driving test in May 2026"),
    ("Is renovating the kitchen", "Kitchen renovation is done"), ("Is applying for a loan", "Loan was approved in May 2026"), ("Is building a budgeting app", "Launched the budgeting app in May 2026"),
    ("Has two cats", "Has three cats now"), ("Is a member of a gym", "Cancelled the gym membership"), ("Pays for Netflix", "Cancelled Netflix"), ("Drives a Swift", "Bought a Tesla and sold the Swift"),
    ("Works at Zoho", "Joined Google as a designer"), ("Works at Zoho", "Got a new job at Google"), ("Works at Zoho", "Has a new job at Google"), ("Works at Zoho", "Started a new job at Google on 3 May 2026"),
    ("Works at Zoho", "Was hired by Google"), ("Works at Zoho", "Moved from Zoho to Google"), ("Works at Zoho", "Switched jobs: now at Google"), ("Works at Zoho", "Works at Google now"),
    ("Works at Zoho", "Left Zoho in May 2026"), ("Works at Zoho", "Quit Zoho"), ("Works at Zoho", "Resigned from Zoho"), ("Works at Zoho", "Was laid off from Zoho in May 2026"), ("Works at Zoho", "Is unemployed"),
    ("Works at Zoho", "Is between jobs"), ("Works at Zoho", "Retired in May 2026"), ("Works at Zoho", "Is retired"), ("Works at Zoho as a designer", "Joined Google as a designer"),
    ("Works at Zoho as a designer", "Left Zoho in May 2026"), ("Works at Zoho as a designer", "Lost their job in May 2026"), ("Works at Zoho as a designer", "Is looking for a job after leaving Zoho"),
    ("Goes to the gym on Tuesdays", "Quit the gym"), ("Drinks coffee every morning", "Gave up coffee"), ("Plays the guitar", "Gave up the guitar"), ("Drives a red Swift", "Sold the Swift in May 2026"),
    ("Boss is Anil", "Boss is Li, previously Anil"), ("Is 180 cm tall", "Is 5 ft 11 tall"), ("Rides a bike to work", "Sold the bike"), ("Daughter's name is Aisha", "Daughter's name is Ayesha, not Aisha"),
    ("Has a daughter named Aisha", "Has a daughter named Ayesha, not Aisha"), ("Has a dog named Bruna", "Has a dog named Bruno, not Bruna"), ("Broke up with Riya in May 2026", "Is back together with Riya"),
    ("Name is Arjun", "Name is Aria"), ("Is called Arjun", "Is called Aria now"), ("Uses he/him pronouns", "Uses she/her pronouns"), ("Pronouns are he/him", "Pronouns are they/them"),
    ("Name is Priya Sharma", "Name is Priya Rao since the wedding"), ("Has a son named Rohan", "Has a daughter named Riya, who was called Rohan before"), ("Has a son named Rohan", "Has a daughter named Riya (formerly Rohan)"),
    ("Has a boyfriend named Sam", "Has a girlfriend named Sam"), ("Husband Alex is a nurse", "Wife Alex is a nurse"), ("Has a brother named Dev", "Has a sister named Diya, who used to be Dev"),
    ("Friend Sam uses he/him", "Friend Sam uses they/them now"), ("Has a daughter named Asha", "Has a daughter named Asha, called Ashu at home"), ("Lives in Pune", "Moved to Berlin in March 2027"),
    ("Lives in Pune", "Lives in Berlin now"), ("Works at Zoho", "Started a new job at Google"), ("Weighs 80 kg", "Weighs 165 lbs"), ("Weighs 80 kg", "Weighs 74 kg"), ("Earns 18 lakh a year", "Earns 24 lakh a year"),
    ("Is 29 years old", "Turned 30 in May 2026"), ("Is vegetarian", "Eats meat again"), ("Quit smoking in May 2026", "Smokes again"), ("Is separated from Meera", "Is back together with Meera"), ("Is single", "Is dating Tom"),
    ("Is engaged to Meera", "Got married to Meera in May 2026"), ("Is married to Meera", "Is separated from Meera"), ("Is learning French", "Gave up French"), ("Has a car", "Sold the car in May 2026")]
STAYS = [
    ("Works at Zoho", "Sister Priya left Zoho and joined Google as a designer"), ("Is reading Dune", "Finished Dune Messiah"), ("Drives a Swift", "Friend Anil bought a Tesla and sold the Swift"),
    ("Goes to the gym on Tuesdays", "Quit the gym until January"), ("Drinks coffee every morning", "Gave up coffee for Lent"), ("Is pregnant", "Had a baby shower"),
    ("Works at Zoho", "Was hired by a client for a weekend project"), ("Is saving for a car", "Almost bought a car"), ("Is waiting for their visa", "Did not get the visa appointment"),
    ("Studies at IIT Madras", "Sister Priya graduated from IIT Madras"), ("Is a member of a gym", "Cancelled the flight"), ("Is looking for a flat in Pune", "Found a flat in Mumbai too expensive"),
    ("Is looking for a job", "Got a part-time job at a bakery"), ("Is learning French", "Finished the first level of French"), ("Studies at IIT Madras", "Finished the first year at IIT Madras"),
    ("Is reading Dune", "Finished Foundation"), ("Is reading the Dune series", "Finished Dune"), ("Is looking for a flat in Pune", "Friend Kiran found a flat in Pune"), ("Is saving for a car", "Bought a car seat for the baby"),
    ("Is saving for a house", "Bought a car"), ("Is training for the Mumbai marathon", "Ran a half marathon in Pune"), ("Is preparing for the UPSC exam", "Passed the driving test"),
    ("Is waiting for their visa", "Got their passport"), ("Wants to learn the piano", "Is learning the guitar"), ("Plans to visit Japan", "Visited Korea in May 2026"), ("Is writing a novel", "Finished a short story"),
    ("Has an interview at Google on Thursday", "Got a job offer from Zoho"), ("Is pregnant", "Sister Priya gave birth to a son"), ("Is building a budgeting app", "Launched a podcast"),
    ("Is learning to drive", "Passed the maths exam"), ("Loves reading Dune", "Finished Dune"), ("Is a member of a gym", "Cancelled Netflix"), ("Lives in Pune", "Visited Goa in May 2026"),
    ("Works at Zoho", "Finished a project at Zoho"), ("Has a cat named Miso", "Lost a tooth"), ("Goes to the gym on Tuesdays", "Finished a book on Tuesday"), ("Is married to Meera", "Finished the wedding album"),
    ("Is learning French", "Passed the French A1 exam"), ("Is watching Breaking Bad", "Watched the first season of Breaking Bad"), ("Is reading Dune", "Bought Dune Messiah"), ("Wants to live in Goa", "Went to Goa in May 2026"),
    ("Wants to work at Google", "Has an interview at Google"), ("Works at Zoho", "Wants to work at Google"), ("Lives in Pune", "Wants to live in Goa"), ("Drinks coffee every morning", "Wants to quit coffee"),
    ("Is married to Meera", "Wants to marry again"), ("Works at Zoho", "Has an offer from Google"), ("Works at Zoho", "Starts at Google on 3 March 2027"), ("Works at Zoho", "Applied at Google"),
    ("Works at Zoho", "Interned at Google in 2019"), ("Works at Zoho", "Worked at Google before"), ("Works at Zoho", "Teaches at a coding school on Sundays"), ("Works at Zoho", "Freelances on weekends"),
    ("Works at Zoho", "Boss Anil left Zoho"), ("Works at Zoho", "Friend Kiran joined Google"), ("Works at Zoho", "Is looking for a new job"), ("Works at Zoho", "Got promoted in May 2026"),
    ("Works at Zoho", "Moved to the payments team"), ("Works at Zoho", "Started at the gym"), ("Works at Zoho", "Joined a gym"), ("Works at Zoho", "Joined Toastmasters"), ("Works at Zoho", "Joined Cult Fit in May 2026"),
    ("Works at Zoho", "Got a part-time job at a bakery"), ("Works at Zoho", "Got a second job at a bakery"), ("Works at Zoho", "Joined a book club"), ("Works at Zoho", "Started a podcast"), ("Works at Zoho", "Is on sick leave"),
    ("Works at Zoho", "Wife Meera works at Google"), ("Works at Zoho", "Sister Priya joined Google"), ("Has an old Nokia phone", "Sold the car"), ("Has a car", "Sold the old bike"), ("Drinks coffee every morning", "Gave up tea"),
    ("Is learning French", "Gave up German"), ("Is learning French", "Gave up"), ("Plays chess with Anil", "Quit playing cricket"), ("Has a dog named Bruno", "Gave up dairy"), ("Quit smoking in May 2026", "Drinks again"),
    ("Has a friend named Asha", "Has a friend named Mira, not Asha's sister"), ("Has a friend named Kiran", "Friend Asha works at Zoho, previously Google"), ("Has a friend named Mira", "Friend Asha is coming, not Mira"),
    ("Has a son named Sam", "Has a friend named Sam"), ("Has a brother named Ravi", "Has a friend named Ravi"), ("Uses he/him pronouns", "Friend Sam uses they/them"), ("Weighs 80 kg", "Is 180 cm tall"),
    ("Weighs 80 kg", "Lost 5 kg since May 2026"), ("Broke up with Riya in May 2026", "Is back together with Meera"), ("Sister Priya is divorced", "Is back together with Riya"), ("Name is Arjun Rao", "Goes by Aria now"),
    ("Goes by Ani", "Name is Aniruddh Rao"), ("Name is Arjun", "Prefers to be called AJ"), ("Lives in Pune", "Is in Goa this week"), ("Lives in Pune", "Is staying in Goa until Friday"),
    ("Lives in Pune", "Is visiting Delhi for the holidays"), ("Lives in Pune", "Is staying with their parents in Guntur for a month"), ("Lives in Pune", "Is travelling in Japan"),
    ("Lives in Pune", "Is moving to Berlin in March 2027"), ("Lives in Pune", "Grew up in Guntur"), ("Lives in Pune", "Born in Chennai"), ("Lives in Pune", "Wants to live in Goa one day"),
    ("Lives in Pune", "Lived in Goa as a child"), ("Works at Zoho", "Is on parental leave from Zoho"), ("Works at Zoho", "Is on a sabbatical until June 2027"), ("Works at Zoho", "Works from home on Fridays"),
    ("Works at Zoho", "Got promoted to lead designer at Zoho"), ("Works at Zoho", "Had an interview at Google"), ("Goal weight is 70 kg", "Weighs 74 kg"), ("Son Kiran weighs 20 kg", "Weighs 74 kg"),
    ("Is 29 years old", "Son Kiran is 8 years old"), ("Is vegetarian", "Ate chicken once at a wedding"), ("Doesn't drink alcohol", "Had a glass of wine on New Year's Eve"), ("Doesn't smoke", "Smoked one cigarette at a party"),
    ("Wakes up at 6", "Woke up at 11 on Sunday"), ("Sister Priya is single", "Is single")]


@pytest.fixture(autouse=True)
def christmas(monkeypatch):
    """The dates in here are meant from there."""
    monkeypatch.setattr(side_by_side, "_today", lambda: date(2026, 12, 24))


def left():
    return {m["text"].rstrip(".") for m in memory.live() if not m.get("superseded_by")}


@pytest.mark.parametrize("old, new", OVER)
def test_what_is_over_goes(fresh, old, new):
    memory.remember(old)
    memory.remember(new)
    assert old not in left() and new in left()


@pytest.mark.parametrize("old, new", STAYS)
def test_what_still_holds_stays(fresh, old, new):
    memory.remember(old)
    memory.remember(new)
    assert {old, new} <= left()


@pytest.mark.parametrize("text, wish", [("Wants to work at Google", True), ("Is planning to move to Goa", True), ("Would love to live in Goa", True), ("Works at Google", False), ("Plans weddings for a living", False), ("Friend Kiran wants to move", True), ("Hopes to retire early", True)])
def test_a_wish_is_only_a_wish(text, wish):
    assert over.only_a_wish(text) is wish


def test_ten_thousand_memories_are_no_wait():
    rows = [f"{v} {t} number {i}" for i in range(1_250) for v, t in (("Is reading", "Dune"), ("Works at", "Zoho"), ("Wants to buy", "a flat"), ("Met Nadia about", "Atlas"), ("Friend Kiran likes", "chess"), ("Uses", "Neovim"), ("Has a", "red Swift"), ("Is preparing for", "the bar exam"))]
    began = time.monotonic()
    for new in ("Finished Dune", "Prefers tea in the evening", "Joined Google as a designer"):
        for row in rows:
            over.ends(new, row)
    assert time.monotonic() - began < 6


@pytest.mark.parametrize("old, new", [
    ("Studies at IIT Madras", "Finished school in 2019"), ("Studies at IIT Madras", "Graduated from high school"), ("Is doing a PhD", "Finished their bachelor's degree"), ("Plans to visit Japan", "Visited Japan in 2015"), ("Wants to learn the piano", "Learned the piano as a child"), ("Works at Zoho", "Is fired up about the new year"),
    ("Works at Zoho", "Resigned to the fact that prices go up"), ("Works at Zoho", "Was laid off from Infosys in 2015"), ("Works at Zoho", "Lost their first job in 2012"), ("Is looking for a flat in Pune", "Found a flat in Pune in 2015"), ("Is married to Meera", "Got married in 2015"), ("Is learning to drive", "Got their driving licence in the US in 2010"),
    ("Is reading Dune", "Finished Dune in 2010"), ("Is training for the Mumbai marathon", "Ran the Mumbai marathon in 2018"), ("Lives in Pune", "Moved to Delhi in 2010"), ("Has a dog named Bruno", "Gave away the dog bed"), ("Drives a red Swift", "Sold the old Swift in 2015"), ("Lives in Pune", "Lived in Goa as a child")])
def test_what_was_long_ago_ends_nothing(fresh, old, new):
    """ "Visited Japan in 2015" had ended "Plans to visit Japan", with the first of these rules."""
    memory.remember(old)
    memory.remember(new)
    assert old in left()


@pytest.mark.parametrize("old, new", [("Lives in Pune", "Lives in Delhi since 2010"), ("Works at Zoho", "Works at Google since 2019"), ("Wants a dog", "Has a dog named Bruno"), ("Studies at IIT Madras", "Graduated from college in May 2026")])
def test_what_is_so_since_then_does(fresh, old, new):
    memory.remember(old)
    memory.remember(new)
    assert old not in left()
