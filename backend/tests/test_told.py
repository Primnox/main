"""What the person said while a reply was being made (primnox2/chat/told.py): the answer to a question on a card, a note
sent while it worked. "Which job at the library is it?", "the evening shelving one", and the next message went to the model
without it (2026-12-24)."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest

from primnox2.chat import past, told, turns
from primnox2.context import compaction, service as context
from primnox2.memory import lately
from primnox2.storage import db
from primnox2.tools import builtins
from primnox2.tools.permissions import ANSWER_TEXT, ANSWER_UNCLEAR, broker
from primnox2.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "t.db")
    db.init()
    yield
    db.configure(was)


ASKED, OPTIONS = "Which job at the library is it?", ["Evening shelving", "Front desk"]


def turn(cid, text="help me with a cover letter for the city library", reply="Here is a first draft.", *, answer=None, note=None, choice=None):
    """A message, what was said while the reply was made, and the reply."""
    tid = turns.create_turn(cid, text)["turn_id"]
    if answer or choice:
        out = {}
        ctx = ToolContext(conversation_id=cid, turn_id=tid)
        t = threading.Thread(target=lambda: out.update(builtins._ask_user({"question": ASKED, "options": OPTIONS}, ctx)))
        t.start()
        for _ in range(100):
            if waiting := broker.pending_for_turn(tid):
                break
            time.sleep(0.02)
        broker.resolve(waiting["id"], choice or ANSWER_TEXT, text=answer)
        t.join()
    if note:
        told.noted(tid, note)
    turns.complete(tid, reply)
    return tid


def sent(cid, text="and now?", **kw):
    return [(m["role"], m["content"]) for m in context.build(cid, text, turn_id=turns.create_turn(cid, text)["turn_id"], **kw).messages if m["role"] != "system"]


def test_the_next_message_knows_what_was_answered():
    cid = turns.create_conversation()["id"]
    turn(cid, answer="the evening shelving one, i still have the advert")
    user, reply, _now = sent(cid)
    assert user == ("user", 'help me with a cover letter for the city library\n(You asked: "Which job at the library is it?" I said: "the evening shelving one, i still have the advert")')
    assert reply == ("assistant", "Here is a first draft."), "never in the reply: it would learn to answer its own questions"


@pytest.mark.parametrize("choice, said", [("opt1", "Front desk"), (ANSWER_UNCLEAR, "None of these (Evening shelving, Front desk)")])
def test_a_button_pressed_is_an_answer_too(choice, said):
    cid = turns.create_conversation()["id"]
    turn(cid, choice=choice)
    assert f'I said: "{said}")' in sent(cid)[0][1]


def test_a_note_sent_while_it_worked_stays_said():
    cid = turns.create_conversation()["id"]
    turn(cid, "open the report", note="no, the other window")
    assert sent(cid)[0][1] == 'open the report\n(While you worked I added: "no, the other window")'


def test_more_than_one_in_the_order_they_were_said():
    cid = turns.create_conversation()["id"]
    tid = turns.create_turn(cid, "plan my trip")["turn_id"]
    told.answered(tid, "Where to?", "goa")
    told.noted(tid, "with my mom")
    told.answered(tid, "How long?", "four days")
    turns.complete(tid, "Four days in Goa.")
    text = sent(cid)[0][1]
    assert text.index("goa") < text.index("with my mom") < text.index("four days")


def test_no_answer_is_none():
    cid = turns.create_conversation()["id"]
    tid = turns.create_turn(cid, "hi")["turn_id"]
    told.answered(tid, "Which?", "  ")
    told.answered(None, "Which?", "one")
    told.answered("turn_gone", "Which?", "one")
    turns.complete(tid, "Hello.")
    assert sent(cid)[0][1] == "hi"


def test_an_incognito_chat_has_them_in_memory_only():
    cid = turns.create_conversation(incognito=True)["id"]
    turn(cid, answer="the evening one")
    assert 'I said: "the evening one")' in sent(cid)[0][1]
    assert db.connect().execute("SELECT COUNT(*) FROM turn_said").fetchone()[0] == 0


def test_a_reopened_chat_has_the_question_and_the_answer():
    cid = turns.create_conversation()["id"]
    turn(cid, answer="the evening one", note="in british english")
    row, = turns.get_history(cid)
    assert [(s["question"], s["text"]) for s in row["said"]] == [(ASKED, "the evening one"), (None, "in british english")]
    assert row["user_message"]["text"] == "help me with a cover letter for the city library", "their message is shown as they wrote it"


def test_the_summary_of_a_long_chat_reads_them():
    cid = turns.create_conversation()["id"]
    turn(cid, answer="the evening shelving one")
    for n in range(8):
        turn(cid, f"question {n}", "x" * 2_000)
    asked = []
    compaction.compact(cid, 4_000, call=lambda m, s, **k: (asked.append(m[-1]["content"]), SimpleNamespace(data={"summary": "S"}, error=None))[1])
    assert 'I said: "the evening shelving one"' in asked[0]


def test_what_goes_on_in_their_life_is_read_from_them_too():
    cid = turns.create_conversation()["id"]
    turn(cid, "make me a plan for tomorrow", answer="my mom has her operation at 9")
    asked = []
    lately.read(cid, call=lambda m, s, **k: (asked.append(m[-1]["content"]), SimpleNamespace(data={"notes": []}, ok=True))[1])
    assert asked and "my mom has her operation at 9" in asked[0]


def test_they_are_found_in_an_earlier_chat():
    cid = turns.create_conversation("Letter")["id"]
    turn(cid, answer="the evening shelving one")
    for n in range(9):
        turn(cid, f"and {n}?", "x" * 400)
    n, text = past.look("shelving job")
    assert n == 1 and "the evening shelving one" in text
    assert [c["id"] for c in turns.search_conversations("evening shelving")] == [cid]


def test_a_chat_continued_elsewhere_takes_them_along():
    cid = turns.create_conversation()["id"]
    turn(cid, answer="the evening one")
    last = turn(cid, "thanks")
    new = turns.branch_before(last)
    assert 'I said: "the evening one")' in sent(new)[0][1]


def test_deleting_the_chat_deletes_them():
    cid = turns.create_conversation()["id"]
    turn(cid, answer="the evening one")
    turns.delete_conversation(cid)
    assert db.connect().execute("SELECT COUNT(*) FROM turn_said").fetchone()[0] == 0


def test_a_chat_the_app_wrote_before_there_was_a_place_for_them_reads_as_before():
    cid = turns.create_conversation()["id"]
    turn(cid)
    assert sent(cid)[0] == ("user", "help me with a cover letter for the city library")


# ── summaries and what was taken back ────────────────────────────────────────
def test_what_an_edit_replaced_is_in_no_summary():
    """ "Budget is 500", changed to 800 by editing the message: the summary read both, and the later one had no edge."""
    cid = turns.create_conversation()["id"]
    first = turn(cid, "the budget is 500", "Noted, 500.")
    new = turns.retry_turn(first, "the budget is 800")["turn_id"]
    turns.complete(new, "Noted, 800.")
    for n in range(8):
        turn(cid, f"question {n}", "x" * 2_000)
    asked = []
    compaction.compact(cid, 4_000, call=lambda m, s, **k: (asked.append(m[-1]["content"]), SimpleNamespace(data={"summary": "S"}, error=None))[1])
    assert "budget is 800" in asked[0] and "500" not in asked[0]


def test_a_summary_of_something_edited_since_is_thrown_away():
    cid = turns.create_conversation()["id"]
    first = turn(cid, "the budget is 500", "Noted, 500.")
    for n in range(8):
        turn(cid, f"question {n}", "x" * 2_000)
    compaction.compact(cid, 4_000, call=lambda m, s, **k: SimpleNamespace(data={"summary": "The budget is 500."}, error=None))
    assert compaction.usable(cid)
    turns.complete(turns.retry_turn(first, "the budget is 800")["turn_id"], "Noted, 800.")
    assert compaction.usable(cid) is None
