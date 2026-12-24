"""What of memory a Code session gets to see (memory/at_work.py).

Those go out without the Privacy Mirror, and their prompt held all of it: "fix the bug in f()" sent a break-up, an allergy, a
weight and "evenings are hard" along, as they were written (2026-12-24)."""
from __future__ import annotations

import json
import time

import pytest

from primnox2.chat import turns
from primnox2.coding import sessions
from primnox2.context import service as context
from primnox2.memory import at_work, kept_out, lately, service as memory
from primnox2.storage import db

WORK = """Prefers TypeScript over JavaScript|Uses pnpm, not npm|Uses Neovim as an editor|Writes Python and Ruby|Prefers tabs over spaces|Uses Windows 11 on a laptop with an RTX 3050|Wants commit messages in English|Prefers short answers
Likes examples before explanations|Wants to be asked before anything is deleted|Doesn't want emojis in answers|Is a backend developer|Is learning Rust|Is working on project Atlas|Works on a budgeting app called Paisa|Prefers dark mode|Uses Postgres at work
Prefers British spelling|Writes tests first|Uses GitHub, not GitLab|Runs a home server with Ubuntu|Uses Obsidian for notes|Never pushes without asking|Prefers functional components in React|Uses a MacBook Pro|Is a full-stack developer|Prefers single quotes in code
Wants code comments in simple English|Is a UX designer|Builds Chrome extensions|Uses Cursor as an editor|Prefers pytest over unittest|Hosts everything on Vercel|Prefers the Inter font family in the apps they build""".replace("\n", "|").split("|")
LIFE = """Was with Riya; they broke up in December 2026|Is allergic to penicillin|Has a daughter named Asha|Weighs 92 kg|Lives in Hyderabad|Works at Zoho as a designer|Earns 18 lakh a year|Father Ramesh died in May 2026|Is married to Meera|Sister Priya is a React developer
Has a python named Monty|Takes metformin 500 mg twice a day|Is vegetarian|Goes to therapy on Tuesdays|Daughter Ruby learns Python at school|Has a dog named Bruno|Owes Anil 20,000 rupees|Birthday is on 4 March|Friend Kiran works at GitHub|Prays every morning
Met his wife on a dating app|Is 29 years old|Has diabetes|Drives a red Swift|Was laid off from Infosys in May 2026|Ex-girlfriend Riya wrote the backend|Collects shells|Loves mac and cheese|Works as a server at a restaurant|Likes long walks|Lives with roommate Dev
Name is Arjun Rao|Phone number is 98480 22338|Has an interview at Google on Thursday|Loves Taylor Swift|Drinks coffee every morning|Hates Mondays|Is a civil engineer|Mother's surgery is in January|Does not want their father mentioned|Is still single""".replace("\n", "|").split("|")


@pytest.mark.parametrize("fact", WORK)
def test_how_they_work_is_known_there(fact):
    assert at_work.bears_on_work(fact)


@pytest.mark.parametrize("fact", LIFE)
def test_their_life_is_not(fact):
    assert not at_work.bears_on_work(fact)


@pytest.mark.parametrize("said, facts", [
    ("put Asha's birthday on the page", {"Has a daughter named Asha"}), ("add my wife's name to the footer", {"Is married to Meera", "Met his wife on a dating app"}), ("make a bmi chart with my weight", {"Weighs 92 kg"}),
    ("what's my name?", {"Name is Arjun Rao"}), ("add me as author in package.json", {"Name is Arjun Rao"}), ("dev's birthday is on friday, make a card in html", {"Lives with roommate Dev"}),
    ("should i take ibuprofen or paracetamol", {"Has diabetes", "Is allergic to penicillin", "Takes metformin 500 mg twice a day"}), ("write a meal planner app for me", {"Has diabetes", "Is allergic to penicillin", "Takes metformin 500 mg twice a day"})])
def test_but_what_their_own_message_is_about(said, facts):
    assert at_work.bears_on_message(LIFE, said) - {"Is vegetarian"} == facts


@pytest.mark.parametrize("said", ["fix the bug in f()", "my app crashes on start", "swift build fails", "start the dev server", "the python script hangs", "delete my old branch", "set a cookie on login", "the snackbar covers the menu", "looks broken on tablets", "ok", "run the tests", ""])
def test_and_not_for_a_word_they_type_all_day(said):
    assert at_work.bears_on_message(LIFE, said) == set()


@pytest.fixture
def life(tmp_path):
    with db.tx() as c:
        for table in ("memories", "memory_lately", "memory_kept_out"):
            c.execute(f"DELETE FROM {table}")
    for fact in ("Is allergic to penicillin", "Was with Riya; they broke up in December 2026", "Has a daughter named Asha", "Weighs 92 kg", "Prefers TypeScript over JavaScript"):
        memory.remember(fact)
    now, other = int(time.time() * 1000), turns.create_conversation("A bad evening")["id"]
    with db.tx() as c:
        c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES (?,?,?,?,?,?,?)", ("l1", other, "Evenings are hard since Riya left.", None, 1, now, now + 10**9))
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")
    yield sessions.create(str(tmp_path))["id"]
    with db.tx() as c:
        for table in ("memories", "memory_lately", "memory_kept_out"):
            c.execute(f"DELETE FROM {table}")


def sent(conversation_id, text):
    turn = turns.create_turn(conversation_id, text)["turn_id"]
    return "\n".join(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]) for m in context.build(conversation_id, text, turn_id=turn).messages)


PRIVATE = ("penicillin", "Riya", "Asha", "92 kg", "Evenings are hard")


def test_a_code_session_sends_none_of_their_life(life):
    for text in ("fix the bug in f()", "hey", "go on"):
        prompt = sent(life, text)
        assert not [w for w in PRIVATE if w in prompt] and "TypeScript" in prompt and at_work.MORE in prompt


def test_a_chat_knows_it_all_as_ever(life):
    prompt = sent(turns.create_conversation("Talk")["id"], "what should i do this evening?")
    assert all(w in prompt for w in PRIVATE) and at_work.MORE not in prompt


def test_nothing_is_hinted_at_where_there_is_no_more(life):
    with db.tx() as c:
        c.execute("DELETE FROM memories WHERE text NOT LIKE '%TypeScript%'")
    assert at_work.MORE not in sent(life, "fix the bug in f()")


def test_who_is_never_to_be_mentioned_is_not_there_either(life):
    kept_out.heard("never mention riya again")
    assert "Riya" not in sent(life, "write the readme")


def test_the_rest_can_be_looked_up_there(life):
    from primnox2.tools import runtime
    for mode in ("ask", "plan"):
        sessions.set_mode(life, mode)
        assert "recall_memory" in runtime.system_prompt(conversation_id=life, user_text="what is my daughter called?")


def test_a_chat_with_news_is_read_after_a_start_whatever_came_after_it(life, tmp_path, monkeypatch):
    """The four newest unread chats are looked at. Code sessions and chats with memory off are never read, and were counted."""
    asked = []
    monkeypatch.setattr(lately, "soon", lambda cid, incognito=False: asked.append(cid))
    news = turns.create_conversation("News")["id"]
    turns.complete(turns.create_turn(news, "my interview at infosys is on thursday, so nervous")["turn_id"], "Good luck!")
    for n in range(5):
        (folder := tmp_path / f"p{n}").mkdir()
        code, off = sessions.create(str(folder))["id"], turns.create_conversation(f"Off {n}")["id"]
        turns.set_memory_off(off, True)
        for cid in (code, off):
            turns.complete(turns.create_turn(cid, "go on")["turn_id"], "Done.")
    lately.catch_up()
    assert news in asked and len(asked) <= lately.LOOK_BACK_CHATS
