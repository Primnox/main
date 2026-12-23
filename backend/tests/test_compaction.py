"""Older turns summarised automatically near the context limit (tracker 9.12).

What must hold: the summary is made after a reply, never before; it covers
only turns that stopped fitting and goes to the model in their place; it is
rolling (a call never re-reads what a summary already covers); a failed call
changes nothing; it is never made or sent for an incognito chat; and it is
thrown away when a turn it covers changes.
"""
from __future__ import annotations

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
    ids = []
    for seq in range(start, start + n):
        tid = new_id("turn")
        with db.tx() as c:
            c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                      " VALUES (?,?,?,?,?,?)", (tid, cid, seq, "completed", seq, seq))
            for role in ("user", "assistant"):
                c.execute("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?,?,?,?,?)",
                          (new_id("msg"), tid, role, f"{role} {seq} " + "x" * size, seq))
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


@pytest.mark.parametrize("budget, tokens", [(4000, 900), (100_000, 2000), (786_432, 4000)])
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
    assert len(summary) == 1 and summary[0].startswith("Earlier in this conversation (turns 1 to")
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
    (args, kw), = calls
    assert args[0] == cid and args[2] > 0 and kw["incognito"] is False
