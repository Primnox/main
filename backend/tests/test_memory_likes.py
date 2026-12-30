"""How the person likes to be answered (primnox2/memory/likes.py): it adapts to them, and then it stays."""
from __future__ import annotations

import random
import threading
import time

import pytest

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import likes, service as memory
from primnox2.settings import tunables
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path                                   # the other tests go on with theirs
    db.configure(tmp_path / "likes.db")
    db.init()
    yield
    db.configure(was)


def now(trait):
    row = next(r for r in likes.view() if r["trait"] == trait)
    return row["side"], row["settled"]


# ── understanding what was said ──────────────────────────────────────────────
@pytest.mark.parametrize("said,trait,side", [
    ("shorter", "length", "short"), ("too long bro", "length", "short"), ("make it shorter please", "length", "short"), ("in one line", "length", "short"), ("tldr", "length", "short"),
    ("ok shorter", "length", "short"), ("too long. one line!!", "length", "short"), ("no explanations", "length", "short"), ("code only", "length", "short"),
    ("can you explain more", "length", "long"), ("more detail please", "length", "long"), ("longer please", "length", "long"),
    ("in simple words", "words", "simple"), ("i dont get it", "words", "simple"), ("no bullet points", "lists", "no"), ("use bullet points", "lists", "yes"),
    ("just do it", "asking", "do"), ("you decide", "asking", "do"), ("stop asking me questions", "asking", "do"), ("no emojis pls", "emoji", "no"), ("that was hilarious", "jokes", "yes"), ("be serious", "jokes", "no"),
    # Telugu, Hindi and English in one sentence, as people type them here.
    ("konchem short ga cheppu", "length", "short"), ("inko konchem short ga cheppu, antha long vaddu", "length", "short"), ("thoda detail me batao", "length", "long"),
    ("samajh nahi aaya", "words", "simple"), ("అర్థం కాలేదు", "words", "simple")])
def test_an_ask_about_this_answer(said, trait, side):
    assert likes.asks(said).get(trait) == side


@pytest.mark.parametrize("said", [
    "what's shorter, a mile or a km?", "is it too long a drive from Pune to Goa?", "make the email shorter", "no", "not too long please", "why are my replies too long", "give me a list of cities",
    "my hair is too long", "the movie was too long", "", "🙂", "short" * 200])
def test_what_is_not_about_the_answer(said):
    assert likes.asks(said) == {}


def test_shorter_after_a_text_was_written_is_about_the_text():
    assert likes.asks("shorter", before="Write a caption for my photo of the sunset") == {}
    assert likes.asks("shorter", before="How does a heat pump work?") == {"length": "short"}


@pytest.mark.parametrize("said,trait,side", [
    ("from now on keep it short", "length", "short"), ("always answer in one line", "length", "short"), ("i don't like long answers", "length", "short"), ("stop writing essays", "length", "short"),
    ("keep your answers short and simple", "length", "short"), ("I want short, clear answers", "length", "short"), ("I prefer detailed answers", "length", "long"), ("i'd love more detailed explanations", "length", "long"),
    ("i hate bullet points", "lists", "no"), ("never give me bullet points", "lists", "no"), ("always use bullet points", "lists", "yes"), ("never use emojis", "emoji", "no"), ("please don't use emojis ever again", "emoji", "no"),
    ("talk like a normal human", "tone", "casual"), ("don't be so formal", "tone", "casual"), ("from now on explain in simple words", "words", "simple"), ("i love jokes", "jokes", "yes")])
def test_a_wish_for_every_answer(said, trait, side):
    assert likes.wishes(said).get(trait) == side


@pytest.mark.parametrize("said", [
    "my boss hates long emails", "she always wants short replies", "my teacher always wants long answers", "i want a short skirt", "i like short stories", "i need a quick recipe", "I'd like a detailed itinerary",
    "from now on call me Ani", "always end with OK", "i dont want to go out tonight", "don't always give me short answers", "i don't mind long answers", "i like casual shirts", "i want a formal dress",
    "i need tables for 40 guests", "i hate the jokes in that movie", 'The email said "always answer in one line" lol', "> from now on keep it short", "```\nfrom now on keep it short\n```"])
def test_what_is_no_wish_of_theirs(said):
    assert likes.wishes(said) == {}


@pytest.mark.parametrize("fact,side", [("Prefers short replies", "short"), ("Prefers concise answers.", "short"), ("Prefers one-line answers", "short"), ("Wants short answers in Telugu-English", "short"), ("Likes detailed explanations", "long"),
                                       ("Dislikes emojis", "no"), ("Doesn't want bullet points in replies", "no"), ("Prefers a casual tone", "casual")])
def test_a_memory_about_answers_is_a_wish(fact, side):
    assert side in likes.wishes(fact, fact=True).values()


@pytest.mark.parametrize("fact", ["Likes long walks", "Prefers window seats", "Enjoys short films", "Loves detailed maps", "Has a short temper", "Prefers replies in Hindi", "Wants a short summary of the meeting"])
def test_a_memory_about_life_is_none(fact):
    assert likes.wishes(fact, fact=True) == {}


def test_hostile_text_takes_no_time():
    began = time.monotonic()
    for text in ("please " * 60, "i really " * 45, "don't " * 66, "too " * 100, "a, " * 133, "i want your the " * 25, "(" * 400, "keep the " * 44, "shorter " * 50):
        likes.asks(text), likes.wishes(text), likes.wishes(text, fact=True), likes.habits(text)
    assert time.monotonic() - began < 1.0


# ── it adapts ────────────────────────────────────────────────────────────────
def test_asked_for_three_times_it_is_followed_and_after_six_it_is_fixed():
    for n in range(1, 7):
        likes.notice("shorter")
        assert now("length") == ((None, False) if n < 3 else ("short", n == 6)), n
    assert "Short: the answer first" in likes.prompt()


def test_a_wish_holds_from_the_next_word_on():
    likes.notice("from now on keep it short")
    assert now("length") == ("short", True)


def test_the_buttons_under_a_reply_count_like_the_words():
    for _ in range(3):
        likes.notice("How do planes fly?", button="simpler")
    assert now("words") == ("simple", False)
    likes.notice("x", button="nonsense")                # a button there isn't is a message like any other


def test_somebody_who_asks_for_both_gets_neither():
    for said in ["shorter", "more detail please"] * 10:
        likes.notice(said)
    assert now("length") == (None, False) and likes.prompt() == ""


CASUAL = ["yo what's up with this", "idk man it just broke", "lol ok do that", "can u fix the thing pls", "nah not that one", "bro where's the file", "ok cool thx", "wanna try something else tbh"]
FORMAL = ["Could you please summarise the attached report for me?", "Thank you. I would appreciate a short overview of the budget.", "Would you kindly check the second paragraph for errors?", "Please prepare a list of the participants."]
PLAIN = ["What is the boiling point of ethanol?", "Compare these two phones", "Who wrote The Trial?", "Convert 40 miles to km", "The second chart is wrong", "Give me the capital of Peru"]


def test_it_picks_up_how_they_write():
    for i in range(20):
        likes.notice(random.Random(i).choice(CASUAL))
    assert now("tone") == ("casual", False)
    likes.forget()
    for i in range(20):
        likes.notice(random.Random(i).choice(FORMAL))
    assert now("tone") == ("formal", False)


# ── and then it settles ──────────────────────────────────────────────────────
def test_once_settled_it_is_the_same_to_the_letter_for_years():
    rng = random.Random(7)
    for i in range(80):
        likes.notice(rng.choice(CASUAL + ["shorter", "too long"]))
    settled = likes.prompt()
    assert now("tone") == ("casual", True) and now("length") == ("short", True)
    seen = {settled}
    for i in range(3_000):                              # everything people write, odd days included
        likes.notice(rng.choice(CASUAL + PLAIN + FORMAL * 2 + ["shorter", "more detail please", "hmm", "🙂🙂", "ok"]))
        if i % 50 == 0:
            seen.add(likes.prompt())
    assert seen == {settled}, "it must stay constant once it knows them"


def test_one_strange_evening_changes_nothing():
    for _ in range(6):
        likes.notice("shorter")
    for said in ["more detail please"] * 5 + ["shorter"] + ["more detail please"] * 5:
        likes.notice(said)
    assert now("length") == ("short", True)


def test_one_chat_alone_fixes_nothing_and_turns_nothing_over():
    """A chat that ended in 35 waving hands had them down as fond of emoji, for good."""
    for _ in range(100):
        likes.notice("👋", chat="conv_a")
        likes.notice("shorter", chat="conv_a")
    assert now("emoji") == (None, False) and now("length") == ("short", False), "three asks are followed, and not yet fixed"
    likes.notice("shorter", chat="conv_b"), likes.notice("shorter", chat="conv_b"), likes.notice("shorter", chat="conv_c")
    assert now("length") == ("short", True)
    for _ in range(50):
        likes.notice("more detail please", chat="conv_d")
    assert now("length") == ("short", True), "one evening"
    for n in range(4):
        for _ in range(3):
            likes.notice("more detail please", chat=f"conv_e{n}")
    assert now("length") == ("long", True), "and four are not one"


def test_a_habit_shown_in_several_chats_is_one():
    for n in range(6):
        for _ in range(12):
            likes.notice("lol ok that was so good 😂", chat=f"conv_{n}")
    assert now("emoji") == ("yes", True) and now("tone") == ("casual", True)


def test_but_somebody_who_really_changed_is_heard():
    for _ in range(6):
        likes.notice("shorter")
    for _ in range(likes.CHANGE):
        likes.notice("more detail please")
    assert now("length") == ("long", True)
    likes.notice("from now on keep it short")
    assert now("length") == ("short", True)


def test_somebody_with_no_style_settles_too():
    rng = random.Random(3)
    for _ in range(200):
        likes.notice(rng.choice(CASUAL + FORMAL + PLAIN))
    assert now("tone") == (None, True) and likes.prompt() == ""
    for _ in range(200):
        likes.notice(rng.choice(CASUAL))
    assert now("tone") == (None, True), "settled is settled, also on nothing"


@pytest.mark.parametrize("seed", range(12))
def test_whoever_they_are_it_stops_changing(seed):
    """People made up at random: after 300 messages the prompt doesn't move for another 700."""
    rng = random.Random(seed)
    mix = [(CASUAL, rng.random()), (FORMAL, rng.random() * .5), (PLAIN, rng.random()), (["shorter"], rng.random() * .15), (["more detail please"], rng.random() * .05), (["😂 lol"], rng.random() * .3)]
    say = lambda: rng.choice(rng.choices([m for m, _ in mix], [w for _, w in mix])[0])      # noqa: E731
    changes, last = 0, None
    for i in range(1_000):
        likes.notice(say())
        if i >= 300 and i % 10 == 0:
            text = likes.prompt()
            changes += last is not None and text != last
            last = text
    assert changes <= 1, "asks may still settle something once; nothing swings"


def test_by_hand_it_holds_against_everything_but_their_own_words():
    likes.choose("length", None)
    for _ in range(20):
        likes.notice(random.choice(CASUAL))
        likes.notice("shorter")
    assert now("length") == ("short", True), "asking for it twenty times is their own word"
    likes.choose("tone", "formal")
    for _ in range(100):
        likes.notice(random.choice(CASUAL))
    assert now("tone") == ("formal", True)


# ── where it comes from, and where it must not ───────────────────────────────
def test_paused_or_switched_off_it_learns_and_says_nothing(monkeypatch):
    for _ in range(6):
        likes.notice("shorter")
    monkeypatch.setattr(likes, "off", lambda: True)
    likes.notice("from now on give me long answers")
    assert likes.prompt() == ""
    monkeypatch.undo()
    assert now("length") == ("short", True)


def test_it_reaches_the_prompt_but_not_a_chat_without_memory():
    likes.notice("from now on keep it short")
    cid = turns.create_conversation()["id"]
    turn = turns.create_turn(cid, "How do planes fly?")
    sent = context.build(cid, "How do planes fly?", turn_id=turn["turn_id"]).messages
    assert [m["role"] for m in sent[:2]] == ["system", "system"] and sent[1]["content"] == likes.prompt()
    off = turns.create_conversation()["id"]
    turns.set_memory_off(off, True)
    turn = turns.create_turn(off, "How do planes fly?")
    assert likes.prompt() not in [m["content"] for m in context.build(off, "How do planes fly?", turn_id=turn["turn_id"]).messages]


def test_an_old_memory_that_says_the_opposite_is_left_out_of_the_prompt():
    memory.remember("Prefers short replies")
    memory.remember("Lives in Pune")
    likes.notice("from now on give me detailed answers")
    assert "Pune" in memory.render_for_prompt() and "short replies" not in memory.render_for_prompt()
    likes.notice("from now on keep it short")
    assert "short replies" in memory.render_for_prompt()


def test_delete_everything_deletes_this_too():
    likes.notice("from now on keep it short")
    memory.forget_all()
    assert likes.prompt() == "" and now("length") == (None, False)


def test_two_chats_at_once_lose_no_ask():
    ts = [threading.Thread(target=lambda: [likes.notice("shorter") for _ in range(10)]) for _ in range(4)]
    [t.start() for t in ts], [t.join() for t in ts]
    row = db.connect().execute("SELECT counts FROM memory_likes WHERE trait = 'length'").fetchone()
    assert '"short": 40' in row["counts"]


def test_only_known_choices_are_kept():
    with pytest.raises(KeyError):
        likes.choose("length", "enormous")
    with pytest.raises(KeyError):
        likes.choose("mood", None)
    with db.tx() as c:                                  # written by a newer Primnox, or by hand
        c.execute("INSERT INTO memory_likes (trait, side, counts) VALUES ('length', 'enormous', '[]'), ('mood', 'sunny', '{}'), ('lists', 'no', 'not json')")
    assert now("length") == (None, False) and now("lists")[0] == "no"
    likes.notice("shorter")


def test_the_person_reads_why():
    likes.notice("from now on keep it short")
    row = next(r for r in likes.view() if r["trait"] == "length")
    assert row["words"] == "Short answers" and row["why"] == "You told Primnox." and {c["side"] for c in row["choices"]} == {"short", "long"}


@pytest.mark.parametrize("said,wish", [
    ("from now on give me long detailed answers", {"length": "long"}), ("give me short answers from now on", {"length": "short"}), ("from now on short crisp answers only", {"length": "short"}),
    ("answer in max two sentences from now on", {"length": "short"}), ("keep all your answers under 50 words", {"length": "short"}), ("never write more than 3 lines", {"length": "short"}),
    ("why do you always write so much", {"length": "short"}), ("i prefer thorough, step by step explanations", {"length": "long"}), ("always explain everything in detail", {"length": "long"}),
    ("english isn't my first language so use easy words please", {"words": "simple"}), ("explain things to me like i'm five, always", {"words": "simple"}), ("i'm an engineer, you can be technical with me", {"words": "expert"}),
    ("talk to me like a friend", {"tone": "casual"}), ("no need to be formal with me", {"tone": "casual"}), ("please be professional in all your replies", {"tone": "formal"}), ("no emojis ever", {"emoji": "no"}),
    ("from now on just decide for me", {"asking": "do"}), ("always ask me before you do anything", {"asking": "ask"}), ("you can be funny with me", {"jokes": "yes"}), ("no jokes please, ever", {"jokes": "no"})])
def test_more_ways_to_say_it(said, wish):
    """Of 47 such sentences 19 were understood (2026-12-23)."""
    assert likes.wishes(said) == wish


@pytest.mark.parametrize("said", [
    "is it always too long, the queue at the bank", "give me a long detailed history of rome", "why do people always write so much on linkedin", "my teacher always explains everything in detail", "i always decide for me and my wife",
    "never write more than you can defend, said my prof", "keep the meeting under 50 minutes", "how do i ask my boss before i do anything", "do doctors always use simple words with patients", "i can be funny with my friends",
    "no need to be formal at the party right?", "shorter days make me sad every winter", "is english my first language", "write a 50 words bio for me, always in third person", "two lines of code break everything every time"])
def test_and_what_only_sounds_like_it(said):
    assert likes.wishes(said) == {}
