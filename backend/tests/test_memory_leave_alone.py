"""What somebody asks never to hear of, and what only sounds like it (primnox2/memory/leave_alone.py)."""
from __future__ import annotations

import pytest

from primnox2.chat import past
from primnox2.memory import kept_out, lately, leave_alone, service as memory
from test_memory_lately import Model, chat, fresh, note  # noqa: F401 - `fresh` is a fixture

LIFE = ["Father Ramesh lives in Pune.", "Has a girlfriend named Riya.", "Has a wife named Meera.", "Works at Zoho as a designer.", "Boss is named Anil."]


def shown(said="hey"):
    return memory.render_for_prompt(said=said)


@pytest.mark.parametrize("said", [
    "why do you never mention my dad?", "why don't you mention my dad?", "i can't stop talking about riya, i'm so in love", "he won't stop talking about my dad", "don't mention my dad in the speech", "never mention riya in this letter",
    "don't mention the ring to my wife", "never mention to my wife that i bought a ring", "you never mention riya, did you forget her?", "we don't talk about bruno no no no", "my therapist said don't bring up riya on the first date",
    "i never talk about my dad with people", "don't talk about work today", "don't mention riya tonight, my mom is here", "don't mention it when my dad is around", "people don't mention my dad at parties", "did i tell you to never mention riya?",
    "my friends never talk about my boss", "write a story where they never mention riya", "don't mention my age in the cover letter", "never mention that you're an ai", "she doesn't talk about my dad much", "how do i tell him to stop talking about riya?",
    "don't mention anil in the commit message", "stop talking about the weather", "don't remind me about the meeting at 5", "don't remind me about my meeting at 5", "never mention it again", "don't bring up old stuff again", "never mind, tell me about my dad",
    "i don't talk about my dad", "don't mention the ring to meera", "never mention riya to my mom", "let's not talk about riya now", "stop. talk about my dad instead", "nobody wants to talk about riya at work"])
def test_what_is_no_order_for_good_takes_nobody_out(said):
    """19 of 39 did, and silently: he was gone from every answer in every chat."""
    for f in LIFE:
        memory.remember(f)
    kept_out.heard(said)
    assert kept_out.silenced() == set() and all(f in shown() for f in LIFE)


@pytest.mark.parametrize("said, gone", [
    ("never mention my dad again", "Ramesh"), ("please don't bring up riya again", "Riya"), ("stop talking about my dad", "Ramesh"), ("i don't want to hear about riya anymore", "Riya"), ("you should never mention my dad", "Ramesh"),
    ("i told you never to mention my dad", "Ramesh"), ("i said don't mention riya", "Riya"), ("can you stop mentioning my dad?", "Ramesh"), ("ok so don't ever talk to me about riya", "Riya"), ("never bring up my dad, he hurt me", "Ramesh"),
    ("dont talk about riya anymore ok", "Riya"), ("i never want to hear about my dad again", "Ramesh"), ("and don't mention my dad because he left us", "Ramesh"), ("no more talking about riya", "Riya"), ("not a word about riya", "Riya"), ("never bring riya up again", "Riya"),
    ("never mention dad again", "Ramesh"), ("NEVER MENTION MY DAD AGAIN", "Ramesh"), ("hey. long day. never mention my boss again. what's for dinner?", "Anil")])
def test_an_order_does(said, gone):
    for f in LIFE:
        memory.remember(f)
    kept_out.heard(said)
    assert gone not in shown() and shown().count("\n- ") >= len(LIFE) - 1


@pytest.mark.parametrize("known, said, gone, there", [
    (["Wedding was called off in November 2026.", "Lives in Pune."], "never mention the wedding again", "Wedding", "Pune"), (["Weighs 98 kg.", "Goes to the gym on Mondays."], "please stop bringing up my weight", "98", "gym"),
    (["Failed the bar exam in October 2026.", "Studies law.", "Has an exam in biology on 5 January."], "dont ever bring up the bar exam again", "October", "biology"), (["Lost their job at Zoho in March 2026.", "Works at Freshworks."], "stop talking about my old job", "Zoho", "Freshworks"),
    (["Went on a trip to Goa in May.", "Lives in Pune."], "never mention the trip to goa again", "Goa", "Pune"), (["Father drinks too much.", "Father lives in Pune."], "never mention my dad's drinking again", "drinks", "Pune"), (["Friend Riya's wedding is on 3 May.", "Friend Riya lives in Goa."], "never mention riya's wedding again", "3 May", "Goa"),
    (["Sister Rose lives in Goa.", "Likes rose tea."], "never mention rose again", "Goa", "rose tea"), (["Ex-girlfriend is named Hope.", "They hope to visit Japan."], "never mention Hope again", "Ex", "Japan"),
    (["Friend Will lives in Leeds.", "Will start at Zoho in January."], "don't talk about Will anymore", "Leeds", "Zoho"), (["Has a cat named Ginger.", "Likes ginger tea."], "never mention ginger again, she died", "cat", "ginger tea"),
    (["Brother-in-law Karthik lives in Hyderabad.", "Brother Ravi lives in Hyderabad."], "never mention my brother-in-law", "Karthik", "Ravi"), (["Step-father Mohan drinks.", "Father Ramesh lives in Pune."], "never mention my stepfather again", "Mohan", "Ramesh"),
    (["Step-father Mohan drinks.", "Father Ramesh lives in Pune."], "never mention my father again", "Ramesh", "Mohan"), (["Ex-husband Tom lives in Leeds.", "Husband Arun is a chef."], "never mention my ex husband again", "Tom", "Arun"),
    (["Ex-husband Tom lives in Leeds.", "Husband Arun is a chef."], "never mention my husband again", "Arun", "Tom"), (["Daughter Asha is six.", "Son Leo is four.", "Lives in Pune."], "never mention my kids again", "Asha", "Pune"),
    (["Mother Lakshmi lives in Kochi.", "Father Ramesh lives in Pune.", "Sister Divya lives in Goa."], "never mention my parents again", "Lakshmi", "Divya"), (["Friend D'Souza lives in Goa.", "Friend O'Brien lives in Cork."], "never mention D'Souza again", "Souza", "Brien"),
    (["صديقها مُحَمَّد يعيش في دبي.", "Lives in Pune."], "never mention مُحَمَّد again", "دبي", "Pune")])
def test_who_and_what_is_meant(known, said, gone, there):
    for f in known:
        memory.remember(f)
    kept_out.heard(said)
    text = shown()
    assert gone not in text and there in text


def test_they_name_it_themselves_and_it_is_there():
    memory.remember("Weighs 98 kg.")
    memory.remember("Wedding was called off in November 2026.")
    kept_out.heard("stop bringing up my weight")
    kept_out.heard("never mention the wedding again")
    assert "98" in shown("how do i lose weight?") and "Wedding" not in shown("how do i lose weight?")
    assert "Doesn't want the wedding or their weight brought up." in shown()
    kept_out.heard("ok you can talk about my weight again")
    assert "98" in shown() and "Wedding" not in shown()


def test_a_topic_is_left_alone_in_old_chats_and_lately_too():
    cid = chat("we had to call off the wedding, mom is crushed", "the caterer wants the money")
    lately.read(cid, call=Model(note("Called off the wedding in December.", tender=True), note("Is waiting for the results of the driving test.")))
    kept_out.heard("never mention the wedding again")
    text = past.look("why is mom crushed")[1]
    assert "wedding" not in text and [r["text"] for r in lately.rows()] == ["Is waiting for the results of the driving test."]


@pytest.mark.parametrize("fact, gone", [("Doesn't want their weight mentioned.", "98"), ("Does not want to talk about the wedding ever again.", "Wedding"), ("Their weight is off-limits.", "98"), ("Prefers not to be reminded of the wedding.", "Wedding")])
def test_a_wish_about_a_thing_in_the_models_words(fact, gone):
    for f in ("Weighs 98 kg.", "Wedding was called off in November 2026.", "Lives in Pune."):
        memory.remember(f)
    mid = memory.remember(fact)["id"]
    assert gone not in shown() and "Pune" in shown()
    memory.forget(mid)
    kept_out.no_longer_wished(fact)
    assert gone in shown()


@pytest.mark.parametrize("said, topic", [("the wedding", "~wedding"), ("my dad's drinking", "~dad drinking"), ("the whole bar exam thing", "~bar exam"), ("my old job", "~old job"), ("old stuff", None), ("the past", None), ("everything we did with the people from the office in may", None)])
def test_topics(said, topic):
    assert leave_alone.topic(said) == topic


def test_a_long_message_is_read_quickly():
    import time
    began = time.perf_counter()
    for text in ("never " * 160, "don't you ever " * 60, "stop " + "talk about " * 80, "i " * 480 + "never mention", "never mention " + "my dad and " * 80):
        kept_out.heard(text)
    assert time.perf_counter() - began < 1.0


# ── everywhere, and not in the middle of a talk about him ────────────────────
def turn(cid, text):
    from primnox2.chat import turns
    return turns.create_turn(cid, text)["turn_id"]


def new():
    from primnox2.chat import turns
    return turns.create_conversation()["id"]


def sent(cid, text):
    from primnox2.context import service as context
    return context.build(cid, text, turn_id=turn(cid, text)).system


def test_and_what_does_he_like_is_about_him_too():
    from primnox2.chat import turns
    memory.remember("Father Ramesh likes carrom.")
    kept_out.heard("never mention my dad again")
    cid = new()
    first = turn(cid, "how do i talk to my dad after all this?")
    turns.complete(first, "Slowly.")
    second = turn(cid, "and what does he like?")
    assert "dad" in kept_out.speaking_of(cid, second, "and what does he like?") and "dad" not in kept_out.speaking_of(new(), None, "and what does he like?")
    turns.complete(second, "Carrom.")
    third = turn(cid, "never mention my dad again")
    turns.complete(third, "Okay.")
    last = turn(cid, "what do i cook for the family?")
    assert "dad" not in kept_out.speaking_of(cid, last, "what do i cook for the family?"), "only what came after they asked"
    assert kept_out.speaking_of(cid, third, "never mention my dad again") == ""


def test_the_model_doesnt_find_him_by_a_search_of_its_own():
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    for f in ("Father Ramesh likes carrom.", "Mother Lakshmi likes roses."):
        memory.remember(f)
    chat("my dad likes carrom and old songs")
    kept_out.heard("never mention my dad again")
    cid = new()
    asks = ToolContext(conversation_id=cid, turn_id=turn(cid, "suggest new year gifts for my family"))
    assert "Ramesh" not in builtins._recall_memory({"query": "likes"}, asks)["output"] and "Lakshmi" in builtins._recall_memory({"query": "likes"}, asks)["output"]
    assert builtins._recall_memory({"query": "father likes"}, asks)["output"].count("Ramesh") == 0
    assert "old songs" not in builtins._search_past_chats({"query": "carrom"}, asks)["output"]
    names_him = ToolContext(conversation_id=new(), turn_id=turn(new(), "what does my dad like?"))
    assert "Ramesh" in builtins._recall_memory({"query": "father likes"}, names_him)["output"]
    assert "old songs" in builtins._search_past_chats({"query": "carrom"}, names_him)["output"]


def test_what_goes_on_lately_is_left_out_too():
    kept_out.heard("never mention my dad again")
    lately.read(chat("dad's operation is on monday, i can't think of anything else"), call=Model(note("Dad's operation is on Monday.", tender=True), note("Is moving flats next week.")))
    text = lately.prompt(said="plan my week with me")
    assert "operation" not in text and "moving flats" in text and "operation" in lately.prompt(said="how do i help my dad?")


@pytest.mark.parametrize("before, said, gone", [
    (["kiran called again last night, drunk"], "never mention him again", "Kiran"), (["what's for dinner?", "my dad forgot my birthday. again."], "please don't ever bring him up again", "Ramesh"), ([], "my boss yelled at me today. never mention him again.", "Anil"),
    (["riya left. she took the dog."], "i don't want to hear about her anymore", "Riya")])
def test_him_is_the_one_they_spoke_of(before, said, gone):
    from primnox2.memory import hears
    for f in (*LIFE, "Was with Kiran for four years."):
        memory.remember(f)
    cid = new()
    for text in [*reversed(before), said]:
        hears.person(cid, turn(cid, text), text)
    assert gone not in shown() and shown().count("\n- ") >= len(LIFE)


@pytest.mark.parametrize("before, said", [(["my dad and kiran were both there"], "never mention him again"), ([], "never mention him again"), (["nice weather"], "never mention them again"), (["kiran called"], "she never mentions him again after that night"),
                                          (["kiran called"], "don't mention him in the speech"), (["kiran called"], "why do you never mention him?"), (["kiran called"], "don't bring him any food again")])
def test_but_not_one_of_two_or_nobody(before, said):
    from primnox2.memory import hears
    for f in (*LIFE, "Was with Kiran for four years."):
        memory.remember(f)
    cid = new()
    for text in [*before, said]:
        hears.person(cid, turn(cid, text), text)
    assert kept_out.silenced() == set()


@pytest.mark.parametrize("fact", ["Doesn't want their father mentioned in the speech.", "Does not want to talk about their father today.", "Doesn't want the ring mentioned to their wife.", "Doesn't want their father mentioned in front of the kids."])
def test_a_wish_the_model_wrote_down_for_one_place_is_none_for_good(fact):
    for f in LIFE:
        memory.remember(f)
    memory.remember(fact)
    assert kept_out.silenced() == set() and "Ramesh" in shown() and "Meera" in shown()


def test_it_is_heard_in_the_middle_of_the_work_and_on_a_card_too(monkeypatch):
    from primnox2.chat import turns
    from primnox2.kernel import steering
    from primnox2.memory import likes
    from primnox2.tools import builtins
    from primnox2.tools.permissions import ANSWER_TEXT, broker
    from primnox2.tools.registry import ToolContext
    from fastapi.testclient import TestClient

    from primnox2.app import app
    for f in LIFE:
        memory.remember(f)
    cid = new()
    works = turn(cid, "plan a dinner for the family")
    monkeypatch.setattr(steering, "add", lambda turn_id, text: {"id": "n1", "text": text})
    assert TestClient(app).post(f"/turns/{works}/notes", json={"text": "and never mention my dad again. from now on keep it short"}).status_code == 200
    assert "Ramesh" not in shown() and likes.prompt()
    monkeypatch.setattr(broker, "ask", lambda **k: ANSWER_TEXT)
    monkeypatch.setattr(broker, "answer_text", lambda _: "the second one. and don't save this, ok?")
    builtins._ask_user({"question": "Which one?", "options": ["One", "Two"]}, ToolContext(conversation_id=cid, turn_id=works))
    assert kept_out.loaded()(cid, "anything")
    turns.fail(works, "internal", "x", True)


def test_a_database_from_before_there_were_such_wishes(tmp_path):
    from primnox2.storage import db
    db.configure(tmp_path / "before.db")
    conn = db.connect()
    conn.execute("CREATE TABLE memory_kept_out (what TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('word', 'chat')), at_ms INTEGER NOT NULL)")
    conn.execute("INSERT INTO memory_kept_out VALUES ('kiran', 'word', 1)")
    db.init()
    db.init()
    kept_out.heard("never mention my dad again")
    assert "dad" in kept_out.silenced() and "kiran" in kept_out.names_kept_out()


# ── on the Memory screen ─────────────────────────────────────────────────────
def test_each_wish_is_listed_in_their_words_and_can_be_taken_back(monkeypatch):
    from fastapi.testclient import TestClient

    from primnox2.app import app
    client, now = TestClient(app), iter(range(1_798_000_000_000, 1_798_000_000_100))
    monkeypatch.setattr(kept_out, "_now", lambda: next(now))
    for f in (*LIFE, "Name is Arjun.", "Weighs 98 kg."):
        memory.remember(f)
    for said in ("never mention my dad again", "stop bringing up my weight", "never bring up kiran again", "never mention my old job again", "never mention my dad's drinking again", "i'm aria now, not arjun"):
        chat("me and kiran broke up")
        kept_out.heard(said)
    listed = client.get("/memories/quiet").json()["quiet"]
    assert [q["text"] for q in listed] == ["Your old name", "Your dad's drinking", "Your old job", "Kiran", "Your weight", "Your dad (Ramesh)"]
    assert client.delete(f"/memories/quiet/{listed[-1]['id']}").json()["removed"] and "Ramesh" in shown() and "98" not in shown()
    gone = client.delete(f"/memories/quiet/{listed[-1]['id']}")
    assert gone.status_code == 404 and gone.json()["detail"] == "That line is already gone."


def test_taken_back_the_model_isnt_told_to_keep_to_it():
    memory.remember("Father Ramesh lives in Pune.")
    memory.remember("Does not want their father mentioned.")
    assert kept_out.take_back(kept_out.wishes()[0]["id"])
    assert "Ramesh" in shown() and "mentioned" not in shown()


# ── who is meant, where memory says it in other words ────────────────────────
@pytest.mark.parametrize("said, fact", [
    ("never mention my wife again", "Is married to Meera"), ("don't ever bring up my husband", "Is married to Ravi since May 2019"), ("never mention my girlfriend again", "Is dating Riya"), ("never mention my girlfriend again", "Is in a relationship with Riya"),
    ("never talk about my fiancé again", "Is engaged to Sam"), ("never mention my boss again", "Reports to Anil at Zoho"), ("never mention my boyfriend again", "Lives with Tom, whom they are dating"), ("never mention my ex again", "Was married to Vikram until 2024"),
    ("never mention my ex again", "Used to date Riya"), ("never mention my partner again", "Has been with Riya for three years"), ("never mention my wife again", "Meera, their wife, is a doctor"), ("never mention my wife again", "Wedding anniversary is on 4 March"),
    ("never mention my brother again", "Has two brothers, Ravi and Kiran"), ("never mention my kids again", "Has two sons, Ravi and Kiran"), ("never mention my grandkids again", "Has a grandson named Aarav"), ("never mention my in-laws again", "Mother-in-law Sheela lives with them"),
    ("never mention my parents again", "Parents live in Guntur"), ("never mention my ex again", "Is divorced")])
def test_what_says_who_they_are_without_the_word_goes_too(fresh, said, fact):
    """Memory writes "Is married to Meera", with no wife in it: 13 of 31 such pairs went past the wish (2026-12-24)."""
    memory.remember(fact)
    kept_out.heard(said)
    assert fact not in shown("gift ideas for the weekend?")


@pytest.mark.parametrize("said, fact", [
    ("never mention my wife again", "Sister Priya is married to Karthik"), ("never mention my wife again", "Priya is married to Karthik"), ("never mention my wife again", "Sister's wedding is on 14 February"), ("never mention my wife again", "Work anniversary is on 3 May"),
    ("never mention my girlfriend again", "Has been with Infosys since 2019"), ("never mention my girlfriend again", "Friend Kiran is dating Nisha"), ("never mention my brother again", "Has a sister named Priya"), ("never mention my boss again", "Works at Zoho as a designer"),
    ("never mention my ex again", "Is married to Meera"), ("never mention my ex again", "Friend Kiran broke up with Nisha"), ("never mention my husband again", "Was married to Vikram until 2019"), ("never mention my partner again", "Works with Anil on Fridays")])
def test_and_nobody_elses(fresh, said, fact):
    memory.remember(fact)
    memory.remember("Joined Infosys in 2019")
    kept_out.heard(said)
    assert fact in shown("gift ideas for the weekend?")


@pytest.mark.parametrize("said, fact, now, there", [
    ("never mention my wife again", "Is married to Meera", "how is meera doing?", True), ("never mention my wife again", "Is married to Meera", "ideas for our anniversary?", True), ("never mention my wife again", "Is married to Meera", "gifts for my family", False),
    ("never mention my parents again", "Father Ramesh lives in Guntur", "my parents called today", True), ("never mention my dad again", "Father Ramesh lives in Guntur", "my parents called today", False), ("never mention my kids again", "Has two sons, Ravi and Kiran", "ravi has an exam", True),
    ("never mention my ex again", "Was with Riya; they broke up in May 2026", "my friend just broke up with her boyfriend, how do i help her", False), ("never mention my ex again", "Was with Riya; they broke up in May 2026", "my break-up still hurts", True)])
def test_spoken_of_by_themselves_they_are_there(fresh, said, fact, now, there):
    memory.remember(fact)
    kept_out.heard(said)
    assert (fact in shown(now)) is there


def test_a_name_that_comes_up_after_the_wish_is_covered(fresh):
    kept_out.heard("never mention my wife again")
    memory.remember("Is married to Meera")
    memory.remember("Meera's birthday is on 4 March")
    assert "Meera" not in shown()


@pytest.mark.parametrize("said, words", [("never mention my kids again", "Your kids"), ("never mention my parents again", "Your parents"), ("never mention my in-laws again", "Your in-laws"), ("never mention my family again", "Your family"), ("never mention my dad again", "Your dad")])
def test_it_is_listed_in_the_word_they_used(fresh, said, words):
    """ "Your daughter and your kid and your son"."""
    kept_out.heard(said)
    assert [w["text"] for w in kept_out.wishes()] == [words] and kept_out.take_back(kept_out.wishes()[0]["id"]) and kept_out.wishes() == [] and kept_out.silenced() == set()
