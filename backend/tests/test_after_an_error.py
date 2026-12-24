"""A reply that never came: what was asked is known to the next message, and what was answered on the way needn't be
answered again (2026-12-24)."""
from __future__ import annotations

import pytest

from primnox2.chat import told, turns
from primnox2.context import service as context


def failed(cid, text, code="provider_unreachable", **kw):
    tid = turns.create_turn(cid, text, **kw)["turn_id"]
    turns.fail(tid, code, "The provider is having trouble.", True)
    return tid


def done(cid, text, reply="Okay."):
    tid = turns.create_turn(cid, text)["turn_id"]
    turns.complete(tid, reply)
    return tid


def sent(cid, text):
    tid = turns.create_turn(cid, text)["turn_id"]
    return context.build(cid, text, turn_id=tid).messages[-1]["content"]


@pytest.fixture(params=[False, True], ids=["kept", "incognito"])
def cid(request):
    return turns.create_conversation("Errors", incognito=request.param)["id"]


def test_so_is_about_what_was_asked_before_the_error(cid):
    done(cid, "hi")
    failed(cid, "how long does basmati rice need?")
    assert sent(cid, "so?") == 'so?\n(Just before this I wrote, and got no answer because of an error: "how long does basmati rice need?")'


def test_all_of_it_when_it_failed_more_than_once(cid):
    failed(cid, "how long does basmati rice need?")
    failed(cid, "hello?")
    text = sent(cid, "are you there")
    assert text.index("basmati") < text.index("hello?")


def test_the_same_words_again_are_enough(cid):
    failed(cid, "How long does basmati rice need?")
    assert sent(cid, "how long does basmati rice need") == "how long does basmati rice need"


def test_nothing_of_it_once_there_was_a_reply(cid):
    failed(cid, "how long does basmati rice need?")
    done(cid, "how long does rice need?")
    assert sent(cid, "and pasta?") == "and pasta?"


def test_not_what_they_stopped_themselves(cid):
    turns.finish_cancelled(turns.create_turn(cid, "write me a poem about rain")["turn_id"], "")
    assert sent(cid, "never mind, what's 2+2?") == "never mind, what's 2+2?"


@pytest.mark.parametrize("code", ["blocked_by_hook", "context_overflow", "refused", "asset_failed"])
def test_not_what_may_not_go_or_cannot(cid, code):
    """A message a project's hook refused would have gone to the model with the next one, and one the provider won't
    answer would have broken every message after it."""
    failed(cid, "the password is hunter2", code=code)
    assert sent(cid, "ok, and now?") == "ok, and now?"


def test_nor_what_has_been_asked_again(cid):
    first = failed(cid, "how long does basmati rice need?")
    turns.complete(turns.retry_turn(first)["turn_id"], "Ten minutes.")
    assert sent(cid, "thanks") == "thanks"


def test_a_very_long_one_is_shortened(cid):
    failed(cid, "a" * 40_000)
    assert len(sent(cid, "so?")) < 2_000


def test_an_answer_given_before_the_error_goes_along_when_it_is_tried_again(cid):
    """ "Which job is it?", "the evening one", an error, Retry: and it asked which job it was."""
    first = turns.create_turn(cid, "help me with a cover letter")["turn_id"]
    told.answered(first, "Which job is it?", "the evening one")
    turns.fail(first, "provider_unreachable", "x", True)
    again = turns.retry_turn(first)["turn_id"]
    assert context.build(cid, "help me with a cover letter", turn_id=again).messages[-1]["content"] == 'help me with a cover letter\n(You asked: "Which job is it?" I said: "the evening one")'
    turns.complete(again, "Here it is.")
    assert [m["content"] for m in context.build(cid, "thanks").messages if m["role"] == "user"][0].count("evening one") == 1


def test_but_not_after_a_whole_reply_or_with_other_words(cid):
    """The wrong button pressed, Retry: then the question is what they want."""
    first = turns.create_turn(cid, "help me with a cover letter")["turn_id"]
    told.answered(first, "Which job is it?", "the evening one")
    turns.complete(first, "Here it is.")
    again = turns.retry_turn(first)["turn_id"]
    assert context.build(cid, "help me with a cover letter", turn_id=again).messages[-1]["content"] == "help me with a cover letter"
    turns.fail(again, "provider_unreachable", "x", True)
    told.answered(again, "Which job is it?", "the front desk")
    other = turns.retry_turn(again, "help me with a poem")["turn_id"]
    assert "front desk" not in context.build(cid, "help me with a poem", turn_id=other).messages[-1]["content"]
