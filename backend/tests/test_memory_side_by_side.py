"""Two memories that can both be true, and one that takes the other's place (cognition/side_by_side.py).

The word rules were measured on "I drink coffee". Memories are kept as "Drinks coffee", "Has a daughter named Mira", "Friend
Anil works at Zoho", and there most words two of them share are the shape. Of these pairs 54 lost a fact that still held, a
daughter for one, whenever no model looked again (2026-12-24)."""
from __future__ import annotations

import time

import pytest

from primnox2.cognition import side_by_side, topics
from primnox2.ids import new_id
from primnox2.memory import folders, kept_out, service as memory
from primnox2.storage import db


@pytest.fixture(autouse=True)
def only_the_rules(monkeypatch):
    from primnox2.memory import agent
    monkeypatch.setattr(agent, "submit", lambda *a, **k: None)
    with db.tx() as c:
        for t in ("memories", "memory_actions", "memory_kept_out", "memory_verifications"):
            c.execute(f"DELETE FROM {t}")


def live():
    return [m["text"] for m in memory.live() if not m["superseded_by"]]


def pairs(text: str) -> "list[tuple[str, str]]":
    return [tuple(p.strip() for p in line.split(" | ")) for line in text.strip().splitlines()]


BOTH = pairs("""
Has a daughter named Asha. | Has a daughter named Mira.
Has a daughter named Asha. | Has a daughter named Mira now.
Has a friend named Anil in Pune. | Has a friend named Meera in Pune.
Has a friend named Anil. | Has a new friend named Meera.
Has a brother named Ravi. | Has a brother named Kiran.
Has a twin brother named Ravi. | Has a brother named Kiran.
Has a sister named Asha who lives in Delhi. | Has a sister named Mira who lives in Delhi.
Has a sister named Asha. | No longer talks to Asha.
Has a son named Leo. | Leo starts school in June.
Has a dog named Bruno. | Has a new dog named Simba.
Has a cat named Miso. | Has a cat named Mochi.
Has a cat named Ginger. | Doesn't like ginger.
Son Arjun is seven. | Son Kabir is four.
Friend Anil works at Zoho. | Friend Meera works at Zoho.
Friend Anil works at Zoho. | Stopped going to the gym with Anil.
Sister Asha lives in Pune. | Isn't on speaking terms with Asha.
Grandmother Leela lives in Kochi. | Grandmother Sushila lives in Pune.
Mother lives in Kochi. | Lives in Pune.
Mother's name is Leela. | Father's name is Ramesh.
Mother is a teacher. | Father is a doctor.
Wife Meera is a doctor. | Wife Meera is a runner.
Ex-girlfriend is named Riya. | Girlfriend is named Tara.
Best friend is named Anil. | Friend is named Meera.
Riya's favourite colour is blue. | Asha's favourite colour is green.
Riya is allergic to nuts. | Asha is allergic to milk.
Has a daughter named Ruby. | Drives a red Swift.
Has a daughter named Ruby. | Uses Python at work.
Friend Ruby lives in Pune. | Is learning Python.
Has a pet python named Kaa. | Writes Java at work.
Drives a red Swift. | Learns Python in the evenings.
Drives a red Swift. | Prefers not to hear about Taylor Swift.
Is from Java, Indonesia. | Uses Python at work.
Has a cat named Zed. | Uses VS Code.
Has a dog named Cursor. | Uses Vim.
Has a bike named Java. | Uses Rust.
Is in a band called Swift. | Uses Rust at work.
Boss is named Scala. | Uses Rust.
Is a book editor. | Uses VS Code.
Works as a film editor. | Uses Neovim.
Is a database administrator. | Uses Postgres for side projects.
Runs a tea shop in Kochi. | Drinks black coffee every morning.
Owns a coffee shop. | Prefers green tea.
Has a rabbit named Latte. | Drinks tea.
Wants a space theme for the wedding. | Prefers dark mode.
Does stand-up comedy on Fridays. | Team standup is at 9:30.
Wears an obsidian ring from grandmother. | Uses Notion for notes.
Plays the cello; struggles with high notes. | Uses Notion for notes.
Lives in Pune. | Owns a house in Goa.
Lives in Pune. | Rents out a flat in Kochi.
Owns a flat in Goa. | Owns a flat in Kochi.
Sold their flat in Nagpur in 2019. | Lives in Pune.
Lived in Berlin in 2019. | Lives in Berlin.
Works at Zoho as a designer. | Works at a bakery on Saturdays.
Works at Zoho as a designer. | Works for a charity on weekends.
Works at Zoho as a designer. | Doesn't like the canteen at Zoho.
Works at Zoho. | Doesn't work on Sundays.
Worked at Infosys until 2021. | Works at Zoho.
Was a nurse in Kochi. | Was a teacher in Kochi.
Is a father. | Is a football coach.
Likes tea. | Likes coffee.
Loves coffee. | Enjoys green tea in the evening.
Prefers tea in the morning. | Prefers coffee after lunch.
Drinks coffee every morning. | Doesn't drink coffee after six.
Likes Indian food. | Likes Italian food.
Likes Chicago pizza. | Likes New York pizza.
Likes walks with Meera. | Likes films with Meera.
Plays chess with Anil on Sundays. | Plays cricket with Anil on Sundays.
Plays chess with Anil since 2019. | Plays cricket with Anil since 2020.
Goes running with Anil. | Goes swimming with Anil.
Plays cricket with Ruby on Sundays. | Plays tennis with Ruby on Fridays.
Has a colleague named Ruby. | Uses Python at work.
Is learning the piano. | Is learning the guitar.
Is reading Dune. | Is reading Emma.
Is saving for a car. | Is saving for a house.
Is looking for a flat in Koti. | Is looking for a job in Koti.
Is afraid of dogs. | Is afraid of heights.
Is good at maths. | Is good at drawing.
Is allergic to peanuts. | Is allergic to cats.
Doesn't eat pork. | Doesn't eat beef.
Is vegetarian. | Doesn't eat pork.
Doesn't eat meat on Tuesdays. | Doesn't eat onions on Saturdays.
Doesn't like crowds. | Doesn't like phone calls.
Lives in Goa. | Doesn't like Goa.
Has a flat in Pune. | Doesn't have the key for the Pune flat.
Has a tattoo of a fox. | Has a tattoo of a wave.
Has a scar on the left hand. | Has a scar on the right knee.
Has an exam on 5 January. | Has an exam on 9 January.
Has a dentist appointment on 5 January at 10. | Has a doctor's appointment on 9 January at 10.
Has a meeting with Anil on Monday. | Has a meeting with Meera on Monday.
Exam results are on 10 January. | Exam fees are due on 12 January.
Is planning a trip to Goa with Meera. | Is planning a trip to Delhi with Meera.
Wants to visit Japan in spring. | Wants to visit Peru in spring.
Lent Anil a book. | Lent Meera a book.
Takes the bus on Mondays. | Takes the train on Fridays.
Takes the train to Mumbai every month to see Riya. | Takes the bus to work.
Uses Python for data work. | Uses Swift for iPhone apps.
Uses Postgres at work. | Uses SQLite for side projects.
A une fille nommée Asha. | A une fille nommée Mira.
Tiene un hijo llamado Leo. | Tiene un hijo llamado Max.
Hat eine Tochter namens Asha. | Hat eine Tochter namens Mira.
""")

ONE = pairs("""
Lives in Pune. | Lives in Berlin.
Lives in Pune. | Moved to Berlin.
Lives in Pune. | No longer lives in Pune.
Lives in Pune. | Lived in Pune until May 2026.
Works at Zoho. | Works at Freshworks.
Works at Zoho as a designer. | Worked at Zoho as a designer until June 2026.
Works at Zoho. | No longer works at Zoho.
No longer works at Zoho. | Works at Freshworks.
Has a girlfriend named Riya. | Has a girlfriend named Tara.
Has a girlfriend named Riya. | Has a wife named Riya.
Is engaged to Riya. | Is married to Riya.
Is single. | Is engaged to Meera.
Is single. | Has a girlfriend named Riya.
Is in a relationship with Riya. | Is single again.
Boss is named Anil. | Boss is named Priya.
Manager is Anil. | Boss is Priya.
Landlord is named Rao. | Landlord is named Iyer.
Daughter Asha is six. | Daughter Asha is seven.
Mother is 61 years old. | Mother is 62 years old.
Is 29 years old. | Is 30 years old.
Weighs 82 kg. | Weighs 78 kg.
Has two kids. | Has three kids.
Rent is 20,000 rupees. | Rent is 23,000 rupees.
Pays 20,000 rupees rent. | Pays 23,000 rupees rent.
Is in class 9. | Is in class 10.
Wakes up at six. | Wakes up at eight.
Wedding is on 14 February. | Wedding is on 21 March.
Flight is at 7:15 on 28 December. | Flight is at 9:40 on 30 December.
Exam is on 5 January. | Exam was moved to 12 January.
Standup is at 9:30. | Standup is at 10.
Uses Python. | Switched to Rust.
Prefers Python for scripts. | Prefers Go for scripts now.
Writes Ruby at work. | Writes Kotlin at work.
Favourite language is Swift. | Favourite language is Rust.
Uses VS Code. | Uses Zed.
Uses Notion for notes. | Uses Obsidian for notes.
Uses an iPhone 12. | Uses an iPhone 15.
Prefers light mode. | Prefers dark mode.
Prefers short answers. | Prefers long answers.
Drinks coffee every morning. | Switched to tea.
Drinks tea in the morning. | Drinks coffee in the morning.
Drinks coffee every morning. | Doesn't drink coffee anymore.
Likes ginger. | Doesn't like ginger anymore.
Eats meat twice a week. | Doesn't eat meat.
Is vegetarian. | Is no longer vegetarian.
Is on a keto diet. | Is on a vegan diet.
Smokes. | Has quit smoking.
Plays guitar. | No longer plays guitar.
Is learning the piano. | Has stopped learning the piano.
Is studying law at Pune University. | Is studying medicine at Pune University.
Goes to the gym on Mondays. | Goes to the gym on Tuesdays now.
Takes the bus to work. | Cycles to work.
""")


@pytest.mark.parametrize("before, then", BOTH)
def test_both_stay(before, then):
    memory.remember(before)
    memory.remember(then)
    assert set(live()) == {before, then}


@pytest.mark.parametrize("before, then", ONE)
def test_the_new_one_takes_its_place(before, then):
    memory.remember(before)
    memory.remember(then)
    assert live() == [then]


@pytest.mark.parametrize("new, old", [("Has a daughter named Mira.", "Has a daughter named Asha."), ("Friend Meera works at Zoho.", "Friend Anil works at Zoho."), ("Works at Freshworks.", "Friend Anil works at Zoho.")])
def test_nor_may_a_model_say_so(new, old):
    from primnox2.cognition import conflict
    assert side_by_side.somebody_else(new, old) and not conflict.may_replace(new, {"text": old, "topic": None})


def test_but_a_model_may_say_that_she_has_moved():
    assert not side_by_side.somebody_else("Father Ramesh died in December 2026.", "Father's 60th birthday is on 10 January.")
    assert side_by_side.somebody_else("Father Ramesh died in December 2026.", "Mother's birthday is on 10 January.")
    assert not side_by_side.somebody_else("Asha lives in Delhi.", "Sister Asha lives in Pune.")
    assert not side_by_side.somebody_else("Has a girlfriend named Tara.", "Has a girlfriend named Riya.")


@pytest.mark.parametrize("text, topic", [("Drives a red Swift.", None), ("Has a daughter named Ruby.", "language"), ("Likes Taylor Swift.", None), ("Wears a ruby ring.", None), ("Their car has rust.", None), ("Uses Swift.", "language"), ("Codes in Python.", "language"),
                                         ("Switched to Rust.", "language"), ("Python developer.", "language"), ("Uses C++ at work.", "language"), ("Is a sound editor.", None), ("Likes the notion of time.", None), ("Plays tennis with Ruby on Fridays.", None), ("Knows Ruby from school.", None), ("Loves Ruby.", "interest"), ("Moved to Java, Indonesia.", "residence"), ("Works with Ruby at Zoho.", None),
                                         ("Writes Python and Ruby.", "language"), ("Prefers Rust over Java.", "language"), ("Uses JavaScript and Python at work.", "language"), ("Is a database teacher.", None)])
def test_words_with_two_meanings(text, topic):
    assert topics.topic_of(text) == (None if "named" in text else topic)


# ── what had been put away before ────────────────────────────────────────────
def put_away(old: str, new: str, **more) -> "tuple[str, str]":
    a, b = new_id("mem"), new_id("mem")
    with db.tx() as c:
        for mid, text, by, supersedes, at in ((a, old, None, None, 1_000), (b, new, None, f'["{a}"]', 2_000)):
            c.execute("INSERT INTO memories (id,text,category,provenance,supersedes,topic,kind,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)", (mid, text, "fact", "explicit", supersedes, None, "fact", at, at))
        c.execute("UPDATE memories SET superseded_by = ? WHERE id = ?", (b, a))
    return a, b


def test_a_daughter_comes_back():
    put_away("Has a daughter named Asha.", "Has a daughter named Mira.")
    put_away("Is allergic to peanuts.", "Is allergic to cats.")
    put_away("Lives in Pune.", "Lives in Berlin.")
    put_away("Is learning the piano.", "Is learning the guitar.")
    assert "Has a daughter named Asha." not in live()
    assert {r["text"] for r in memory.bring_back()} == {"Has a daughter named Asha.", "Is allergic to peanuts."}
    assert {"Has a daughter named Asha.", "Has a daughter named Mira.", "Is allergic to peanuts."} <= set(live()) and "Lives in Pune." not in live()
    assert memory.bring_back() == [], "and only once"
    from primnox2.app import recently_organised
    assert "Brought back \u201cHas a daughter named Asha.\u201d, which \u201cHas a daughter named Mira.\u201d had replaced by mistake" in [a["text"] for a in recently_organised()["actions"]]
    kept = [a for a in folders.actions() if a["op"] == "keep"]
    assert len(kept) == 2 and folders.undo(kept[0]["id"]) and "Has a daughter named Asha." not in live(), "with an Undo"


def test_not_what_was_said_forgotten_or_judged():
    a, b = put_away("Has a friend named Anil.", "Has a friend named Meera.")
    folders.log("replace", actor="agent", memory_id=a, detail={"new_id": b, "old_text": "Has a friend named Anil."})
    put_away("Has a friend named Kiran.", "Has a friend named Tom.")
    kept_out.forgotten("Kiran")
    put_away("Has a dog named Bruno.", "Had a dog named Bruno, who died in May 2026.")
    put_away("Has a son named Leo.", "Has a son named Max.")
    memory.remember("Has a son named Leo.")
    assert memory.bring_back() == []


def test_topics_are_filed_again_after_the_words_have_changed():
    memory.remember("Has a daughter named Ruby.")
    with db.tx() as c:
        c.execute("UPDATE memories SET topic = 'language'")
    memory._refiled.clear()
    memory.remember("Uses Python at work.")
    assert set(live()) == {"Has a daughter named Ruby.", "Uses Python at work."}


def test_it_is_quick_with_ten_thousand():
    from primnox2.cognition import conflict
    rows = [{"id": str(n), "text": f"{'Likes Owns Uses Drives Has'.split()[n % 5]} {'old maps,an iPhone 12,two cats,a red Swift'.split(',')[n % 4]} number {n}.", "topic": None, "kind": "fact"} for n in range(10_000)]
    for text in ("Is 30 years old.", "Has a daughter named Mira."):
        conflict.resolve(text, rows, similarity=memory._similarity, duplicate_threshold=0.85)
        began = time.perf_counter()
        conflict.resolve(text, rows, similarity=memory._similarity, duplicate_threshold=0.85)
        assert time.perf_counter() - began < 0.5


def test_nothing_true_is_lost_in_a_whole_life():
    """Some 130 facts that can all be so at once, told in any order, with the encoder where it is there: by meaning "Doesn't
    eat beef" had retired "Doesn't eat pork"."""
    import random
    names = "Anil Sunita Farah Joel Meera Tomas Ruby Grace Will Rose Hope Jean Yusuf Chen Nadia Pavel".split()
    for seed in range(2):
        pick = random.Random(seed)
        life = ["Name is Arjun.", "Lives in Pune, flat 402.", "Works at Zoho as a designer.", "Is 29 years old.", "Is vegetarian.", "Has a wife named Kavya.", "Is allergic to penicillin.", "Is allergic to peanuts.", "Drives a red Swift.", "Mother is named Lakshmi.", "Father is named Ramesh.",
                "Rent is 20,000 rupees.", "Phone is a Pixel 7.", "Wakes up at six.", "Has a daughter named Diya.", "Has a daughter named Isha.", "Daughter Diya is seven.", "Daughter Isha is four.", "Has a dog named Bruno.", "Has a dog named Simba.", "Uses Python for data work.",
                "Uses Swift for iPhone apps.", "Speaks Telugu.", "Speaks Hindi.", "Doesn't eat pork.", "Doesn't eat beef.", "Owns a house in Goa.", "Volunteers at a library on Saturdays.", "Is afraid of heights.", "Is afraid of dogs.", "Has an exam on 5 January.", "Has a dentist appointment on 7 January at 10."]
        for n, who in enumerate(names):
            kin = ("friend", "cousin", "colleague", "neighbour")[n % 4]
            life += [f"Has a {kin} named {who}.", f"{kin.capitalize()} {who} lives in {pick.choice(['Pune', 'Goa', 'Delhi'])}.", f"{who}'s birthday is on {pick.randint(1, 28)} March.", f"Plays {('chess', 'cricket', 'tennis')[n % 3]} with {who} on Sundays."]
        life += [f"{do} {what}." for what in ("old maps", "jazz records", "green tea", "trail running", "steel pens", "board games") for do in ("Likes", "Collects")]
        pick.shuffle(life)
        with db.tx() as c:
            c.execute("DELETE FROM memories")
        for fact in life:
            memory.remember(fact)
        assert set(live()) == set(life), set(life) - set(live())
