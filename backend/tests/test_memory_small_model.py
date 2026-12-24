"""What a small model on the person's own PC gets wrong when it reads a chat, held in code (primnox2/memory/lately.py).

A 4B model read these for real on 2026-12-24. It ended the person's dog with the neighbour's, wrote "for three years" from
the example in our own instructions, and took an excuse for a death. Asked to look at it again, it said that all was right."""
from __future__ import annotations

import pytest

from primnox2.memory import lately, service as memory
from test_memory_lately import Model, Reads, chat, facts, fresh, note  # noqa: F401 - `fresh` is a fixture


def lines():
    return [r["text"] for r in lately.rows()]


@pytest.mark.parametrize("said", ["my neighbour's dog, also a bruno, died today. poor guy", "riya's dog bruno died today", "anil's dog died last night, he's crushed"])
def test_somebody_elses_dog_is_not_theirs(said):
    memory.remember("Has a dog named Bruno.")
    now = "Has a dog named Bruno, who died on 24 December 2026."
    lately.read(chat(said), call=Model(note(now, tender=True), changed=[{"facts": ["m1"], "said": said, "now": now}]))
    assert facts() == ["Has a dog named Bruno."] and lines() == []


@pytest.mark.parametrize("said, line", [("my neighbour's dog died today, poor guy", "Neighbour's dog died on 24 December."), ("riya's dad is in hospital, i'm driving her there", "Riya's dad is in hospital."),
                                        ("my best friend's wedding is on saturday and i have no gift", "Best friend's wedding is on Saturday; no gift yet.")])
def test_a_line_that_says_whose_it_is_stays(said, line):
    lately.read(chat(said), call=Model(note(line, tender=True)))
    assert lines() == [line]


def test_nor_is_somebody_elses_wedding():
    lately.read(chat("my best friend's wedding is on saturday and i have no gift"), call=Model(note("Wedding is on Saturday.")))
    assert lines() == []


@pytest.mark.parametrize("said, now", [("my dog bruno died, the neighbour's dog bit him", "Had a dog named Bruno, who died in December 2026."), ("bruno's gone. he died in my arms, my dog of nine years", "Had a dog named Bruno, who died in December 2026.")])
def test_their_own_still_ends(said, now):
    memory.remember("Has a dog named Bruno.")
    lately.read(chat(said), call=Reads("Bruno", said, now))
    assert facts() == [now]


def test_a_fact_about_that_very_one_ends_too():
    memory.remember("Riya's dog is called Max.")
    lately.read(chat("riya's dog max died this morning"), call=Reads("Max", "riya's dog max died this morning", "Riya's dog Max died in December 2026."))
    assert facts() == ["Riya's dog Max died in December 2026."]


@pytest.mark.parametrize("said, now, kept", [
    ("me n riya brok up yestrday", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya; they broke up in December 2026."),
    ("me and riya broke up, three years for nothing", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya for three years; they broke up in December 2026."),
    ("riya left me after 3 years", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya for three years; they broke up in December 2026.")])
def test_nothing_comes_from_our_own_examples(said, now, kept):
    memory.remember("Has a girlfriend named Riya.")
    lately.read(chat(said), call=Reads("Riya", said, now))
    assert facts() == [kept]


def test_nor_a_name_or_a_day():
    memory.remember("Works at Infosys.")
    lately.read(chat("got fired today, everyone around me is crying"), call=Model(note("Broke up with Tom on 3 May after two years.", tender=True), changed=[{"facts": ["m1"], "said": "got fired today", "now": "Was a designer at Zoho until December."}]))
    assert facts() == ["Works at Infosys."] and lines() == []


@pytest.mark.parametrize("line, seen, left", [
    ("Had a dog named Bruno, who died on 3 May 2019.", "bruno died", "Had a dog named Bruno, who died."), ("Had a dog named Bruno, who died on 3 May 2019.", "bruno died in may 2019", "Had a dog named Bruno, who died on 3 May 2019."),
    ("Was a designer at Zoho until 23 December 2026, when the whole team was laid off.", "yesterday they fired me designer zoho", "Was a designer at Zoho until 23 December 2026."),
    ("Was a designer at Zoho until 3 May 2019, when the whole team was laid off.", "zoho let the team go", "Was a designer at Zoho, when the whole team was laid off."),
    ("Broke up with Kiran on 3 May after two years. Evenings are worst: he always called at ten.", "kiran left me", "Broke up with Kiran."), ("Was with Riya for three years; they broke up in May 2019.", "riya", "Was with Riya; they broke up.")])
def test_what_the_examples_say_goes(line, seen, left):
    assert lately._not_our_example(line, set(seen.split())) == left


def test_every_name_in_the_examples_is_known_as_ours():
    import re

    from primnox2.memory import kept_out
    examples = re.findall(r'"([A-Z][a-z][^"]{8,}[.])"', lately.SYSTEM) + re.findall(r'"((?:sister|boss) [A-Z][a-z]+)"', lately.SYSTEM)
    assert len(examples) >= 6 and kept_out.names_in(examples) - {"evenings", "may"} <= lately._OUR_NAMES
