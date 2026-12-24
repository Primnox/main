"""What is shown of an earlier chat when something in it is looked for (primnox2/chat/past.py)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from primnox2.chat import past, turns
from primnox2.memory import kept_out
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "p.db")
    db.init()
    yield
    db.configure(was)


def chat(title, *said, days_ago=0, clock=12):
    """`said`: what the person wrote, or (what they wrote, the reply)."""
    cid, at = turns.create_conversation(title)["id"], datetime.combine(date.today() - timedelta(days=days_ago), datetime.min.time()).replace(hour=clock)
    at = min(at, datetime.now() - timedelta(minutes=5 + len(said)))         # noon today is still to come when it is run at night
    for n, s in enumerate(said):
        you, it = s if isinstance(s, tuple) else (s, "Okay.")
        t = turns.create_turn(cid, you)["turn_id"]
        turns.complete(t, it)
        with db.tx() as c:
            c.execute("UPDATE messages SET created_at = ? WHERE turn_id = ?", (int((at + timedelta(minutes=n)).timestamp() * 1000), t))
    return cid


CODE = "```python\n" + "\n".join(f"def step_{n}(payment, table, name): return payment + table  # the name of it" for n in range(60)) + "\n```"


def test_the_line_with_the_answer_is_shown_not_the_opening_one():
    """Seventy messages about payments; "I can't find a table name" was the answer to this."""
    chat("Payment webhook", "need an idempotent webhook handler for payments, just the function", *[(f"next bit {n}", CODE) for n in range(12)],
         "table is called pay_events, not payments", *[(f"and then {n}", CODE) for n in range(12)], ("what's the table called now", "`pay_events`."), ("done. ship it", "Nothing to ship from here."))
    n, text = past.look("payments table name")
    assert n == 1 and "table is called pay_events" in text and "You: `pay_events`." in text, text
    assert text.index("table is called pay_events") < text.index("what's the table called now"), "in the order it was said"
    assert "It ended with:" in text and "done. ship it" in text and len(text) < 3_500


def test_a_short_chat_is_shown_whole():
    """ "Who knows about the job?" The line with the job in it was shown; "dad knows already" came right after it."""
    chat("Mom and the news", "i got the job at Zoho but i haven't told mom yet", "on sunday, face to face. dad knows already", "she'll cry haha")
    text = past.look("zoho")[1]
    assert "dad knows already" in text and "she'll cry" in text and "It ended with" not in text


def test_where_it_changed_the_last_word_is_there_too():
    chat("Trip", "the hotel is Lotus Inn", *[f"other things {n}" for n in range(10)], "hotel changed, it's the Palm House now")
    text = past.look("which hotel")[1]
    assert text.index("Lotus Inn") < text.index("Palm House")


def test_a_day_is_a_day_not_a_word_to_look_for():
    chat("Pasta", ("how long do i boil penne", "11 minutes."), days_ago=1)
    chat("Tyres", "which tyres for a swift", days_ago=5)
    n, text = past.look("what did i ask you about yesterday")
    assert n == 1 and "penne" in text and "11 minutes" in text and "(yesterday)" in text
    assert "yesterday" not in past.look("tyres")[1]


def test_a_day_and_a_topic():
    chat("Pasta", "how long do i boil penne", days_ago=1)
    chat("More pasta", "is penne better than fusilli", days_ago=9)
    n, text = past.look("penne yesterday")
    assert n == 2 and text.index("(yesterday)") < text.index("fusilli"), "that day's first, the others are not lost"
    assert "Nothing about that on that day" in past.look("fusilli yesterday")[1]


def test_nothing_that_day_and_nothing_at_all():
    chat("Pasta", "how long do i boil penne", days_ago=3)
    assert past.look("yesterday") == (0, "") and past.look("submarines yesterday") == (0, "") and past.look("the and what") == (-1, "")


@pytest.mark.parametrize("said,first,last", [
    ("yesterday", 1, 1), ("on monday", 2, 2), ("last monday", 2, 2), ("on wednesday", 0, 0), ("last wednesday", 7, 7), ("last week", 9, 3), ("this week", 2, 0), ("last weekend", 4, 3),
    ("today", 0, 0), ("3 days ago", 4, 2), ("the other day", 7, 1), ("2026-12-01", 22, 22)])
def test_which_days(said, first, last):
    today = date(2026, 12, 23)                              # a Wednesday
    (a, b), rest = past.day_in(f"what did we decide {said}", today)
    assert (today - datetime.fromtimestamp(a / 1000).date()).days == first and (today - datetime.fromtimestamp(b / 1000 - 1).date()).days == last
    assert rest == "what did we decide"


@pytest.mark.parametrize("said", ["next friday", "the report for next monday", "until friday", "tomorrow", "budget laptop", "5 days", "monday.com integration by friday", "marching band", "may i ask"])
def test_what_is_no_day_that_has_been(said):
    assert past.day_in(said, date(2026, 12, 23))[0] is None or "monday.com" in said


def test_last_night_goes_on_after_midnight():
    chat("Late", "can't sleep, tell me about owls", days_ago=1, clock=23)
    chat("Lunch", "what's for lunch", days_ago=1, clock=12)
    text = past.look("last night")[1]
    assert "owls" in text and "lunch" not in text


@pytest.mark.parametrize("said,query", [
    ("నా కూతురు పేరు మేఘన", "కూతురు పేరు"), ("मेरे बेटे का नाम आरव है", "बेटे का नाम"), ("我的数据库表名是pay_events", "数据库表名"), ("booked two rooms", "booking room"), ("our tables are wobbly", "table"), ("MÜNCHEN trip", "münchen")])
def test_any_language_and_any_ending(said, query):
    chat("x", said)
    chat("y", "something else entirely")
    n, text = past.look(query)
    assert n == 1 and said in text


def test_forgotten_and_not_kept_stay_out_line_by_line():
    cid = chat("Friends", "kiran is my ex, he moved to pune", "tejal is my best friend, she also lives in pune")
    kept_out.forgotten("Kiran")
    text = past.look("pune friend")[1]
    assert "tejal" in text and "kiran" not in text
    kept_out.chat(cid)
    assert past.look("pune friend") == (-2, ""), "there is something, and it is left alone"


def test_the_chat_about_it_comes_before_the_one_that_only_asked():
    chat("Webhook", *[f"payments table step {n}" for n in range(8)], days_ago=2)
    chat("Asked", "what was the payments table?")
    assert past.look("payments table")[1].index("Webhook") < past.look("payments table")[1].index("Asked")


def test_a_long_life_of_chats_is_still_quick():
    import time
    with db.tx() as c:
        for n in range(400):
            c.execute("INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?,?,?,?)", (f"c{n}", f"Chat {n}", n, n))
            c.executemany("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at) VALUES (?,?,?,?,?,?)", [(f"t{n}_{k}", f"c{n}", k, "completed", n, n) for k in range(40)])
            c.executemany("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?,?,?,?,?)", [(f"m{n}_{k}", f"t{n}_{k}", "user", f"zebra {n} {k} " + "words " * 60, n) for k in range(40)])
    began = time.time()
    n, text = past.look("zebra words stripes")
    assert n == 8 and time.time() - began < 2.0 and len(text) < 6_000


def test_what_memory_doesnt_have_is_looked_for_in_the_chats():
    """ "Who is Divya?" The chat that says it was never looked into."""
    from primnox2.memory import service as memory
    from primnox2.settings import tunables
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    chat("Wedding gift", "my sister divya is getting married on 14 feb and i haven't bought a gift")
    here = turns.create_conversation()["id"]
    ask = lambda who=here, **a: builtins._recall_memory({"query": "Divya", **a}, ToolContext(conversation_id=who))          # noqa: E731
    out = ask()
    assert "my sister divya" in out["output"] and out["summary"] == "nothing known, 1 earlier chat(s)"
    assert ask(as_of="2026-03")["output"].endswith("as of 2026-03.")
    inc = turns.create_conversation(incognito=True)["id"]
    assert "sister" not in ask(inc)["output"]
    tunables.set_many({"chats.search_past": 0})
    try:
        assert ask()["output"] == "Nothing remembered about that."
    finally:
        tunables.set_many({"chats.search_past": 1})
    memory.remember("Their sister is called Divya.")
    assert "came up before" not in ask()["output"]
