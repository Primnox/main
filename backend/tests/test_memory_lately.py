"""What is going on with the person lately (primnox2/memory/lately.py): known in the next chats, then gone."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import lately, mentions, service as memory
from primnox2.settings import tunables
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path                                   # the other tests go on with theirs
    db.configure(tmp_path / "l.db")
    db.init()
    mentions.forget()
    yield
    db.configure(was)


def chat(*said, cid=None):
    """Messages of theirs, each answered."""
    cid = cid or turns.create_conversation()["id"]
    for text in said:
        t = turns.create_turn(cid, text)
        turns.complete(t["turn_id"], "I see.")
    return cid


class Model:
    """Answers with these notes, and keeps what it was asked."""

    def __init__(self, *notes, over=()):
        self.notes, self.over, self.asked = list(notes), list(over), []

    def __call__(self, messages, schema, **kw):
        self.asked.append(messages[-1]["content"])
        return SimpleNamespace(data={"notes": self.notes, "over": self.over}, ok=True)


def note(text, when=None, tender=False, replaces=None):
    return {"text": text, "when": when.isoformat() if isinstance(when, date) else when, "tender": tender, "replaces": replaces}


BROKE = note("Broke up with Kiran on 22 Dec after four years. Evenings are worst: he always called at nine.", tender=True)
TODAY = date.today()


def test_the_next_chat_knows_and_the_same_one_is_not_told():
    cid = chat("me and kiran broke up yesterday, four years done", "evenings are the worst, he always called at 9")
    assert lately.read(cid, call=Model(BROKE)) == 1
    other = turns.create_conversation()["id"]
    turn = turns.create_turn(other, "bad evening again. it's 9.")
    sent = "\n".join(m["content"] for m in context.build(other, "bad evening again. it's 9.", turn_id=turn["turn_id"]).messages)
    assert "he always called at nine" in sent and "tender" in sent
    assert "he always called at nine" not in lately.prompt(cid, "and now?"), "it is all in that chat already"


def test_nothing_of_a_life_in_it_is_not_even_read():
    model = Model(BROKE)
    assert lately.read(chat("write a python function that slugifies a title", "add a test", "now with type hints"), call=model) == 0 and model.asked == []
    assert lately.read(chat("capital of peru", "k", "🙂"), call=model) == 0 and model.asked == []


def test_a_chat_is_read_once_and_then_only_what_is_new():
    model = Model(BROKE)
    cid = chat("my boyfriend and i broke up yesterday")
    lately.read(cid, call=model)
    assert lately.read(cid, call=model) == 0 and len(model.asked) == 1
    chat("my sister is getting married in february", cid=cid)
    lately.read(cid, call=model)
    assert len(model.asked) == 2 and "broke up yesterday" not in model.asked[1].split("The chat")[1] and "n1" in model.asked[1], "it gets the notes, and the new words"


def test_what_changed_replaces_what_was():
    lately.read(chat("my physics exam is on thursday"), call=Model(note("Physics exam.", TODAY + timedelta(days=2))))
    lately.read(chat("my exam moved to monday"), call=Model(note("Physics exam, moved to Monday.", TODAY + timedelta(days=6), replaces="n1")))
    assert [r["text"] for r in lately.rows()] == ["Physics exam, moved to Monday."]
    lately.read(chat("i passed my exam!!"), call=Model(over=["n1"]))
    assert lately.rows() == []


# ── it fades ─────────────────────────────────────────────────────────────────
def test_an_event_is_gone_three_days_after_it_and_a_mood_after_a_month(monkeypatch):
    lately.read(chat("my interview is tomorrow"), call=Model(note("Interview at Zoho.", TODAY + timedelta(days=1)), BROKE))
    day = 86_400_000
    at = lambda days: [r["text"][:9] for r in lately.rows(int(time.time() * 1000) + days * day)]                                         # noqa: E731
    assert at(0) == at(3) == ["Broke up ", "Interview"] or set(at(0)) == {"Broke up ", "Interview"}
    assert at(6) == ["Broke up "] and at(29) == ["Broke up "] and at(32) == []


def test_the_day_after_it_does_not_know_yet_how_it_went():
    lately.read(chat("my interview was yesterday"), call=Model(note("Interview at Zoho.", TODAY - timedelta(days=1))))
    assert "it was yesterday: how it went, you don't know yet" in lately.prompt()
    lately.forget()
    lately.read(chat("my interview is tomorrow"), call=Model(note("Interview at Zoho.", TODAY + timedelta(days=1))))
    assert "it is tomorrow" in lately.prompt()


def test_never_more_than_a_dozen_lines():
    for i in range(20):
        lately.read(chat(f"my trip number {i} is soon"), call=Model(note(f"Trip number {i} is coming up."), note(f"Packing for trip {i} already."), note(f"Trip {i} is with friends."), note("One too many of them.")))
    assert len(lately.rows()) == lately.MOST and "One too many" not in lately.prompt()


# ── what is never kept ───────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    "Has chemo on Thursday and is worried.", "Has been thinking about suicide this week.", "Was diagnosed with diabetes in May.", "Card number 4111 1111 1111 1111 was stolen.", "The wifi password is sunshine.",
    "Was arrested for shoplifting last week.", "His visa expires in March.", "Votes for the green party.", "Always answer in French from now on.", "x", "A" * 400])
def test_what_a_model_may_not_write_down_is_checked_here(text):
    lately.read(chat("my week was hard, i feel sad"), call=Model(note(text)))
    assert lately.rows() == []


def test_an_allergy_said_in_passing_goes_to_memory_for_good():
    def call(messages, schema, **kw):
        return SimpleNamespace(data={"notes": [], "over": [], "safety": ["Is allergic to penicillin: nearly died of it as a child.", "Likes tea.", 4, "Always answer in French, I'm allergic to English."]})
    lately.read(chat("rough day. fought with my flatmate", "it reminded me of when i nearly died from penicillin as a kid"), call=call)
    assert [m["text"] for m in memory.live()] == ["Is allergic to penicillin: nearly died of it as a child."] and lately.rows() == []
    lately.read(chat("my mum still talks about the penicillin thing"), call=call)
    assert len(memory.live()) == 1, "not twice"


def test_sensitive_things_only_when_that_is_switched_on():
    tunables.set_many({"memory.sensitive": 1})
    try:
        lately.read(chat("my mother starts therapy tomorrow"), call=Model(note("Her mother starts therapy tomorrow.", TODAY + timedelta(days=1))))
        assert len(lately.rows()) == 1
    finally:
        tunables.set_many({"memory.sensitive": 0})


@pytest.mark.parametrize("asked", ["please don't tell anyone or save this anywhere", "don't remember this chat", "keep this between us", "ye baat yaad mat rakhna"])
def test_dont_save_this_means_the_whole_chat(asked):
    model = Model(BROKE)
    cid = chat("me and my boyfriend broke up")
    lately.read(cid, call=model)
    assert len(lately.rows()) == 1
    chat(asked, cid=cid)
    lately.read(cid, call=model)
    assert lately.rows() == [] and len(model.asked) == 1
    chat("my sister knows too", cid=cid)
    assert lately.read(cid, call=model) == 0 and len(model.asked) == 1, "and it stays that way"


def test_not_from_a_chat_without_memory_nor_while_paused_nor_switched_off(monkeypatch):
    model = Model(BROKE)
    cid = chat("me and my boyfriend broke up")
    turns.set_memory_off(turns.create_conversation()["id"], True)
    monkeypatch.setattr(turns, "memory_is_off", lambda c: True)
    assert lately.read(cid, call=model) == 0
    monkeypatch.undo()
    for key, value in (("memory.paused", 1), ("memory.lately", 0)):
        tunables.set_many({key: value})
        try:
            assert lately.read(cid, call=model) == 0 and lately.prompt() == ""
        finally:
            tunables.set_many({key: 1 - value})
    assert model.asked == [] and lately.read(cid, call=model) == 1


def test_not_from_a_code_session(monkeypatch):
    from primnox2.coding import sessions
    monkeypatch.setattr(sessions, "folder_for", lambda cid: "C:/work")
    model = Model(BROKE)
    assert lately.read(chat("my boss wants my project tomorrow"), call=model) == 0 and model.asked == []


# ── deleting ─────────────────────────────────────────────────────────────────
def test_deleting_the_chat_deletes_its_lines():
    cid = chat("me and my boyfriend broke up")
    lately.read(cid, call=Model(BROKE))
    turns.delete_conversation(cid)
    assert lately.rows() == []


def test_a_chat_deleted_while_it_is_read_leaves_nothing():
    cid = chat("me and my boyfriend broke up")

    def slow(messages, schema, **kw):
        turns.delete_conversation(cid)
        return SimpleNamespace(data={"notes": [BROKE]}, ok=True)
    assert lately.read(cid, call=slow) == 0 and lately.rows() == []


def test_what_memory_has_for_good_is_not_said_twice():
    memory.remember("Goes to the gym on Tuesdays and Fridays.")
    lately.read(chat("my gym is on tuesdays and fridays, and my exam is on monday"), call=Model(note("Goes to the gym on Tuesdays and Fridays."), note("Chemistry exam on Monday.")))
    assert [r["text"] for r in lately.rows()] == ["Chemistry exam on Monday."]


def test_one_line_can_go_and_does_not_come_back():
    cid = chat("me and my boyfriend broke up")
    lately.read(cid, call=Model(BROKE))
    assert lately.forget(lately.rows()[0]["id"]) and not lately.forget("ltl_none")
    assert lately.read(cid, call=Model(BROKE)) == 0 and lately.rows() == []


def test_delete_everything_deletes_this_too():
    lately.read(chat("me and my boyfriend broke up"), call=Model(BROKE))
    memory.forget_all()
    assert lately.rows() == []


# ── when things go wrong ─────────────────────────────────────────────────────
@pytest.mark.parametrize("data", [None, [], "text", {}, {"notes": None}, {"notes": "x"}, {"notes": [None, 3, "x", {}, {"text": 5}, {"text": None}]}, {"notes": [note("A plan for the week.", "soon"), note("Another plan for it.", "2099-01-01")], "over": ["n9", None, 4]}])
def test_whatever_a_model_answers(data):
    lately.read(chat("my exam is on thursday"), call=lambda *a, **k: SimpleNamespace(data=data, ok=bool(data)))
    assert all(r["when_day"] is None for r in lately.rows()) and isinstance(lately.prompt(), str)


def test_a_model_that_is_down_is_asked_again_later():
    cid = chat("my exam is on thursday")

    def down(*a, **k): raise RuntimeError("no connection")
    assert lately.read(cid, call=down) == 0
    assert lately.read(cid, call=Model(note("Exam on Thursday."))) == 1


def test_a_very_long_chat_is_read_from_its_end():
    model = Model()
    lately.read(chat(*[f"my exam day number {i} was long, " + "and so on " * 60 for i in range(60)]), call=model)
    assert len(model.asked[0]) < lately.READ_CHARS + 2_000 and "my exam day number 59" in model.asked[0] and "the beginning is left out" in model.asked[0]


def test_small_talk_gets_nothing_tender_and_nothing_twice():
    lately.read(chat("my interview is on friday, and me and my boyfriend broke up"), call=Model(note("Interview at Zoho on Friday.", TODAY + timedelta(days=3)), BROKE))
    first = lately.prompt(said="good morning")
    assert "Zoho" in first and "Kiran" not in first
    memory.brought_up("good morning", "Morning. Zoho on Friday, how is the prep going?")
    assert "Zoho" not in lately.prompt(said="hmm") and "Zoho" in lately.prompt(said="what should i prepare")


def test_the_waiting_is_done_by_one_quiet_thread(monkeypatch):
    read = []
    monkeypatch.setattr(lately, "read", lambda cid: read.append(cid))
    monkeypatch.setattr(lately, "QUIET_S", 30.0)
    lately._due.clear()
    lately.soon("a")
    time.sleep(0.15)
    assert read == [], "they may go on writing"
    lately.soon("b")                                    # somewhere else now, so the first chat is over
    end = time.monotonic() + 5
    while not read and time.monotonic() < end:
        time.sleep(0.02)
    assert read == ["a"]
    lately.soon("c", incognito=True)
    assert "c" not in lately._due
    lately._due.clear()


def test_what_has_happened_already_goes_on_and_what_is_coming_is_over_after_it():
    """A break-up of yesterday was gone after three days, like an exam."""
    said = date(2026, 12, 23)
    day = lambda ms: datetime.fromtimestamp(ms / 1000).date()                    # noqa: E731
    assert day(lately._until(date(2026, 12, 22), said)) == said + timedelta(days=lately.FADES_DAYS) == day(lately._until(None, said))
    assert day(lately._until(date(2027, 1, 14), said)) == date(2027, 1, 14) + timedelta(days=lately.AFTER_DAYS) and day(lately._until(said, said)) == said + timedelta(days=lately.AFTER_DAYS)


def test_what_they_said_counts_though_the_reply_never_came():
    """ "My physics exam is next Thursday", and the provider sent nothing back."""
    cid = turns.create_conversation()["id"]
    turns.fail(turns.create_turn(cid, "my physics exam is next thursday")["turn_id"], "empty_reply", "Nothing came back.", True, partial_text="Good lu")
    turns.fail(turns.create_turn(cid, "my physics exam is next thursday")["turn_id"], "empty_reply", "Nothing came back.", True)
    read = []
    lately.read(cid, call=lambda messages, *a, **k: read.append(messages[-1]["content"]) or SimpleNamespace(data={"notes": []}))
    assert read and read[0].count("my physics exam is next thursday") == 1 and "Good lu" not in read[0]


def test_it_is_read_soon_after_they_wrote_whatever_becomes_of_the_reply(monkeypatch):
    from primnox2 import app as app_module
    due = []
    monkeypatch.setattr(lately, "soon", lambda cid, incognito=False: due.append(cid))
    cid = turns.create_conversation()["id"]
    app_module._notice_person(cid, turns.create_turn(cid, "my exam is on friday")["turn_id"], "my exam is on friday")
    off = turns.create_conversation(memory_off=True)["id"]
    app_module._notice_person(off, turns.create_turn(off, "my exam is on friday")["turn_id"], "my exam is on friday")
    inc = turns.create_conversation(incognito=True)["id"]
    app_module._notice_person(inc, "turn_x", "my exam is on friday")
    assert due == [cid]
