"""What a chat is told it has "established" (knowledge/live.py, cognition/session.py)."""
from __future__ import annotations

import pytest

from primnox2.cognition.session import extract_stated_facts
from primnox2.knowledge.live import LiveGraph


def decided(*said):
    g = LiveGraph("conv_x", persistent=False)
    for n, (role, text) in enumerate(said, 1):
        g.observe_message(text, role=role, turn=n)
    return [d["label"] for d in g.decisions()], g.render()


def test_a_statement_that_may_change_is_no_decision():
    """ "Six of you", though Arjun had dropped out a hundred messages before."""
    labels, _ = decided(("user", "we're 6 people: me, Divya, Arjun, Tejal, Sam and my mom"), ("user", "we have 45000 per person"), ("user", "Arjun dropped out, so it's 5 of us now"), ("user", "we were in Goa last year and loved it"))
    assert labels == []


def test_advice_in_a_reply_is_not_what_was_decided():
    labels, _ = decided(("assistant", "Use a neutral oil with a higher smoke point that doesn't taste of anything."), ("assistant", "Pick one wake-up time and stick to it every day."), ("assistant", "Go with a paste when the dish is a curry."))
    assert labels == []


@pytest.mark.parametrize("role,text", [
    ("user", "we'll use Postgres for the ledger"), ("user", "use EventSourcing in storage/db.py"), ("user", "let's go with the third layout"), ("user", "we decided on Hoi An for the last night"), ("user", "We're going with the Lotus Inn, booked"),
    ("user", "we should skip Sapa this time"), ("assistant", "Let's keep the retry count at five."), ("assistant", "We'll store it in pay_events."), ("assistant", "I'll extend DocumentLoader.java with a cache.")])
def test_what_was_settled_is(role, text):
    assert len(decided((role, text))[0]) == 1


def test_the_last_ten_are_shown_in_order():
    _, text = decided(*[("user", f"let's use colour number {n} for the wall") for n in range(1, 16)])
    assert "number 6 for" in text and "number 15 for" in text and "number 5 for" not in text and text.index("number 6 ") < text.index("number 15 ")


@pytest.mark.parametrize("text", ["what's the best password manager", "the password is wrong", "my pin code doesn't work", "password: required", "the username field is empty", "is the password safe there?", "reset password link please", "the pin is not working"])
def test_no_password_is_manager(text):
    assert extract_stated_facts(text) == []


@pytest.mark.parametrize("text,fact", [("the codeword is bluebird", "The codeword is bluebird"), ("codeword: ZEBRA-7", "The codeword is ZEBRA-7"), ("pin 4821 for the demo", "The pin is 4821"), ("access code BLUE", "The access code is BLUE"), ("the username is now demo_user", "The username is demo_user"), ("a = 2", "a = 2")])
def test_and_what_is_stated_is(text, fact):
    assert [f for _, f in extract_stated_facts(text)] == [fact]
