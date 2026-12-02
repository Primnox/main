"""Study from a chat: the model running the chat decides, through `start_lesson`.

There is no keyword classifier any more, so these tests do not check which
wordings count as "teach me". They check what stays in code whoever decides
(nothing in an incognito chat or a Code session, no offers after three are turned
down), that the notice reaches the turn the way the app expects, and that a turn
where the model does not call the tool gets nothing.

The model is scripted, so a test asserts on the runtime and not on a provider's mood.
"""
from __future__ import annotations

import tempfile

import pytest

from conftest import run_turn, wait_for_turn
from primnox2.chat import turns
from primnox2.coding import sessions
from primnox2.study import chat_offers
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext, get

TOOL = '<tool name="start_lesson">{{"topic": "{topic}", "mode": "{mode}"}}</tool>'


def call(topic="TCP congestion control", mode="open"):
    return TOOL.format(topic=topic, mode=mode)


def _notices(events, turn_id):
    return [(e["payload"]["code"], e["payload"]["message"])
            for e in events.of_kind("turn.notice", turn_id)
            if e["payload"]["code"].startswith("study_")]


def _turn_in(conversation_id):
    return turns.create_turn(conversation_id, "hello")["turn_id"]


# ── the topic ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw, topic", [
    ("avl rotations", "Avl rotations"),
    ("  “How a hash table works”.  ", "How a hash table works"),
    ("TCP congestion control", "TCP congestion control"),
    ("iPhone battery chemistry", "iPhone battery chemistry"),
])
def test_a_topic_is_cleaned_to_a_short_phrase(raw, topic):
    assert chat_offers.clean_topic(raw) == topic


@pytest.mark.parametrize("raw", [None, "", "   ", "it", "This", "...", "??", "stuff"])
def test_a_topic_with_nothing_teachable_is_refused(raw):
    assert chat_offers.clean_topic(raw) is None


def test_a_long_topic_is_cut_at_a_word():
    out = chat_offers.clean_topic("word " * 100)
    assert len(out) <= chat_offers.TOPIC_MAX and not out.endswith(" ")


# ── what stays in code ──────────────────────────────────────────────────────
def test_opening_and_offering_put_a_notice_on_the_turn(events, conversation):
    tid = _turn_in(conversation)
    assert chat_offers.open_lesson(conversation, tid, "binary search") == "Binary search"
    assert chat_offers.offer_lesson(conversation, tid, "merge sort") == "Merge sort"
    assert _notices(events, tid) == [("study_open", "Binary search"), ("study_offer", "Merge sort")]


def test_an_incognito_chat_never_opens_or_offers(events):
    conv = turns.create_conversation("x", incognito=True)["id"]
    tid = _turn_in(conv)
    for fn in (chat_offers.open_lesson, chat_offers.offer_lesson):
        with pytest.raises(chat_offers.Refused, match="private"):
            fn(conv, tid, "AVL rotations")
    assert _notices(events, tid) == []


def test_a_code_session_never_opens_or_offers(events):
    conv = sessions.create(tempfile.mkdtemp())["id"]
    tid = _turn_in(conv)
    for fn in (chat_offers.open_lesson, chat_offers.offer_lesson):
        with pytest.raises(chat_offers.Refused, match="Code session"):
            fn(conv, tid, "AVL rotations")
    assert _notices(events, tid) == []


def test_a_lesson_with_no_topic_or_no_turn_is_refused(conversation):
    tid = _turn_in(conversation)
    with pytest.raises(chat_offers.Refused, match="topic"):
        chat_offers.open_lesson(conversation, tid, "it")
    with pytest.raises(chat_offers.Refused, match="no chat turn"):
        chat_offers.open_lesson(conversation, None, "AVL rotations")


def test_a_chat_that_keeps_declining_stops_being_offered_but_can_still_be_taught(events, conversation):
    for _ in range(chat_offers.DECLINE_LIMIT):
        chat_offers.declined(conversation)
    tid = _turn_in(conversation)
    with pytest.raises(chat_offers.Refused, match="turned down"):
        chat_offers.offer_lesson(conversation, tid, "AVL rotations")
    assert chat_offers.open_lesson(conversation, tid, "AVL rotations") == "AVL rotations"
    assert chat_offers.declines(conversation) == 0, "asking plainly resets the count"
    chat_offers.offer_lesson(conversation, tid, "Sorting")


def test_an_offer_that_is_ignored_counts_as_a_no(conversation):
    for n in range(chat_offers.DECLINE_LIMIT):
        chat_offers.offer_lesson(conversation, _turn_in(conversation), f"Topic {n}")
    assert chat_offers.declines(conversation) == chat_offers.DECLINE_LIMIT
    with pytest.raises(chat_offers.Refused):
        chat_offers.offer_lesson(conversation, _turn_in(conversation), "One more")
    chat_offers.accepted(conversation)
    chat_offers.offer_lesson(conversation, _turn_in(conversation), "One more")


# ── the tool ────────────────────────────────────────────────────────────────
def _tool(conversation, turn_id, **args):
    return get("start_lesson").handler(args, ToolContext(turn_id=turn_id, conversation_id=conversation))


def test_the_tool_tells_the_model_what_happened(events, conversation):
    tid = _turn_in(conversation)
    out = _tool(conversation, tid, topic="AVL rotations")
    assert out["status"] == "success" and "opening in Study" in out["output"]
    assert _notices(events, tid) == [("study_open", "AVL rotations")]
    again = _tool(conversation, tid, topic="Sorting")
    assert again["status"] == "error" and "already" in again["output"]
    assert _notices(events, tid) == [("study_open", "AVL rotations")], "one lesson per reply"


def test_the_tool_offers_when_asked_to_and_rejects_a_bad_mode(events, conversation):
    tid = _turn_in(conversation)
    out = _tool(conversation, tid, topic="Merge sort", mode="offer")
    assert out["status"] == "success" and "button" in out["output"]
    assert _notices(events, tid) == [("study_offer", "Merge sort")]
    assert _tool(conversation, _turn_in(conversation), topic="x", mode="maybe")["status"] == "error"


def test_a_refusal_reaches_the_model_as_the_tools_result(events):
    conv = turns.create_conversation("x", incognito=True)["id"]
    out = _tool(conv, _turn_in(conv), topic="AVL rotations")
    assert out["status"] == "error" and "private" in out["output"]


def test_the_tool_is_advertised_in_a_chat_and_not_in_a_code_session(conversation):
    assert "start_lesson" in runtime.system_prompt(conversation_id=conversation)
    code = sessions.create(tempfile.mkdtemp())["id"]
    assert "start_lesson" not in runtime.system_prompt(conversation_id=code)


# ── through a real turn (scripted model) ────────────────────────────────────
def test_a_model_that_calls_the_tool_opens_study_before_it_replies(scripted, events, conversation):
    scripted(call(), "I've opened a lesson on that beside the chat; ask me anything as it plays.")
    tid = run_turn(conversation, "how does TCP slow down when the network is busy?")
    assert wait_for_turn(tid) == "completed"
    assert _notices(events, tid) == [("study_open", "TCP congestion control")]
    reply = turns.get_history(conversation)[-1]["assistant_message"]["text"]
    assert "opened a lesson" in reply and "<tool" not in reply


def test_a_model_that_offers_puts_the_offer_with_the_reply(scripted, events, conversation):
    scripted(call(mode="offer"), "TCP slows down by halving its window when it sees loss.")
    tid = run_turn(conversation, "how does TCP slow down?")
    assert wait_for_turn(tid) == "completed"
    assert _notices(events, tid) == [("study_offer", "TCP congestion control")]
    blocks = [b for t in turns.get_history(conversation) if t["turn_id"] == tid
              for b in (t.get("assistant_message") or {}).get("blocks") or []]
    assert {"type": "notice", "code": "study_offer", "message": "TCP congestion control"} in blocks


def test_a_model_that_does_not_call_the_tool_gets_no_lesson_however_the_ask_is_worded(scripted, events, conversation):
    scripted("A mutex is a lock that lets one thread at a time use a shared resource.")
    tid = run_turn(conversation, "teach me everything about mutexes, step by step")
    assert wait_for_turn(tid) == "completed"
    assert _notices(events, tid) == []


def test_an_incognito_turn_never_gets_a_lesson_even_if_the_model_asks(scripted, events):
    conv = turns.create_conversation("x", incognito=True)["id"]
    scripted(call(), "Here is the answer in the chat instead.")
    tid = run_turn(conv, "teach me TCP congestion control")
    assert wait_for_turn(tid) == "completed"
    assert _notices(events, tid) == []


def test_a_code_session_turn_never_gets_a_lesson_even_if_the_model_asks(scripted, events):
    conv = sessions.create(tempfile.mkdtemp())["id"]
    scripted(call(), "Here is the answer in the session instead.")
    tid = run_turn(conv, "teach me TCP congestion control")
    wait_for_turn(tid)
    assert _notices(events, tid) == []
