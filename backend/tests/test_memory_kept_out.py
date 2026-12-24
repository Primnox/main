"""What was asked to be forgotten, or not kept, isn't brought up from old chats (primnox2/memory/kept_out.py)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.memory import kept_out, lately, service as memory
from primnox2.storage import db
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "k.db")
    db.init()
    yield
    db.configure(was)


def chat(*said):
    cid = turns.create_conversation()["id"]
    for text in said:
        turns.complete(turns.create_turn(cid, text)["turn_id"], "Okay.")
    return cid


def ctx(said="forget everything about kiran please"):
    cid = turns.create_conversation()["id"]
    return ToolContext(conversation_id=cid, turn_id=turns.create_turn(cid, said)["turn_id"])


NOTHING = "Nothing that may be brought up"


def found(query):
    return builtins._search_past_chats({"query": query}, ctx())["output"]


def test_forget_somebody_and_the_old_chats_say_nothing_either():
    """ "It only came back because I searched past chats." """
    chat("remember that Kiran is my ex and works at TCS", "and Tejal is my best friend")
    memory.remember("Kiran is their ex and works at TCS.")
    assert "Kiran" in found("kiran")
    out = builtins._forget_memory({"query": "Kiran"}, ctx())
    chat("forget everything about Kiran please")
    assert out["summary"] == "forgot 1" and NOTHING in found("kiran"), "nor the chat that asked for it"
    assert "Tejal" in found("tejal friend")


def test_the_reply_to_it_goes_with_it():
    cid = turns.create_conversation("Friends")["id"]
    for you, it in (("kiran moved to pune", "Your ex, in Pune now. How is that for you?"), ("tejal lives in pune too", "Good company then.")):
        turns.complete(turns.create_turn(cid, you)["turn_id"], it)
    builtins._forget_memory({"query": "Kiran"}, ctx())
    assert "tejal" in found("pune") and "Good company" in found("pune") and "Your ex" not in found("pune")


def test_forgetting_also_where_memory_had_nothing():
    cid = chat("me and kiran broke up, my sister Divya knows")
    lately.read(cid, call=lambda *a, **k: SimpleNamespace(data={"notes": [{"text": "Broke up with Kiran.", "when": None, "tender": True}, {"text": "Divya's wedding is soon.", "when": None, "tender": False}]}))
    out = builtins._forget_memory({"query": "Kiran"}, ctx())
    assert "won't be brought up from earlier chats" in out["output"]
    assert [r["text"] for r in lately.rows()] == ["Divya's wedding is soon."] and NOTHING in found("kiran broke")


def test_talked_about_again_later_it_can_be_found_again(monkeypatch):
    chat("Kiran is my ex")
    memory.remember("Kiran is their ex.")
    builtins._forget_memory({"query": "Kiran"}, ctx())
    later = int(time.time() * 1000) + 3_600_000
    monkeypatch.setattr(turns, "now_ms", lambda: later)
    chat("Kiran called today, we are friends again")
    assert "friends again" in found("kiran") and "ex" not in found("kiran").split('"')[2].split()


def test_put_back_on_the_memory_screen_it_is_all_back():
    chat("Kiran is my ex")
    m = memory.remember("Kiran is their ex.")
    builtins._forget_memory({"query": "Kiran"}, ctx())
    assert NOTHING in found("kiran")
    memory.restore(m["id"])
    assert "Kiran" in found("kiran")


def test_a_fact_without_a_name():
    chat("remember my favourite colour is teal", "what goes with teal?")
    m = memory.remember("Their favourite colour is teal.")
    memory.forget(m["id"])                              # the cross on the Memory screen
    assert "favourite colour is teal" not in found("favourite colour")


@pytest.mark.parametrize("query,names", [("Kiran", ["kiran"]), ("everything about Kiran", ["kiran"]), ("kiran", ["kiran"]), ("favourite colour", []), ("my sister Divya", ["divya"]), ("my job at Zoho", ["zoho"])])
def test_which_names_were_meant(query, names):
    assert kept_out.names(query, [query, "Kiran is their ex.", "Their favourite colour is teal.", "Their sister Divya lives in Pune."]) == names


def test_dont_save_this_holds_for_the_whole_chat():
    cid = chat("don't save this anywhere, but i'm quitting my job in january")
    assert "quitting" in found("quitting january")
    kept_out.chat(cid)
    assert NOTHING in found("quitting january")


def test_over_http_it_is_heard_at_once(client=None):
    from fastapi.testclient import TestClient

    from primnox2 import app as app_module
    cid = turns.create_conversation()["id"]
    turn = turns.create_turn(cid, "don't save this anywhere, but i'm quitting in january")
    app_module._notice_person(cid, turn["turn_id"], "don't save this anywhere, but i'm quitting in january")
    assert kept_out.hides(cid, "anything") and TestClient


@pytest.mark.parametrize("said", [
    "don't save this anywhere, but i'm quitting my job in january", "please don't remember any of this", "do not store what i say here", "don't tell anyone, but we're moving", "keep this between us", "off the record: i hate it there",
    "never save that", "don't write this down please", "pls don't keep this, but i'm leaving him", "ye yaad mat rakhna", "idhi gurthu pettukoku", "यह याद मत रखना"])
def test_a_chat_is_kept_out_when_they_mean_it(said):
    assert kept_out.asked(said)


@pytest.mark.parametrize("said", [
    "don't write it like that", "forget what i said, let's start over", "don't save it as a pdf", "don't save this file yet", "i don't remember that", "never write a list again", "don't keep it so formal", "don't tell me the ending", "how do i store that in postgres",
    "don't record it with the camera", "we don't save it to disk", "don't save this version, only the last one", "i do not remember what we said", "why don't you remember my name", "note that i'm vegetarian",
    "don't write a novel", "don't write so much", "don't keep that tone", "don't note every step", "never write it in caps"])
def test_and_not_when_it_is_about_something_else(said):
    assert not kept_out.asked(said)


def test_the_model_tidying_up_by_itself_hides_nobody():
    """Told of a divorce it cleared the anniversary, and "who is Vikram?" was answered with "no chat mentions the name"."""
    chat("planning our anniversary, me and my husband vikram")
    memory.remember("Is married to Vikram.")
    out = builtins._forget_memory({"query": "Vikram"}, ctx("signed the divorce papers today. ten years, done."))
    assert out["summary"] == "forgot 1" and "husband vikram" in found("vikram")


@pytest.mark.parametrize("said", ["forget about kiran", "please never bring up kiran again. not his name, nothing", "don't mention kiran", "stop reminding me of kiran", "delete what you know about kiran", "kiran ko bhool jao", "remove kiran from your memory"])
def test_what_counts_as_asking(said):
    assert kept_out.wants_gone(said)


@pytest.mark.parametrize("said", ["signed the divorce papers today", "we called off the wedding. don't ask why", "riya and i broke up", "i quit my job", "what do you know about kiran?", "kiran is my best friend"])
def test_and_what_does_not(said):
    assert not kept_out.wants_gone(said)


def test_never_bring_him_up_again_holds_whatever_the_model_does():
    chat("me and kiran broke up, he moved to pune", "tejal is in pune too")
    memory.remember("Was with Kiran for four years.")
    kept_out.heard("please never bring up kiran again")
    assert NOTHING in found("kiran") and "kiran" not in found("pune") and "tejal" in found("pune")
    kept_out.heard("ok you can talk about kiran again, we're friends now")
    assert "broke up" in found("kiran")


@pytest.mark.parametrize("said", ["don't bring up the screenshot tool yet", "don't mention it!", "never talk about yourself so much", "stop talking about the weather", "don't remind me about the meeting at 5", "you can talk about anything"])
def test_a_ban_is_about_somebody(said):
    memory.remember("Was with Kiran for four years.")
    kept_out.heard(said)
    assert db.connect().execute("SELECT COUNT(*) FROM memory_kept_out").fetchone()[0] == 0


# ── bans hold for what lasts, and for people who aren't named ────────────────
def shown(said="hey"):
    return memory.render_for_prompt(said=said)


def test_never_bring_him_up_holds_for_what_lasts_too():
    for text in ("Was with Kiran for four years; they broke up in December 2026.", "Lives in Pune.", "Kiran's birthday is on 4 March."):
        memory.remember(text)
    kept_out.heard("please never bring up kiran again")
    assert "Kiran" not in shown() and "Pune" in shown() and "Kiran" not in shown("what's coming up in march?")
    assert "four years" in shown("who is kiran?"), "they speak of him themselves"
    kept_out.heard("ok you can talk about kiran again")
    assert "Kiran" in shown()


def test_what_keeps_somebody_safe_is_never_silenced():
    memory.remember("Kiran is allergic to peanuts.")
    kept_out.heard("never mention kiran again")
    assert "peanuts" in shown()


@pytest.mark.parametrize("said, gone, stays", [
    ("never mention my dad again", ["Father Ramesh lives in Pune.", "Ramesh's birthday is on 3 May."], ["Mother's name is Lakshmi."]),
    ("i don't want to hear about my ex ever again", ["Was with Kiran for four years; they broke up in December 2026.", "Kiran lives in Pune."], ["Has a sister named Divya."]),
    ("stop reminding me of my boss", ["Boss is named Anil.", "Anil likes long meetings."], ["Works at Zoho."]),
    ("not one word about my sister please", ["Has a sister named Divya.", "Divya is getting married in February."], ["Has a brother named Arjun."]),
])
def test_somebody_who_is_not_named_is_found(said, gone, stays):
    for text in [*gone, *stays]:
        memory.remember(text)
    kept_out.heard(said)
    assert not any(t in shown() for t in gone) and all(t in shown() for t in stays)


def test_somebody_who_could_be_named_without_being_known_is_named_in_the_rule():
    """With every line on him gone, "gifts for my family" still had one for dad (2026-12-24)."""
    kept_out.heard("never mention my dad again. ever.")
    assert "Doesn't want to hear about their dad, not even in passing" in shown("suggest new year gifts for my family")
    assert "Doesn't want" not in shown("i dreamt about dad"), "he is spoken of: then he may be"
    kept_out.heard("ok, you can talk about my dad again")
    assert shown("gifts for my family") == ""


def test_somebody_may_come_up_again_with_all_that_was_known():
    memory.remember("Father Ramesh lives in Pune.")
    kept_out.heard("never mention my dad again")
    assert "Ramesh" not in shown("gifts for my family")
    kept_out.heard("it's okay to talk about my dad again, we made up")
    assert "Father Ramesh lives in Pune." in shown("gifts for my family")


def test_what_hurts_goes_with_the_name_it_came_with():
    from primnox2.memory import lately
    cid = chat("me and kiran broke up, evenings are the worst")
    other = chat("my rent went up again, i'm so worried")
    with db.tx() as c:
        for i, (of, text, tender) in enumerate([(cid, "Evenings are hard since the break-up.", 1), (cid, "Waiting for a parcel.", 0), (other, "Worried about the rent.", 1)]):
            c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES (?,?,?,NULL,?,?,?)",
                      (f"ltl_{i}", of, text, tender, int(time.time() * 1000), int(time.time() * 1000) + 9 * 86_400_000))
    kept_out.heard("never mention kiran again")
    assert sorted(r["text"] for r in lately.rows()) == ["Waiting for a parcel.", "Worried about the rent."]


@pytest.mark.parametrize("said", ["i'm aria now. never use my old name", "my name is aria, not arjun", "don't call me arjun, it's aria", "it's not arjun anymore, i'm aria", "please stop using my dead name"])
def test_an_old_name_is_not_used_again(said):
    """Not from memory, not from an old chat."""
    memory.remember("Name is Arjun.")
    chat("hi, i'm arjun and i live in pune")
    memory.remember("Lives in Pune.")
    kept_out.heard(said)
    assert "Arjun" not in shown() and "Pune" in shown() and "arjun" not in found("pune").lower()


@pytest.mark.parametrize("text", ["Name is Aria, not Arjun.", "Goes by Aria (formerly Arjun).", "Is called Aria, no longer Arjun, as of 24 December 2026.", "Goes by Aria now instead of Arjun."])
def test_the_new_name_is_kept_without_the_old_one(text):
    """Kept with it, the line was hidden for the old name in it, and nobody knew what to call her."""
    memory.remember("Name is Arjun.")
    kept_out.heard("i'm aria now, not arjun. please never use the old name")
    memory.remember(text)
    assert "Aria" in shown() and "Arjun" not in shown()


@pytest.mark.parametrize("said", ["call me ari", "don't call me bro", "i'm tired now, not hungry", "it's not raining anymore", "never use my old laptop for that", "my friend is called arjun"])
def test_and_a_nickname_or_a_bad_mood_changes_no_name(said):
    memory.remember("Name is Arjun.")
    kept_out.heard(said)
    assert "Arjun" in shown()


# ── what is a name, and what is only at the beginning of a sentence ──────────
FACTS = ["Lives in Berlin.", "Works at Zoho.", "Birthday is on 26 December.", "Riya lives in Pune.", "Boss is named Li.", "Has a dog named Bruno.", "Tejal's flat is in Koti."]


@pytest.mark.parametrize("query, found", [("where riya lives", ["riya"]), ("riya's birthday", ["riya"]), ("where I work", []), ("my birthday", []), ("my boss li", ["li"]), ("bruno the dog", ["bruno"]), ("tejal", ["tejal"]),
                                          ("the Berlin trip", ["berlin"]), ("Kiran", ["kiran"]), ("the name of my dog", []), ("my flat", [])])
def test_what_somebody_asked_to_forget(query, found):
    """ "Forget where riya lives" kept the word "lives" out of every other chat, and "riya's birthday" the word birthday."""
    assert kept_out.names(query, FACTS) == found


def test_forgetting_a_trip_leaves_the_home():
    memory.remember("Lives in Berlin.")
    kept_out.forgotten("the Berlin trip")
    assert "Lives in Berlin." in shown()


@pytest.mark.parametrize("fact, said, other", [("నాన్న పేరు రమేష్.", "రమేష్", "Lives in Pune."), ("和张伟一起工作。", "张伟", "Lives in Pune."), ("Boss is named Li.", "li", "Likes long walks."), ("Friend Jo lives in Goa.", "jo", "Joins a gym.")])
def test_a_name_in_any_script_and_of_any_length(fact, said, other):
    for t in (fact, other):
        memory.remember(t)
    kept_out.heard(f"please never mention {said} again")
    assert fact not in shown() and other in shown()
    assert fact in shown(f"who is {said}?")


@pytest.mark.parametrize("fact", ["Does not want their father mentioned or brought up.", "Doesn't want to talk about their dad.", "Never wants to be reminded of their father.", "Prefers not to hear about their dad.", "Their father is off-limits.",
                                  "Their father is never to be mentioned."])
def test_a_wish_said_in_any_language_holds_like_one_in_english(fact):
    """ "Naa nanna gurinchi eppudu matladaku": the model puts it in a fact, and the code goes by that."""
    memory.remember("Father Ramesh lives in Pune.")
    memory.remember(fact)
    assert "Ramesh" not in shown("suggest new year gifts for my family") and "Doesn't want to hear about their dad" in shown("suggest new year gifts for my family")


def test_and_ends_when_the_fact_is_taken_out():
    from fastapi.testclient import TestClient

    from primnox2.app import app
    client = TestClient(app)
    memory.remember("Father Ramesh lives in Pune.")
    mid = memory.remember("Does not want their father mentioned.")["id"]
    assert "Ramesh" not in shown()
    client.delete(f"/memories/{mid}")
    assert "Father Ramesh lives in Pune." in shown()
    client.patch(f"/memories/{mid}", json={"restore": True})
    assert "Ramesh" not in shown(), "and holds again when it is put back"
    client.patch(f"/memories/{mid}", json={"text": "Likes to talk about their father."})
    assert "Father Ramesh lives in Pune." in shown()


def test_forget_him_altogether_does_not_lift_the_wish():
    memory.remember("Wants Kiran never mentioned.")
    builtins._forget_memory({"query": "Kiran"}, ctx("forget everything about kiran"))
    memory.remember("Kiran lives in Pune.")
    assert "Kiran" not in shown()


@pytest.mark.parametrize("fact", ["Doesn't want coffee after six.", "Never eats meat.", "Doesn't like to talk on the phone.", "Works on a talk about bees.", "Has a father named Ramesh.", "Does not want to work on Sundays."])
def test_and_other_wishes_are_none_of_these(fact):
    memory.remember(fact)
    assert kept_out.silenced() == set()


@pytest.mark.parametrize("text, found", [("Prefers not to hear about Taylor Swift.", {"taylor"}), ("Kiran Rao is their ex.", {"kiran"}), ("Lives in New Delhi with Aunt Leela.", {"delhi", "leela"}), ("Works with Dr Weber and Jean-Luc.", {"weber", "jean"}),
                                         ("Friends are Anil, Meera and Tom.", {"anil", "meera", "tom"}), ("Named their bakery Crumb.", {"crumb"}), ("Lives alone.", set())])
def test_the_names_in_a_line(text, found):
    assert kept_out.names_in([text]) == found


def test_tired_of_a_singer_and_still_driving_the_car():
    for t in ("Drives a red Swift.", "Has tickets for Taylor Swift on 12 March.", "Prefers not to hear about Taylor Swift."):
        memory.remember(t)
    assert "Drives a red Swift." in shown() and "tickets" not in shown()
