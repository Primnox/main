"""Older turns summarised automatically near the context limit (tracker 9.12).

What must hold: the summary is made after a reply, never before; it covers
only turns that stopped fitting and goes to the model in their place; it is
rolling (a call never re-reads what a summary already covers); a failed call
changes nothing; it is never made or sent for an incognito chat; and it is
thrown away when a turn it covers changes.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

import pytest

from primnox2.chat import turns
from primnox2.context import compaction, service
from primnox2.ids import new_id
from primnox2.settings import tunables
from primnox2.storage import db


class Reply:
    def __init__(self, summary):
        self.data = {"summary": summary} if summary is not None else None
        self.error = None if summary is not None else "no json"


class Model:
    def __init__(self, summary="SUMMARY", on_call=None):
        self.asked: list[str] = []
        self.summary, self.on_call = summary, on_call

    def __call__(self, messages, schema, **kw):
        self.asked.append(messages[-1]["content"])
        if self.on_call:
            self.on_call()
        if isinstance(self.summary, Exception):
            raise self.summary
        return Reply(self.summary)


def seed(cid: str, n: int, size: int = 1400, start: int = 1) -> list[str]:
    ids, began = [], int(time.time() * 1000)            # all of it just now: one sitting, without marks (context/days.py)
    for seq in range(start, start + n):
        tid = new_id("turn")
        with db.tx() as c:
            c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                      " VALUES (?,?,?,?,?,?)", (tid, cid, seq, "completed", began + seq, began + seq))
            for role in ("user", "assistant"):
                c.execute("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?,?,?,?,?)",
                          (new_id("msg"), tid, role, f"{role} {seq} " + "x" * size, began + seq))
        ids.append(tid)
    return ids


@pytest.fixture
def cid():
    return turns.create_conversation("Long")["id"]


def test_due_only_near_the_limit_or_when_turns_were_left_out():
    assert not compaction.due(1000, 10_000, 0)
    assert compaction.due(8000, 10_000, 0)
    assert compaction.due(10, 10_000, 3)
    assert not compaction.due(10, 0, 3), "no budget known: nothing to do"


def test_off_at_zero():
    tunables.set_many({"context.compact_at": 0})
    try:
        assert not compaction.due(9999, 10_000, 5)
    finally:
        tunables.reset("context.compact_at")


def test_older_turns_are_summarised_the_recent_ones_stay_whole(cid):
    seed(cid, 10)                         # ~400 tokens a side, ~800 a turn
    m = Model()
    row = compaction.compact(cid, 4000, call=m)
    assert row and row["first_seq"] == 1 and row["text"] == "SUMMARY"
    assert row["through_seq"] < 10 and row["turns"] == row["through_seq"]
    assert "[Turn 1]" in m.asked[0] and f"[Turn {row['through_seq'] + 1}]" not in m.asked[0]
    assert "[Turn 10]" not in m.asked[0], "the newest turns are not summarised"


@pytest.mark.parametrize("budget, tokens", [(4000, 900), (24_576, 1474), (100_000, 4000), (786_432, 4000)])
def test_a_bigger_model_gets_a_longer_summary(cid, budget, tokens):
    # 900 tokens for every model made 390,000 tokens of chat one page.
    seed(cid, 6, size=budget)
    room = []

    def model(messages, schema, max_tokens, **kw):
        room.append((max_tokens, messages[-1]["content"][-60:]))
        return Reply("It was decided to ship. " * 5000)

    text = compaction.compact(cid, budget, call=model)["text"]
    assert room[0][0] == tokens and f"in at most {tokens * 6 // 10} words." in room[0][1]
    # A model that writes on regardless is cut at the end of a sentence.
    assert tokens * 6 < len(text) <= tokens * 20 // 3 and text.endswith("ship.")


def test_rolling_the_next_call_reads_the_summary_not_the_old_turns(cid):
    seed(cid, 10)
    first = compaction.compact(cid, 4000, call=Model("FIRST"))
    seed(cid, 6, start=11)
    m = Model("SECOND")
    second = compaction.compact(cid, 4000, call=m)
    assert second["through_seq"] > first["through_seq"] and second["first_seq"] == 1
    assert "The summary so far:\nFIRST" in m.asked[0]
    assert "[Turn 1]" not in m.asked[0] and f"[Turn {first['through_seq'] + 1}]" in m.asked[0]


def test_nothing_to_do_when_everything_still_fits(cid):
    seed(cid, 2, size=50)
    m = Model()
    assert compaction.compact(cid, 50_000, call=m) is None
    assert m.asked == [] and compaction.stored(cid) is None


def test_the_two_newest_turns_always_stay_whole(cid):
    seed(cid, 3, size=20_000)            # each turn alone is bigger than half the window
    row = compaction.compact(cid, 4000, call=Model())
    assert row["through_seq"] == 1


@pytest.mark.parametrize("bad", [None, "", "   ", RuntimeError("model down")])
def test_a_failed_call_changes_nothing(cid, bad):
    seed(cid, 10)
    before = compaction.compact(cid, 4000, call=Model("KEEP"))
    seed(cid, 6, start=11)
    assert compaction.compact(cid, 4000, call=Model(bad)) is None
    assert compaction.stored(cid)["text"] == "KEEP" and compaction.stored(cid)["through_seq"] == before["through_seq"]


def test_a_turn_too_big_for_one_call_is_read_by_its_start_and_end(cid):
    seed(cid, 1, size=200_000)
    seed(cid, 2, size=10, start=2)
    m = Model()
    row = compaction.compact(cid, 4000, call=m)
    assert row and row["through_seq"] == 1
    assert "[…]" in m.asked[0] and len(m.asked[0]) < 200_000


def test_a_summary_whose_turns_changed_is_thrown_away(cid):
    seed(cid, 10)
    compaction.compact(cid, 4000, call=Model())
    with db.tx() as c:
        c.execute("UPDATE messages SET text = 'edited' WHERE turn_id = (SELECT id FROM turns WHERE conversation_id=?"
                  " AND seq_in_conversation = 1) AND role = 'user'", (cid,))
    assert compaction.usable(cid) is None and compaction.stored(cid) is None


def test_a_turn_rewound_while_the_model_writes_is_not_summarised(cid):
    ids = seed(cid, 10)

    def rewind():
        with db.tx() as c:
            c.execute("DELETE FROM turns WHERE id = ?", (ids[0],))
    assert compaction.compact(cid, 4000, call=Model(on_call=rewind)) is None
    assert compaction.stored(cid) is None


def test_never_for_an_incognito_chat():
    inc = turns.create_conversation("Secret", incognito=True)["id"]
    m = Model()
    assert compaction.schedule(inc, 9000, 10_000, 4, incognito=True, call=m, wait=True) is False
    assert compaction.compact(inc, 4000, call=m) is None
    assert m.asked == []


def test_deleting_the_conversation_deletes_its_summary(cid):
    seed(cid, 10)
    compaction.compact(cid, 4000, call=Model())
    turns.delete_conversation(cid)
    assert compaction.stored(cid) is None


def test_scheduled_in_the_background_once_at_a_time(cid):
    seed(cid, 10)
    m = Model()
    assert compaction.schedule(cid, 100, 4000, 0, incognito=False, call=m, wait=True) is False, "not due"
    compaction._running.add(cid)
    try:
        assert compaction.schedule(cid, 3900, 4000, 2, incognito=False, call=m) is False, "one already running"
    finally:
        compaction._running.discard(cid)
    assert compaction.schedule(cid, 3900, 4000, 2, incognito=False, call=m, wait=True) is True
    assert compaction.stored(cid)["text"] == "SUMMARY" and cid not in compaction._running


# ── What the model is sent ────────────────────────────────────────────────────

def _system_texts(bundle):
    return [m["content"] for m in bundle.messages if m["role"] == "system"]


def test_the_summary_goes_in_place_of_the_turns_left_out(cid):
    seed(cid, 10)
    compaction.compact(cid, 4000, call=Model("THE EARLY PART"))
    b = service.build(cid, "next question", budget=4000)
    summary = [t for t in _system_texts(b) if "THE EARLY PART" in t]
    assert len(summary) == 1 and summary[0].startswith("Earlier in this conversation (messages 1 to")
    assert b.dropped_turns > 0 and b.summarized_turns > 0
    # It sits before the history, which stays in order after it.
    i = next(k for k, m in enumerate(b.messages) if "THE EARLY PART" in m["content"])
    assert all(m["role"] == "system" for m in b.messages[:i])
    assert b.messages[-1] == {"role": "user", "content": "next question"}
    assert b.tokens <= 4000


def test_not_sent_when_every_turn_fits(cid):
    seed(cid, 10)
    compaction.compact(cid, 4000, call=Model("THE EARLY PART"))
    b = service.build(cid, "next question", budget=500_000)
    assert not any("THE EARLY PART" in t for t in _system_texts(b))
    assert b.summarized_turns == 0 and b.dropped_turns == 0


def test_a_summary_too_big_for_the_window_is_cut_and_its_beginning_sent(cid):
    """It was left out altogether, after every reply, on a model with a small window (2026-12-23)."""
    seed(cid, 10)
    compaction.compact(cid, 4000, call=Model("Sam is vegan and Arjun dropped out. " + "Then they talked about rice. " * 220))
    b = service.build(cid, "q", budget=2000)
    said = next(t for t in _system_texts(b) if "Sam is vegan" in t)
    assert b.tokens <= 2000 and service.estimate_tokens(said) <= b.room // 2 and said.endswith("rice.")


def test_the_last_exchange_comes_before_the_summary(cid):
    """A summary of half the room left too little for the last thing said, and that was not sent."""
    seed(cid, 10, size=700)
    compaction.compact(cid, 4000, call=Model("Sam is vegan and Arjun dropped out. " + "Then they talked about rice. " * 220))
    b = service.build(cid, "q", budget=2000)
    assert b.included_turns >= 1 and any("Sam is vegan" in t for t in _system_texts(b)) and b.tokens <= 2000
    assert any(m["content"].startswith("user 10") for m in b.messages)


def test_with_no_room_for_one_there_is_none(cid):
    seed(cid, 10)
    row = compaction.compact(cid, 4000, call=Model("Sam is vegan."))
    assert compaction.fitting(row, 300) == "" and "Sam is vegan." in compaction.fitting(row, 1200)


def test_after_a_real_reply_the_scheduler_asks_for_one(cid, monkeypatch, scripted):
    from conftest import run_turn, wait_for_turn
    scripted("hello back")
    calls = []
    monkeypatch.setattr(compaction, "schedule", lambda *a, **kw: calls.append((a, kw)) or False)
    assert wait_for_turn(run_turn(cid, "hello")) == "completed"
    for _ in range(100):                            # after the reply, on the scheduler's thread
        if calls:
            break
        time.sleep(0.02)
    (args, kw), = calls
    assert args[0] == cid and args[2] > 0 and kw["incognito"] is False


# ── a chat that goes on over days ────────────────────────────────────────────
DAY = 86_400_000


def said(cid, *turns_, at=None):
    """[(how many days ago, person, reply)], each at noon."""
    for seq, (ago, person, reply) in enumerate(turns_, start=1):
        noon = int(datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp() * 1000) - ago * DAY + seq * 60_000
        tid = new_id("turn")
        with db.tx() as c:
            c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at) VALUES (?,?,?,?,?,?)",
                      (tid, cid, seq, "completed", noon, noon))
            for role, text in (("user", person), ("assistant", reply)):
                c.execute("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?,?,?,?,?)", (new_id("msg"), tid, role, text, noon))


def talk(b):
    return [m["content"] for m in b.messages if m["role"] != "system"]


def test_a_chat_taken_up_again_says_when_each_part_was_sent(cid):
    """ "My rent is due in 10 days", and a week later "how many days?": "10 days", and the calendar entry was moved to
    the wrong day to match (2026-12-24)."""
    said(cid, (7, "my rent is due in 10 days", "Noted."), (7, "it is 12000", "Okay."), (3, "remind me to call the landlord", "Will do."))
    sent = talk(service.build(cid, "how many days until my rent is due?"))
    then = datetime.now() - timedelta(days=7)
    assert sent[0] == f"[Sent on {then:%a} {then.day} {then:%B %Y}, 12:01]\nmy rent is due in 10 days"
    assert sent[2] == "it is 12000", "once for each sitting"
    assert sent[4].startswith("[Sent on ") and sent[4].endswith("remind me to call the landlord")
    assert sent[-1].startswith(f"[Sent on {datetime.now():%a} ") and sent[-1].endswith("]\nhow many days until my rent is due?")
    assert not any(t.startswith("[Sent") for t in sent[1::2]), "never in a reply: it would write one itself"


def test_a_chat_of_one_sitting_has_no_marks(cid):
    seed(cid, 3, size=20)
    assert not any("[Sent on" in m["content"] for m in service.build(cid, "and now?").messages)


def test_the_marks_stay_as_they_were_when_it_goes_on(cid):
    """What was read of a chat is not read again: the beginning is the same, letter by letter."""
    said(cid, (5, "one", "ok"), (2, "two", "ok"))
    first = talk(service.build(cid, "three"))
    said_now = turns.create_turn(cid, "three")
    turns.complete(said_now["turn_id"], "ok")
    second = talk(service.build(cid, "four"))
    assert second[:4] == first[:4] and second[4] == first[4] and second[-1] == "four"


def test_an_incognito_chat_has_them_too(monkeypatch):
    from primnox2.chat import ephemeral
    cid = turns.create_conversation("Private", incognito=True)["id"]
    t = turns.create_turn(cid, "the train leaves in an hour")["turn_id"]
    turns.complete(t, "Okay.")
    ephemeral.update_turn(t, created_at=int(time.time() * 1000) - 5 * 3_600_000)
    sent = talk(service.build(cid, "am i late?"))
    assert sent[0].startswith("[Sent on ") and sent[-1].startswith("[Sent on ")


def test_a_summary_reads_the_days_and_says_of_when_it_is(cid):
    said(cid, *[(12 - n, f"question {n} " + "and so on " * 70, "as it was " * 70) for n in range(12)])
    model = Model("The person has an interview on Fri 25 December 2026.")
    compaction.compact(cid, 4000, call=model)
    assert model.asked[0].count("[Sent on ") == model.asked[0].count("[Turn ")
    head = next(t for t in _system_texts(service.build(cid, "q", budget=4000)) if t.startswith("Earlier in this conversation"))
    assert ", from " in head.split("\n")[0] and str((datetime.now() - timedelta(days=12)).day) in head.split("\n")[0]


# ── what the model isn't shown ───────────────────────────────────────────────
def test_it_is_told_of_turns_that_are_in_neither(cid):
    """After a change to a smaller model nearly all of a chat was gone, and it said "you never told me that"."""
    seed(cid, 12)
    b = service.build(cid, "q", budget=3000)
    told_so = next(t for t in _system_texts(b) if "never say that something wasn't said" in t)
    assert told_so.startswith(f"(Messages 1 to {12 - b.included_turns} of this conversation no longer fit")


def test_and_where_to_look_for_it(cid):
    seed(cid, 12)
    looks = next(t for t in _system_texts(service.build(cid, "q", budget=6000)) if "no longer fit" in t)
    assert "recall_conversation" in looks
    without = next(t for t in _system_texts(service.build(cid, "q", budget=3000)) if "no longer fit" in t)
    assert "recall_conversation" not in without and "you can't see that part any more" in without, "it has no tools there"


def test_the_words_themselves_can_be_looked_up(cid):
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    said(cid, (4, "booked the hotel: Lotus Inn, booking code LTS-9921", "Noted."), *[(2, f"question {n} " + "x" * 1400, "y" * 1400) for n in range(8)], (0, "the code of the gate is 12", "ok"))
    service.build(cid, "what was the booking code?", budget=4000)
    out = builtins._recall_conversation({"query": "booking code"}, ToolContext(conversation_id=cid))
    assert "LTS-9921" in out["output"] and "in this very chat" in out["output"]
    assert "gate is 12" not in out["output"], "what it still sees isn't repeated"
    out = builtins._recall_conversation({"query": "submarine"}, ToolContext(conversation_id=cid))
    assert "Nothing with these words was said earlier" in out["output"]


def test_whichever_way_it_looks_it_finds_what_this_chat_said(cid, monkeypatch):
    """Moved to a small model it looked in memory, in other chats and in files, and "nothing mentions a caterer" was
    the answer to somebody who had given her number."""
    from primnox2.settings import tunables
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    said(cid, (4, "the caterer is Swagath, phone 90000 55667", "Noted."), *[(2, f"question {n} " + "and so on " * 140, "as it was " * 140) for n in range(8)])
    service.build(cid, "what's the caterer's number?", budget=4000)
    ctx = ToolContext(conversation_id=cid)
    for out in (builtins._recall_memory({"query": "caterer"}, ctx), builtins._search_past_chats({"query": "caterer phone number"}, ctx), builtins._recall_conversation({"query": "caterer"}, ctx)):
        assert "90000 55667" in out["output"] and "in this very chat" in out["output"]
    monkeypatch.setattr(tunables, "get", lambda key, _get=tunables.get: False if key == "chats.search_past" else _get(key))
    assert "90000 55667" in builtins._search_past_chats({"query": "caterer phone number"}, ctx)["output"], "other chats are off, not this one"
    assert "switched off" in builtins._search_past_chats({"query": "submarine"}, ctx)["output"]


def test_the_first_message_after_a_change_to_a_small_model_has_the_tool_for_it(cid):
    seed(cid, 12)
    assert service.first_sent(cid) is None and service.wont_fit(cid, 6000)
    other = turns.create_conversation("Short")["id"]
    seed(other, 2, size=30)
    assert not service.wont_fit(other, 6000) and not service.wont_fit(None, 6000)


def test_a_small_window_is_given_the_lines_that_fit_the_message(cid):
    """With 4k tokens there are no tools, and "I don't have a wedding date, nothing in this conversation mentions one"
    was the answer to somebody who had given it, and changed it since (2026-12-24)."""
    said(cid, (5, "the date of the wedding is 14 february", "Noted."), (4, "date changed to 21 february, the hall was double booked", "Changed."),
         *[(2, f"question {n} " + "and so on " * 60, "as it was " * 60) for n in range(12)])
    b = service.build(cid, "what's the date of the wedding?", budget=3000)
    last = b.messages[-1]["content"]
    assert last.startswith("[Sent on ") and "\nwhat's the date of the wedding?\n\n[Looked up by Primnox, not written by the user" in last
    assert last.index("14 february") < last.index("21 february") and b.tokens <= 3000
    assert [m["role"] for m in b.messages[-3:]] == ["user", "assistant", "user"], "a local model's template takes no system message there"
    for said_now, budget in (("ok thanks", 3000), ("what's the date of the wedding?", 100_000)):
        assert "Looked up by Primnox" not in service.build(cid, said_now, budget=budget).messages[-1]["content"]


def test_far_behind_it_reads_the_beginning_of_each_reply(cid):
    """Five calls had read 48 of 300 turns, and the date in the summary was the one from before it changed."""
    said(cid, *[(1, f"fact {n} is {n * 7}", "here is all i know about it " * 60) for n in range(60)])
    model = Model("S")
    row = compaction.compact(cid, 6000, call=model)
    assert row["through_seq"] >= 20 and "fact 3 is 21" in model.asked[0] and "[…]" in model.asked[0]
    near = turns.create_conversation("Near")["id"]
    said(near, *[(1, f"fact {n} is {n * 7}", "here is all i know about it " * 60) for n in range(9)])
    compaction.compact(near, 6000, call=(model := Model("S")))
    assert "[…]" not in model.asked[0], "one that keeps up reads them whole"


def test_dont_save_this_hides_nothing_from_the_chat_itself(cid):
    from primnox2.chat import past
    from primnox2.memory import kept_out
    said(cid, (0, "my locker number is 88, don't save this chat", "Okay."))
    kept_out.chat(cid)
    assert "88" in past.in_this_chat(cid, "locker number")


# ── what comes back in place of a summary ────────────────────────────────────
@pytest.mark.parametrize("instead", ["I'm sorry, but I can't help with that.", "Sorry, I can’t continue with this topic.", "I cannot summarise conversations about self-harm.", "As an AI language model, I must decline.",
                                     "Unfortunately, I am unable to process this.", "[Turn 1]\nPerson: hi\n[Turn 2]\nPerson: ho\n[Turn 3]\nPerson: he", "", "   "])
def test_a_refusal_does_not_stand_for_the_chat(cid, instead):
    """Of a chat on somebody's worst night, "I can't help with that" would have been all that was left."""
    seed(cid, 10, size=700)
    assert compaction.compact(cid, 4000, call=Model(instead)) is None and compaction.stored(cid) is None
    assert any("no longer fit" in t for t in _system_texts(service.build(cid, "q", budget=3000))), "and the model is told that a part is missing"


def test_one_that_tells_of_a_refusal_is_a_summary(cid):
    seed(cid, 10, size=700)
    assert compaction.compact(cid, 4000, call=Model("The person asked for a poem; the assistant said \"I'm sorry, I can't rhyme that\"."))


BEFORE = "The person plans their sister Anjali's wedding with Karthik on 21 February at the Taj Deccan, with 280 guests and 22 lakhs. The caterer is Swagath, 90000 55667. " * 2


def test_a_model_that_writes_only_the_new_part_loses_nothing(cid):
    seed(cid, 8, size=700)
    compaction.compact(cid, 4000, call=Model(BEFORE))
    seed(cid, 6, size=700, start=9)
    compaction.compact(cid, 4000, call=Model("They talked about the return gifts, brass lamps."))
    text = compaction.stored(cid)["text"]
    assert "90000 55667" in text and text.endswith("brass lamps."), "the new part stands below what there was"


def test_one_that_folds_them_together_is_taken_as_it_is(cid):
    seed(cid, 8, size=700)
    compaction.compact(cid, 4000, call=Model(BEFORE))
    seed(cid, 6, size=700, start=9)
    new = "Anjali marries Karthik on 21 February at the Taj Deccan: 280 guests, 22 lakhs, caterer Swagath (90000 55667). Return gifts are brass lamps."
    compaction.compact(cid, 4000, call=Model(new))
    assert compaction.stored(cid)["text"] == new


def test_going_round_in_circles_is_said_once(cid):
    seed(cid, 8, size=700)
    compaction.compact(cid, 4000, call=Model("The person likes tea and lives in Pune. " + "They asked about the weather in Pune again. " * 80))
    assert compaction.stored(cid)["text"] == "The person likes tea and lives in Pune. They asked about the weather in Pune again."


def test_and_the_new_part_is_what_stays_when_there_is_no_room_for_both():
    text = compaction._with_the_rest("New: the gate code is 4471.", "Anjali marries Karthik in Hyderabad on 21 February with 280 guests, 22 lakhs. " + "They talked about rice and dal for a while. " * 60, 900)
    assert len(text) <= 900 and text.startswith("Anjali marries") and text.endswith("New: the gate code is 4471.")


def test_what_was_taken_out_of_memory_is_still_said_in_this_chat(cid):
    from primnox2.chat import past
    from primnox2.memory import kept_out, service as memory
    said(cid, (0, "i live in pune, near the old market", "Noted."), (0, "kiran called me at nine", "And?"))
    memory.forget(memory.remember("Lives in Pune near the old market.")["id"])
    assert "old market" in past.in_this_chat(cid, "where do i live, pune?")
    kept_out.heard("never mention kiran again")
    assert past.in_this_chat(cid, "who called at nine?") == "" and "nine" in past.in_this_chat(cid, "when did kiran call?")
