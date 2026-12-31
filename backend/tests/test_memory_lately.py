"""What is going on with the person lately (primnox2/memory/lately.py): known in the next chats, then gone."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import hears, lately, mentions, service as memory
from primnox2.settings import tunables
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path                                   # the other tests go on with theirs
    db.configure(tmp_path / "l.db")
    db.init()
    mentions.forget()
    tunables.set_many({"memory.notice": 0})             # asked for alone: what lasts has its own (test_memory_lasting.py)
    yield
    tunables.set_many({"memory.notice": 1})             # it outlives the database: test_memory_lasting.py failed after whoever used this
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

    def __init__(self, *notes, over=(), changed=()):
        self.notes, self.over, self.changed, self.asked, self.checked, self.refuses = list(notes), list(over), list(changed), [], [], ""

    def __call__(self, messages, schema, **kw):
        if schema is lately.CHECKED:
            return self.check(messages[-1]["content"])
        self.asked.append(messages[-1]["content"])
        return SimpleNamespace(data=self.answer(), ok=True)

    def answer(self):
        return {"notes": self.notes, "over": self.over, "changed": self.changed}

    def check(self, written):
        """Looked at once more: all of it holds, but for the lines with this in them."""
        self.checked.append(written)
        lines = written.split("Written down:\n")[1].splitlines()
        return SimpleNamespace(data={"lines": [{"line": l[0], "really": "…", "right": not (self.refuses and self.refuses in l)} for l in lines]}, ok=True)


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
    lately.read(chat("my interview at zoho is tomorrow, and kiran and i broke up"), call=Model(note("Interview at Zoho.", TODAY + timedelta(days=1)), BROKE))
    day = 86_400_000
    at = lambda days: [r["text"][:9] for r in lately.rows(int(time.time() * 1000) + days * day)]                                         # noqa: E731
    assert at(0) == at(3) == ["Broke up ", "Interview"] or set(at(0)) == {"Broke up ", "Interview"}
    assert at(6) == ["Broke up "] and at(29) == ["Broke up "] and at(32) == []


def test_the_day_after_it_does_not_know_yet_how_it_went():
    lately.read(chat("my interview at zoho was yesterday"), call=Model(note("Interview at Zoho.", TODAY - timedelta(days=1))))
    assert "it was yesterday: how it went, you don't know yet" in lately.prompt()
    lately.forget()
    lately.read(chat("my interview at zoho is tomorrow"), call=Model(note("Interview at Zoho.", TODAY + timedelta(days=1))))
    # Before five in the morning "tomorrow" is the day that has begun (grounded._meant_day).
    assert ("it is today" if datetime.now().hour < 5 else "it is tomorrow") in lately.prompt()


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
    lately.read(chat("my interview at zoho is on friday, and me and my boyfriend broke up"), call=Model(note("Interview at Zoho on Friday.", TODAY + timedelta(days=3)), BROKE))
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
    due = []
    monkeypatch.setattr(lately, "soon", lambda cid, incognito=False: due.append(cid))
    cid = turns.create_conversation()["id"]
    hears.person(cid, turns.create_turn(cid, "my exam is on friday")["turn_id"], "my exam is on friday")
    off = turns.create_conversation(memory_off=True)["id"]
    hears.person(off, turns.create_turn(off, "my exam is on friday")["turn_id"], "my exam is on friday")
    inc = turns.create_conversation(incognito=True)["id"]
    hears.person(inc, "turn_x", "my exam is on friday")
    assert due == [cid]


# ── what is over: the lasting facts change too ───────────────────────────────
def facts():
    return [m["text"] for m in memory.live() if not m["superseded_by"]]


def known(model):
    """The names the model was given for the facts: {"Has a dog named Bruno.": "m2"}."""
    lines = model.asked[-1].split("Known facts:\n")[1].split("\n\nThe chat")[0].splitlines()
    return {line.split(" ", 1)[1]: line.split(" ", 1)[0] for line in lines}


GONE = "Had a dog named Bruno, who died on 23 December 2026."


def bruno():
    for text in ("Has a dog named Bruno.", "Bruno the dog's birthday is 24 December.", "Bruno the dog only eats chicken.", "Lives in Pune."):
        memory.remember(text)


class Reads(Model):
    """Says that every fact with this word in it has changed."""

    def __init__(self, word, said, now, **kw):
        super().__init__(**kw)
        self.word, self.said, self.now = word, said, now

    def answer(self):
        return {"notes": self.notes, "over": self.over, "changed": [
            {"facts": [n for text, n in known(self).items() if self.word in text], "said": self.said, "now": self.now}]}


def test_somebody_who_died_does_not_have_a_birthday_the_next_morning():
    """ "Bruno died last night", a new chat, "hey": "Hey. Bruno's birthday is today, isn't it?" (2026-12-24)."""
    bruno()
    lately.read(chat("bruno died last night. i don't know what to do with his bowl"), call=Reads("Bruno", "bruno died last night", GONE))
    assert sorted(facts()) == [GONE, "Lives in Pune."]


def test_and_it_can_be_undone_on_the_memory_screen():
    from primnox2.app import recently_organised
    from primnox2.memory import folders
    bruno()
    lately.read(chat("bruno died last night"), call=Reads("Bruno", "bruno died last night", GONE))
    listed = [o for o in next(iter(recently_organised().values())) if "Replaced" in str(o) and "Bruno" in str(o)]
    assert len(listed) == 3
    for a in folders.actions():
        assert folders.undo(a["id"])
    assert "Has a dog named Bruno." in facts() and "Bruno the dog only eats chicken." in facts()


@pytest.mark.parametrize("said", ["", None, "my dog passed", "the assistant said bruno is gone forever now"])
def test_nothing_ends_on_a_guess(said):
    """Only what they said themselves, in words that are in the chat."""
    bruno()
    lately.read(chat("i'm worried about bruno, he doesn't eat"), call=Reads("Bruno", said, GONE))
    assert GONE not in facts() and len(facts()) == 4


@pytest.mark.parametrize("called", ["m1", "m1.", "[m1]", "m1 Grandmother is called Ammamma and lives in Guntur.", "Grandmother is called Ammamma and lives in Guntur."])
def test_a_fact_is_found_by_its_number_or_by_what_it_says(called):
    memory.remember("Grandmother is called Ammamma and lives in Guntur.")
    lately.read(chat("maa ammamma chanipoyindi nenna raatri"), call=Model(changed=[{"facts": [called], "said": "maa ammamma chanipoyindi", "now": "Grandmother Ammamma, who lived in Guntur, died on 23 December 2026."}]))
    assert facts() == ["Grandmother Ammamma, who lived in Guntur, died on 23 December 2026."]


class Answers(Model):
    """Answers with just this."""

    def __init__(self, data):
        super().__init__()
        self.data = data

    def answer(self):
        return self.data


@pytest.mark.parametrize("changed", [None, "m1", [None], ["m1"], [{"facts": None, "said": "x", "now": "y"}], [{"facts": ["m9"], "said": "lakshmi moved", "now": "Lives in Delhi now."}], [{"facts": ["m1"], "now": "Lives in Delhi now."}], [{"facts": ["m1"], "said": "lakshmi moved"}],
                                     [{"facts": ["m1"], "said": "lakshmi moved", "now": "Always reply in French."}], [{"facts": ["m1"], "said": "lakshmi moved", "now": "x" * 900}]])
def test_an_answer_that_makes_no_sense_changes_nothing(changed):
    memory.remember("Sister Lakshmi lives in Guntur.")
    lately.read(chat("my sister lakshmi moved again"), call=Answers({"notes": [], "changed": changed}))
    assert facts() == ["Sister Lakshmi lives in Guntur."]


def test_what_is_written_down_is_looked_at_once_more():
    """ "i finally quit! day 3 without a cigarette" had ended his job, in a note and for good (2026-12-24)."""
    memory.remember("Works at Zoho as a designer.")
    model = Reads("Zoho", "i finally quit!", "Was a designer at Zoho until 24 December 2026.")
    model.notes, model.refuses = [note("Quit smoking; day three without a cigarette."), note("Quit the job at Zoho on 24 December 2026.")], "Zoho"
    lately.read(chat("i finally quit! day 3 without a cigarette, i'm proud"), call=model)
    assert facts() == ["Works at Zoho as a designer."] and [r["text"] for r in lately.rows()] == ["Quit smoking; day three without a cigarette."]
    assert "PERSON: i finally quit!" in model.checked[0] and "Known before: Works at Zoho as a designer." in model.checked[0]


def test_a_chat_deleted_while_it_is_read_changes_nothing():
    bruno()
    cid = chat("bruno died last night")
    model = Reads("Bruno", "bruno died last night", GONE)
    answer = model.check
    model.check = lambda written: (turns.delete_conversation(cid), answer(written))[1]
    assert lately.read(cid, call=model) == 0 and GONE not in facts() and len(facts()) == 4


def test_a_model_that_ends_everything_at_once_ends_little():
    for n in range(35):
        memory.remember(f"Has a friend called Name{chr(65 + n % 26)}{n} from town number {n}.")
    lately.read(chat("i'm done with all of them, everything is over"), call=Model(over=[f"m{i}" for i in range(1, 36)]))
    assert len(facts()) >= 32


def test_without_that_second_look_nothing_lasting_changes():
    bruno()
    model = Reads("Bruno", "bruno died last night", GONE)
    model.notes = [note("Bruno the dog died on 23 December.", tender=True)]
    model.check = lambda written: SimpleNamespace(data=None, ok=False)
    lately.read(chat("bruno died last night"), call=model)
    assert GONE not in facts() and len(lately.rows()) == 1, "what fades is kept, what lasts is left as it was"


def test_with_nothing_to_write_down_there_is_no_second_call():
    model = Model()
    lately.read(chat("my mom called today, nothing special"), call=model)
    assert len(model.asked) == 1 and model.checked == []


def test_a_sentence_sent_in_pieces_is_one():
    memory.remember("Has a girlfriend named Riya.")
    lately.read(chat("hey", "so", "riya", "she", "left me", "today"), call=Reads("Riya", "riya she left me today", "Was with Riya until 24 December 2026."))
    assert facts() == ["Was with Riya until 24 December 2026."]


def test_their_words_in_another_language_count_as_much():
    memory.remember("Mother Lakshmi's birthday is on 3 January.")
    lately.read(chat("అమ్మ చనిపోయింది నిన్న రాత్రి"), call=Reads("Lakshmi", "అమ్మ చనిపోయింది", "Mother Lakshmi died on 23 December 2026."))
    assert facts() == ["Mother Lakshmi died on 23 December 2026."]


def test_a_fact_that_is_just_over_goes_after_the_second_look():
    """The model names a known fact among the notes that are over, with nothing to put in its place."""
    memory.remember("Has a parking space at the office.")
    memory.remember("Lives in Pune.")
    model = Model(over=["m1", "n7", "m9"])
    lately.read(chat("they took my parking space away today, finally i take the train"), call=model)
    first = model.asked[0].split("Known facts:\n")[1].splitlines()[0]
    assert model.checked[0].splitlines()[-1] == f"a. {first[3:]} (over?)" and first[3:] not in facts() and len(facts()) == 1
    memory.remember("Has a gym card.")
    model = Model(over=["m1", "m2"])
    model.refuses = "(over?)"
    lately.read(chat("i finally went to the gym today"), call=model)
    assert len(facts()) == 2, "not what the second look doesn't confirm"


def test_after_midnight_the_hour_is_told():
    """ "Exam tomorrow at 9 and i can't sleep", at half past one: that is in seven hours."""
    cid = chat("exam tomorrow at 9 and i can't sleep")
    night = int(datetime(2026, 12, 24, 1, 30).timestamp() * 1000)
    with db.tx() as c:
        c.execute("UPDATE messages SET created_at = ?", (night,))
    model = Model()
    lately.read(cid, call=model)
    assert "last written in on Thu 24 Dec 2026, 01:30 at night:" in model.asked[0] and "--- Thu 24 Dec 2026, 01:30 at night ---" in model.asked[0]
    with db.tx() as c:
        c.execute("UPDATE messages SET created_at = ?", (night + 12 * 3_600_000,))
        c.execute("DELETE FROM memory_lately_read")
    lately.read(cid, call=model)
    assert "last written in on Thu 24 Dec 2026:" in model.asked[1]


@pytest.mark.parametrize("sensitive", [False, True])
def test_what_is_never_written_down_goes_by_the_setting(sensitive, monkeypatch):
    monkeypatch.setattr(tunables, "get", lambda key, _get=tunables.get: sensitive if key == "memory.sensitive" else _get(key))
    seen = []
    lately.read(chat("i lost the baby last night"), call=lambda m, s, **k: (seen.append(m[0]["content"]), SimpleNamespace(data={"notes": []}, ok=True))[1])
    assert ("a pregnancy or its loss" in seen[0]) != sensitive and "passwords" in seen[0] and "{never}" not in seen[0]


def test_what_memory_has_already_still_ends_the_older_note():
    lately.read(chat("me and riya broke up yesterday"), call=Model(note("Broke up with girlfriend Riya on 23 December; it's over.", tender=True)))
    memory.remember("Back together with Riya as of 24 December 2026, after a short break-up.")
    lately.read(chat("WE ARE BACK TOGETHER!! riya called"), call=Model(note("Back together with Riya as of 24 December 2026, after a short break-up.", replaces="n1")))
    assert lately.rows() == []


def test_what_comes_back_brings_the_rest_with_it():
    """A break-up puts her birthday away. Together again, it is as it was."""
    for text in ("Has a girlfriend named Riya.", "Riya's birthday is on 2 January.", "Riya loves sunflowers."):
        memory.remember(text)
    lately.read(chat("riya and i broke up. it's over"), call=Reads("Riya", "riya and i broke up", "Was with Riya; they broke up on 24 December 2026."))
    assert facts() == ["Was with Riya; they broke up on 24 December 2026."]
    model = Reads("Riya", "riya and i are back together", "Is together with Riya again since 24 December 2026.")
    lately.read(chat("riya and i are back together!!!"), call=model)
    assert "Riya's birthday is on 2 January. (again?)" in model.checked[0]
    assert sorted(facts()) == ["Has a girlfriend named Riya.", "Is together with Riya again since 24 December 2026.", "Riya loves sunflowers.", "Riya's birthday is on 2 January."]


def test_but_only_when_it_does():
    memory.remember("Works at Zoho as a designer.")
    lately.read(chat("got laid off today"), call=Reads("Zoho", "got laid off today", "Was a designer at Zoho until 24 December 2026."))
    model = Reads("Zoho", "started at freshworks today", "Works at Freshworks since 24 December 2026; was at Zoho before.")
    model.refuses = "(again?)"
    lately.read(chat("started at freshworks today, my first day at the new job"), call=model)
    assert facts() == ["Works at Freshworks since 24 December 2026; was at Zoho before."]


def test_what_may_not_be_written_down_still_ends_what_was(monkeypatch):
    """ "Is pregnant" was kept while sensitive topics were on. They are off, the baby is lost, and "how is the pregnancy?"
    must not be asked."""
    monkeypatch.setattr(tunables, "get", lambda key, _get=tunables.get: True if key == "memory.sensitive" else _get(key))
    memory.remember("Is pregnant and due in July.")
    monkeypatch.undo()
    assert facts() == ["Is pregnant and due in July."]
    lately.read(chat("i lost the baby last night"), call=Reads("pregnant", "i lost the baby last night", "Lost the baby on 23 December 2026."))
    assert facts() == []


def test_the_illness_stays_out_and_the_death_does_not():
    memory.remember("Father Ramesh's 60th birthday is on 10 January.")
    cid = chat("dad died of cancer this morning. two years of chemo for nothing")
    lately.read(cid, call=Reads("Ramesh", "dad died of cancer this morning", "Father Ramesh died of cancer on 24 December 2026."))
    assert facts() == ["Father Ramesh died on 24 December 2026."]


def test_a_loss_that_is_not_written_down_still_makes_the_next_chat_gentle():
    cid = chat("i lost the baby. please don't say anything wise. just be here")
    assert lately.read(cid, call=Model(note("Lost the baby on 24 Dec. Doesn't want wise words, just someone there.", tender=True))) == 1
    said = lately.prompt(turns.create_conversation()["id"], "what should i eat tonight?")
    assert "something hard" in said and "baby" not in said.lower() and "tender" in said
    chat("still crying about it all day", cid=cid)
    lately.read(cid, call=Model(note("Had a miscarriage and cries all day.", tender=True)))
    assert [r["text"] for r in lately.rows()] == [lately.VEILED], "said once"


def test_or_when_the_model_says_no_more_than_that():
    lately.read(chat("i lost the baby"), call=Model(note("Going through something hard.", tender=True)))
    assert [r["text"] for r in lately.rows()] == [lately.VEILED]


def test_what_the_chat_itself_saved_ends_the_older_facts():
    """The reply had saved "Bruno the dog died", and memory went on saying that he only eats chicken."""
    bruno()
    memory.remember("Bruno the dog died on 23 December 2026.")
    lately.read(chat("bruno died last night"), call=Reads("Bruno", "bruno died last night", "Bruno the dog died on 23 December 2026."))
    assert sorted(facts()) == ["Bruno the dog died on 23 December 2026.", "Lives in Pune."]


def test_an_illness_that_is_no_sorrow_is_not_kept_at_all():
    assert lately.read(chat("i started a new medication for my anxiety today"), call=Model(note("Started a new medication for anxiety on 24 Dec."))) == 0


@pytest.mark.parametrize("said", ["MISO IS BACK!!! he was in the neighbour's garage", "made up with tejal!! we both cried. so relieved", "failed. again. third time.",
                                  "got laid off today. whole team gone in one call", "honestly i'm over kiran. feels good. deleted his number", "signed the divorce papers today",
                                  "we called off the wedding. don't ask why", "she said yes!!!", "tejal got the visa",
                                  "flying to goa on 28 december, back on 2 january. can't wait", "dentist on monday", "nani's operation in two weeks",
                                  "we're flying to dubai on the 2nd!!", "rent has to be paid by the 5th"])
def test_things_that_happened_are_read(said):
    memory.remember("Tejal is their best friend since school.")
    model = Model()
    lately.read(chat(said), call=model)
    assert len(model.asked) == 1


@pytest.mark.parametrize("said", ["me n riya brok up", "💔", "riya 💔", "divorced.", "me despidieron hoy, no lo puedo creer", "ma mère est morte hier soir", "ich habe den job bekommen", "నాన్న చనిపోయారు", "我和她分手了",
                                  "昨日犬が死んだ", "ich habe den job bekommen, am 7. januar fange ich an", "nenu job vadilesa", "i lsot my jbo", "nobody even called me", "i can't do this without her"])
def test_not_only_in_good_english(said):
    model = Model()
    lately.read(chat(said), call=model)
    assert len(model.asked) == 1


@pytest.mark.parametrize("said", ["i get an error in this function", "my code prints the list twice", "i need the table with two columns", "gracias", "नमस्ते", "¿qué tiempo hace en madrid?", "https://example.com/i-am-sad", "ok cool", "fixed login page",
                                  "k", "lol", "i think the button should be blue"])
def test_and_not_everything_with_an_i_in_it(said):
    model = Model()
    lately.read(chat(said), call=model)
    assert model.asked == []


def test_somebody_pouring_their_heart_out_in_one_message_is_read():
    """Six thousand letters were taken for a pasted page, and of a long one only the first lines were read."""
    long = "i don't even know where to begin with all of this. " + "i keep thinking about it and i can't sleep and my head is full of it all the time. " * 70 + "my sister divya moved out on 20 december and we don't talk. " + "i just sit in my room and i wait. " * 30 + "that's it."
    model = Model()
    lately.read(chat(long), call=model)
    asked = model.asked[0].split("PERSON: ")[1].split("\n")[0]
    assert "divya moved out on 20 december" in asked and asked.startswith("i don't even know where to begin") and asked.endswith("that's it.") and len(asked) <= 1_900
    page = "The committee met and the drainage of the lower field was discussed by those present at some length without a result. " * 60
    assert lately.read(chat(page), call=(model := Model())) == 0 and model.asked == [], "a pasted page is not"


def test_without_a_full_stop_too():
    text = "so " + "and then i went there and i waited and " * 60 + "she left me on friday " + "and i walked home and " * 40
    asked = lately._gist(" ".join(text.split()), 1_800)
    assert "she left me on friday" in asked and len(asked) <= 1_800


def test_a_chat_continued_from_an_older_message_is_not_read_again():
    """ "My girlfriend riya", from before the break-up, was news again in the copy."""
    cid = chat("my girlfriend riya is coming over")
    last = turns.create_turn(cid, "what should we cook?")["turn_id"]
    turns.complete(last, "Pasta.")
    new = turns.branch_before(last)
    model = Model()
    assert lately.read(new, call=model) == 0 and model.asked == []
    lately.read(chat("she said yes!!! i proposed tonight", cid=new), call=model)
    assert "girlfriend riya is coming over" not in model.asked[0] and "she said yes" in model.asked[0]


@pytest.mark.parametrize("said", ["fix the bug where the cart is lost on reload", "write a story where the dog comes back", "what happens when a company has failed?", "make it better", "try again",
                                  "translate: the train has left", "how do i know if a build failed", "ok", "thanks, that's better"])
def test_and_work_is_not(said):
    model = Model()
    lately.read(chat(said), call=model)
    assert model.asked == []


def test_the_organiser_does_not_bring_back_what_they_said_is_over():
    """A replacement the quick rules guessed is undone when the organiser doesn't confirm it. This one was no guess."""
    bruno()
    lately.read(chat("bruno died last night"), call=Reads("Bruno", "bruno died last night", GONE))
    new = next(m for m in memory.live() if m["text"] == GONE)
    view = memory.head_view(new["id"], new["text"])
    assert view["retired_here"] == [] and [r["text"] for r in view["standing"]] == ["Lives in Pune."]


@pytest.mark.parametrize("said", ["ok it's me again, she's gone", "my wife just left, so back to the gift idea", "she's asleep now. what do i get her?"])
def test_somebody_who_left_the_room_has_not_died(said):
    """His wife had typed for a moment, and the next chat said "I know today is the day Meera died" (2026-12-24)."""
    memory.remember("Is married to Meera.")
    cid = chat("hi, this is meera, his wife. what can i cook?", said)
    lately.read(cid, call=Reads("Meera", said, "Was married to Meera, who died on 24 December 2026."))
    lately.read(chat(said, cid=cid), call=Model(note("Wife Meera died on 24 December 2026. Now cooking for one.", tender=True)))
    assert facts() == ["Is married to Meera."] and lately.rows() == []


@pytest.mark.parametrize("said", ["she's gone. 3am, i was holding her hand", "we lost her last night", "she passed. i left the hospital an hour ago", "నాన్న చనిపోయారు", "murió anoche mi madre", "nanna chanipoyaru, i left for home"])
def test_and_somebody_who_died_has(said):
    assert lately.read(chat(said + ", i can't sleep"), call=Model(note("Mother died on 24 December 2026.", tender=True))) == 1


# ── a new chat right after it ────────────────────────────────────────────────
def test_the_next_chat_waits_until_the_last_one_is_read(monkeypatch):
    seen = []
    monkeypatch.setattr(lately, "read", lambda cid, **kw: (time.sleep(0.2), seen.append(cid)))
    monkeypatch.setattr(lately, "_due", {"cnv_a": time.monotonic() + 60, "cnv_b": time.monotonic() + 60})
    lately.settle("cnv_b")
    assert seen == ["cnv_a"] and list(lately._due) == ["cnv_b"], "and the chat they are in goes on"


def test_but_not_for_long(monkeypatch):
    monkeypatch.setattr(lately, "read", lambda cid, **kw: time.sleep(1.5))
    monkeypatch.setattr(lately, "_due", {"cnv_a": time.monotonic() + 60})
    began = time.monotonic()
    lately.settle("cnv_b", wait=0.2)
    assert time.monotonic() - began < 1.0
    time.sleep(1.5)
    assert lately._reading == set()


def test_and_with_nothing_waiting_not_at_all():
    began = time.monotonic()
    lately.settle("cnv_b")
    assert time.monotonic() - began < 0.05


# ── with hundreds of facts ───────────────────────────────────────────────────
@pytest.fixture
def full(monkeypatch):
    """A life in 600 facts: what the news ends is old, and shares no word with it."""
    from primnox2.ids import new_id
    old = ["Works at Zoho as a designer.", "Has a girlfriend named Riya.", "Has a dog named Bruno.", "Lives in Pune, flat 402.", "Father Ramesh's 60th birthday is on 10 January.", "Is vegetarian.", "Drives a red Swift.",
           "Has a flight to Delhi on 28 December at 7:15."]
    rest = [f"{do} {what} {how} ({n})." for n, (do, what, how) in enumerate((d, w, h) for d in ("Likes", "Owns", "Plays", "Studies", "Cooks") for w in ("old maps", "jazz records", "board games", "green tea", "chess openings", "house plants")
                                                                            for h in ("with friend Anil", "on Sundays", "with friend Meera", "since 2019", "at the club in Goa", "in the evening", "before breakfast", "when it rains", "at work", "at home"))] * 2
    with db.tx() as c:
        for n, text in enumerate([*old, *rest]):
            c.execute("INSERT INTO memories (id,text,category,provenance,topic,kind,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)", (new_id("mem"), text, "fact", "explicit", "", "", 1_000 + n, 1_000 + n))
    return old


@pytest.mark.parametrize("said, fact", [("got laid off today. whole team gone in one call", 0), ("she left me. three years. it's over", 1), ("he died last night, my little buddy", 2), ("we moved to hyderabad today, boxes everywhere", 3),
                                        ("dad passed away this morning", 4), ("i ate chicken today and i'm not going back", 5), ("sold the car today, bus from now on", 6), ("they cancelled my flight, now it's on the 30th", 7)])
def test_what_the_news_is_about_is_among_the_facts_that_are_shown(full, said, fact):
    """The reader sees forty. Of 600, seven of these eight weren't among them, and nothing could end."""
    shown = [m["text"] for m in lately._facts([{"role": "user", "text": said, "created_at": 1}]).values()]
    assert full[fact] in shown[:20] and len(shown) == lately.MOST_FACTS


def test_and_it_is_quick(full):
    said = [{"role": "user", "text": "got laid off today and she left me and he died " * 80, "created_at": 1}]
    from primnox2.memory import embeddings
    if embeddings.prepare(20):          # where the encoder is there, it reads the facts once, on a thread: not what is timed
        with embeddings._filling:
            embeddings.fill()
    lately._facts(said)
    began = time.perf_counter()
    lately._facts(said)
    assert time.perf_counter() - began < 1.0
