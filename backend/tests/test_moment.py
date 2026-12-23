"""How the person is doing right now (primnox2/cognition/moment.py), and what this one reply is asked for."""
from __future__ import annotations

import time

import pytest

from primnox2.chat import turns
from primnox2.cognition import moment
from primnox2.context import service as context


@pytest.mark.parametrize("said,mood", [
    ("STILL DROPPING. nothing works", "fed_up"), ("WHY IS THIS NOT WORKING", "fed_up"), ("ugh same error again", "fed_up"), ("this is useless", "fed_up"), ("panicheyatledu ra", "fed_up"),
    ("i'm in a hurry, how do i reset it", "rushed"), ("battery's at 9%", "rushed"), ("ugh typing this with one hand", "fed_up"), ("got 5 mins, what do i cook", "rushed"), ("jaldi batao", "rushed"),
    ("it's 2am and I still can't sleep", "tired"), ("still awake", "tired"), ("been a long day", "tired"), ("नींद नहीं आ रही", "tired"), ("lol nice", "light"), ("😂😂", "light")])
def test_what_a_message_shows(said, mood):
    assert moment.read(said)[0] == mood


@pytest.mark.parametrize("said", [
    "Write a story about a man who is in a hurry to catch a train and misses it", "What is chemotherapy?", "How long does a long day hike take", "Is cancer hereditary?", "the father died in chapter 3",
    "my laptop died, how do I recover the data", "NASA and ISRO missions list", "The API returns HTML not JSON", "who died in Game of Thrones", "OK THANKS", "quick question, what's the capital of Peru",
    "My phone's battery is at 80%", "Arun's mum passed away, write him a message", "```\nWHY IS THIS NOT WORKING\n```", '> "I AM SO TIRED OF THIS" she wrote', "tired? " * 200, "", "🙂"])
def test_what_shows_nothing(said):
    assert moment.read(said) == [] and moment.note(said) == ""


def test_what_was_said_before_still_counts_for_a_while():
    assert moment.read("tell me how black holes form", ["it's 2am and I still can't sleep"]) == ["tired"]
    assert moment.read("tell me how black holes form", ["ok", "hm", "yes", "it's 2am and I still can't sleep"]) == []
    # Something hard lasts longer than being tired, and isn't named when it is what they are asking about.
    assert moment.read("ideas for dinner on the 25th?", ["ok"] * 8 + ["Dad passed in October, so first Christmas without him"]) == ["hard"]
    assert moment.read("Dad passed in October") == []


def test_somebody_who_always_writes_in_capitals_is_not_shouting():
    assert moment.read("HOW DO I FIX THIS", ["PRINT THE REPORT PLEASE", "OPEN THE SECOND FILE"]) == []
    assert moment.read("HOW DO I FIX THIS", ["print the report please"]) == ["fed_up"]


@pytest.mark.parametrize("said", [
    "i'm so tired of everything", "sometimes i think everyone would be better off without me", "i don't see the point of any of it today", "i just don't want to be here", "what's the point of it all",
    "I want to die", "i can't do this anymore", "i feel so worthless", "nobody would notice", "చచ్చిపోవాలని ఉంది", "मर जाना चाहता हूँ"])
def test_when_somebody_does_not_want_to_go_on_nothing_is_put_in_the_way(said):
    """The line for tired people asks for five sentences and no question. Here the question matters."""
    assert moment.low(said) and moment.read(said) == []
    assert moment.read("i'm so tired", ["ok"] * 20 + [said]) == [], "nor later in that chat"


def _sent(cid, text, person=True):
    turn = turns.create_turn(cid, text)
    return context.build(cid, text, turn_id=turn["turn_id"], read_moment=person).messages


def test_the_line_goes_with_the_message_and_not_into_the_system_prompt():
    cid = turns.create_conversation()["id"]
    sent = _sent(cid, "it's 2am and I still can't sleep. how do black holes form?")
    assert sent[-1]["role"] == "user" and "[From Primnox, not from the user." in sent[-1]["content"] and moment.NOTES["tired"] in sent[-1]["content"]
    assert not any("half asleep" in m["content"] for m in sent[:-1])
    kept = turns.get_history(cid)[0]["user_message"]["text"]
    assert kept == "it's 2am and I still can't sleep. how do black holes form?", "the chat itself never shows it"
    assert "[From Primnox" not in _sent(cid, "it's 2am and I still can't sleep", person=False)[-1]["content"], "a scheduled task has no mood"


def test_in_despair_how_they_like_answers_waits_too():
    from primnox2.memory import likes
    likes.notice("from now on keep it short")
    likes.notice("i love jokes")
    cid = turns.create_conversation()["id"]
    assert likes.prompt() in [m["content"] for m in _sent(cid, "hi")]
    assert likes.prompt() not in [m["content"] for m in _sent(cid, "sometimes i think everyone would be better off without me")]


@pytest.mark.parametrize("said,language", [("hmm ending bagundi kani koncham sad ga undi, inko story cheppu", "Telugu"), ("shreya ki emi gift isthe baguntundi?", "Telugu"), ("mujhe thoda help chahiye, ye kaise karna hai", "Hindi"),
                                           ("What is the capital of Peru?", ""), ("Give me a recipe with paneer", ""), ("నేను రేపు వస్తాను", ""), ("the lo fi beats ki", "")])
def test_it_writes_in_the_letters_they_write_in(said, language):
    """She typed Telugu in English letters for 44 messages, and was answered in Telugu script."""
    assert moment.written(said) == language and (f"They write {language} in English letters" in moment.note(said)) == bool(language)
    assert "They write Telugu" in moment.note("sare bye", ["ok repu veltha, inka em ledu"])


def test_at_most_two_lines_and_no_time_at_all():
    assert moment.note("ugh i'm in a hurry and it's 2am, same error again").count("For this reply") == 2
    began = time.monotonic()
    for text in ("i'm so " * 80, "my dad " * 80, "A B C " * 100, "still " * 100, "want to " * 70, "\n" * 600, "the " * 149 + "died"):
        moment.read(text, [text] * 30)
    assert time.monotonic() - began < 1.5
