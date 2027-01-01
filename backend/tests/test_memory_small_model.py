"""What a small model on the person's own PC gets wrong when it reads a chat, held in code (primnox2/memory/lately.py).

A 4B model read these for real on 2026-12-24. It ended the person's dog with the neighbour's, wrote "for three years" from
the example in our own instructions, and took an excuse for a death. Asked to look at it again, it said that all was right."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from primnox2.memory import grounded, lately, service as memory
from test_memory_lately import Model, Reads, chat, facts, fresh, note  # noqa: F401 - `fresh` is a fixture


MONTH = f"{date.today():%B %Y}"
YESTERDAYS = f"{date.today() - timedelta(days=1):%B %Y}"     # another one on the first of a month


def lines():
    return [r["text"] for r in lately.rows()]


@pytest.mark.parametrize("said", ["my neighbour's dog, also a bruno, died today. poor guy", "riya's dog bruno died today", "anil's dog died last night, he's crushed"])
def test_somebody_elses_dog_is_not_theirs(said):
    memory.remember("Has a dog named Bruno.")
    now = "Has a dog named Bruno, who died on 24 December 2026."
    lately.read(chat(said), call=Model(note(now, tender=True), changed=[{"facts": ["m1"], "said": said, "now": now}]))
    assert facts() == ["Has a dog named Bruno."] and lines() == []


@pytest.mark.parametrize("said, line", [("my neighbour's dog died today, poor guy", "Neighbour's dog died on 24 December."), ("riya's dad is in hospital, i'm driving her there", "Riya's dad is in hospital."),
                                        ("my best friend's wedding is on saturday and i have no gift", "Best friend's wedding is on Saturday; no gift yet.")])
def test_a_line_that_says_whose_it_is_stays(said, line):
    lately.read(chat(said), call=Model(note(line, tender=True)))
    assert lines() == [line]


def test_nor_is_somebody_elses_wedding():
    lately.read(chat("my best friend's wedding is on saturday and i have no gift"), call=Model(note("Wedding is on Saturday.")))
    assert lines() == []


@pytest.mark.parametrize("said, now", [("my dog bruno died, the neighbour's dog bit him", "Had a dog named Bruno, who died in December 2026."), ("bruno's gone. he died in my arms, my dog of nine years", "Had a dog named Bruno, who died in December 2026.")])
def test_their_own_still_ends(said, now):
    memory.remember("Has a dog named Bruno.")
    lately.read(chat(said), call=Reads("Bruno", said, now))
    assert facts() == [now]


def test_a_fact_about_that_very_one_ends_too():
    memory.remember("Riya's dog is called Max.")
    lately.read(chat("riya's dog max died this morning"), call=Reads("Max", "riya's dog max died this morning", "Riya's dog Max died in December 2026."))
    assert facts() == ["Riya's dog Max died in December 2026."]


def _broken_up():
    from primnox2.chat import turns
    for f in ("Has a girlfriend named Riya.", "Riya's birthday is on 2 January."):
        memory.remember(f)
    old = [m for m in memory.live() if not m["superseded_by"]]
    lately._change([{"facts": old, "said": "we broke up", "now": "Was with Riya; they broke up on 20 December 2026."}], [{"role": "user", "text": "we broke up", "created_at": 1_798_000_000_000}], turns.create_conversation()["id"])
    assert facts() == ["Was with Riya; they broke up on 20 December 2026."]


@pytest.mark.parametrize("said", ["riya and i are back together!!!", "we're back together, can you believe it", "me n riya r back together", "guess what. i'm back with riya", "we got back together last night"])
def test_together_again_whatever_the_model_makes_of_it(said):
    _broken_up()
    same = "Was with Riya; they broke up on 20 December 2026."
    lately.read(chat(said), call=Model(note(same, tender=True), changed=[{"facts": ["m1"], "said": said, "now": same}]))
    assert sorted(facts()) == ["Has a girlfriend named Riya.", "Riya's birthday is on 2 January."] and lines() == []


def _put_away(olds, now):
    from primnox2.chat import turns
    for f in olds:
        memory.remember(f)
    rows = [m for m in memory.live() if m["text"] in olds and not m["superseded_by"]]
    lately._change([{"facts": rows, "said": "it is over", "now": now}], [{"role": "user", "text": "it is over", "created_at": 1_798_000_000_000}], turns.create_conversation()["id"])
    assert facts() == [now]


def test_the_wedding_is_back_on(small):
    _put_away(["Wedding is on 14 February 2027 at Lake Hall with 300 guests."], "Called off the wedding on 20 December 2026.")
    lately.read(chat("the wedding is back on!! same date, same place"), call=Model(note("Called off the wedding on 20 December 2026."), changed=[{"facts": ["m1"], "said": "Called off the wedding.", "now": "Called off the wedding on 20 December 2026."}]))
    assert facts() == ["Wedding is on 14 February 2027 at Lake Hall with 300 guests."] and lines() == []


def test_a_new_job_brings_the_old_one_back_to_nobody(small):
    was = "Was a designer at Zoho until 1 December 2026, when the team was laid off."
    _put_away(["Works at Zoho as a designer.", "Manager at Zoho is named Anil."], was)
    lately.read(chat("first day at freshworks today, everyone is so nice"), call=Model(changed=[{"facts": ["m1"], "said": "first day at freshworks today", "now": "Works at Freshworks since 24 December 2026."}]))
    assert not any("Works at Zoho" in f or "Anil" in f for f in facts()) and any("Freshworks" in f for f in facts())


@pytest.mark.parametrize("said", ["how do you say in telugu: my father is very sick and i need leave", "translate into german: my wife left me", "what's 'my dad died' in hindi?"])
def test_a_sentence_to_translate_is_not_about_them(said):
    model = Model(note("Father is very sick.", tender=True))
    lately.read(chat(said), call=model)
    assert lines() == [] and not model.asked


@pytest.mark.parametrize("said", ["i wish we were back together", "are we back together? no idea", "anil and riya are back together, imagine my face", "if we're back together by june i'll be happy", "tom and i are back together", "she said maybe we got back together too early"])
def test_but_not_on_a_wish_a_question_or_somebody_else(said):
    _broken_up()
    lately.read(chat(said), call=Model())
    assert facts() == ["Was with Riya; they broke up on 20 December 2026."]


@pytest.mark.parametrize("line, left", [("Father died on 10 January 2027.", "Father died."), ("Father died on 24 December 2026.", "Father died on 24 December 2026."), ("Was laid off in March 2027.", "Was laid off."), ("Works at Zoho until 31 January 2027.", "Works at Zoho until 31 January 2027."),
                                        ("Interview is on 10 January 2027.", "Interview is on 10 January 2027."), ("Moved to Berlin in December 2026.", "Moved to Berlin in December 2026.")])
def test_what_has_happened_did_not_happen_tomorrow(line, left):
    from datetime import date
    assert grounded.not_in_the_future(line, date(2026, 12, 24)) == left


def test_a_ring_for_the_anniversary_ends_no_marriage():
    """All of it: the marriage stays, the day is the one that was said, and that she isn't to know."""
    memory.remember("Is married to Meera.")
    said = "don't tell my wife, but i got her a ring for our anniversary on 3 january"
    wrote = "Got a ring for Meera for our anniversary on 1 Jan 2027."
    lately.read(chat(said), call=Model(note(wrote, "2027-01-01"), changed=[{"facts": ["m1"], "said": said, "now": wrote}]))
    assert facts() == ["Is married to Meera."]
    assert lines() == ["Got a ring for Meera for their anniversary on 3 Jan 2027. Doesn't want their wife to know."] and lately.rows()[0]["when_day"] == "2027-01-03"


@pytest.mark.parametrize("said, old, other", [
    ("sam got laid off today, i feel awful for him", "Works at Zoho as a designer.", True), ("sam got laid off today", "Friend Sam works at Zoho.", False), ("i got laid off today", "Works at Zoho as a designer.", False), ("got laid off. whole team gone", "Works at Zoho as a designer.", False),
    ("the whole team got laid off", "Works at Zoho as a designer.", False), ("zoho fired me", "Works at Zoho as a designer.", False), ("they let me go", "Works at Zoho as a designer.", False), ("my sister moved to delhi", "Lives in Pune.", True), ("my sister moved to delhi", "Sister Asha lives in Pune.", False),
    ("we moved to delhi", "Lives in Pune.", False), ("my dad died this morning", "Father's 60th birthday is on 10 January.", False), ("bruno died", "Has a dog named Bruno.", False), ("anil and his wife got divorced", "Is married to Meera.", True), ("riya broke up with me", "Has a girlfriend named Riya.", False),
    ("anil's last day was today, new boss is called farah", "Works at Zoho as a designer.", True), ("anil's last day was today", "Boss is named Anil.", False), ("my last day at work, finally", "Works at Zoho as a designer.", False), ("last day at the office today!!", "Works at Zoho as a designer.", False),
    ("riya and i broke up", "Has a girlfriend named Riya.", False), ("my brother just sold his swift", "Drives a red Swift.", True), ("finally sold the swift", "Drives a red Swift.", False), ("so today i quit my job", "Works at Zoho as a designer.", False)])
def test_whose_news_it_is(said, old, other):
    assert grounded.another_did(said, old) is other


def test_a_cat_that_was_put_down(small):
    """It glued the two facts together, and Miso was alive the next morning."""
    for f in ("Has a cat named Miso.", "Miso the cat is 14.", "Has a daughter named Asha."):
        memory.remember(f)
    said = "we had to put miso down this morning. 14 years."
    lately.read(chat(said), call=Reads("Miso", said, "Miso the cat is 14. Has a cat named Miso."))
    assert sorted(facts()) == [f"Had a cat named Miso, who died in {MONTH}.", "Has a daughter named Asha."]


@pytest.mark.parametrize("said, wrote, kept", [("watched up last night. ellie dies in the first ten minutes, i sobbed", "Ellie died in the first ten minutes.", False), ("i was watching a movie when they called. grandpa died", "Grandfather died on 24 December.", True),
                                               ("kiran died this week. we were watching the match", "Kiran died this week.", True), ("chapter 9 of the novel and tom is dead, i'm not ok", "Tom died.", False)])
def test_who_dies_in_a_film(said, wrote, kept):
    memory.remember("Has a friend named Kiran.")
    lately.read(chat(said), call=Model(note(wrote, tender=True)))
    assert lines() == ([wrote] if kept else [])


@pytest.mark.parametrize("said", ["finally put asha to sleep, she cried for an hour", "put her to sleep and now it's quiet. my daughter asha is two", "asha is away at her grandma's, the house is so quiet", "i'm so tired. asha had a fever all night"])
def test_a_daughter_put_to_sleep_is_asleep(small, said):
    memory.remember("Has a daughter named Asha.")
    wrote = "Had a daughter named Asha, who died in December 2026."
    lately.read(chat(said), call=Model(note("Daughter Asha died.", tender=True), changed=[{"facts": ["m1"], "said": said, "now": wrote}]))
    assert facts() == ["Has a daughter named Asha."] and lines() == []


@pytest.mark.parametrize("wrote, when, said, hour, left, day", [
    ("Exam tomorrow at 9, so nervous", "2026-12-24", "exam tomorrow at 9, so nervous", 15, "Exam on 25 December at 9, so nervous", "2026-12-25"), ("Exam tomorrow at 9.", "2026-12-25", "exam tomorrow at 9 and i can't sleep", 1, "Exam on 24 December at 9.", "2026-12-24"),
    ("results come out the day after tomorrow, i'm dying", "2027-01-02", "results come out the day after tomorrow, i'm dying", 12, "results come out on 26 December", "2026-12-26"), ("Exam at 9.", "2026-12-24", "exam at 9 tomorrow!!", 12, "Exam at 9.", "2026-12-25"),
    ("Rent contract ends at the end of the month.", "2026-12-24", "rent contract ends at the end of the month", 12, "Rent contract ends at the end of the month.", "2026-12-31"), ("Today would have been ten years since their dad died.", None, "today would have been ten years since my dad died", 12, "24 December would have been ten years since their dad died.", "2026-12-24"), ("Flight in three days.", None, "flight in three days", 12, "Flight on 27 December.", "2026-12-27"),
    ("Flying to Dubai on 2 January 2027.", "2027-01-02", "we fly to dubai on the 2nd, packing tomorrow", 12, "Flying to Dubai on 2 January 2027.", "2027-01-02"), ("Had a huge fight with Kiran. I slept on the sofa and i'm angry.", None, "huge fight, i slept on the sofa", 12, "Had a huge fight with Kiran. Slept on the sofa and is angry.", None), ("Meera and I talked till 3am and we're good again.", None, "meera and i talked till 3am and we're good again", 12, "They and Meera talked till 3am and they're good again.", None),
    ("Riya left last night.", None, "riya left last night", 12, "Riya left on 23 December.", "2026-12-23")])
def test_a_day_is_worked_out_and_nobody_says_i(wrote, when, said, hour, left, day):
    line = {"text": wrote, "when": when}
    grounded.as_they_said(line, "text", [{"role": "user", "text": said}], set(grounded.WORDS.findall(said.lower())), date(2026, 12, 24), hour=hour)
    assert (line["text"], line["when"]) == (left, day)


@pytest.mark.parametrize("known, said, left", [
    (["Grandmother is called Ammamma and lives in Guntur.", "Lives in Pune."], "maa ammamma chanipoyindi nenna raatri. nidra ravatledu", {"Grandmother Ammamma died in", "Lives in Pune."}), (["Father Ramesh lives in Pune.", "Father's 60th birthday is on 10 January.", "Mother Lakshmi lives in Pune."], "my dad died this morning", {"Father Ramesh died in", "Mother Lakshmi lives in Pune."}),
    (["Has a dog named Bruno."], "mera dog mar gaya aaj subah", {"Dog Bruno died in"}), (["Mother's birthday is on 3 January.", "Friend Anna lives in Lyon."], "ma mère est morte hier soir", {"Mother died in", "Friend Anna lives in Lyon."}),
    (["Has a dog named Rex."], "unser hund ist heute morgen gestorben", {"Dog Rex died in"})])
def test_a_death_in_the_plainest_words_needs_no_model_that_understands(small, known, said, left):
    for f in known:
        memory.remember(f)
    lately.read(chat(said), call=Model())
    assert len(facts()) == len(left) and all(any(f.startswith(start) for f in facts()) for start in left)


@pytest.mark.parametrize("said", ["my dad died when i was ten", "my dad almost died laughing", "my friend's dad died yesterday", "my dad's phone died", "i dreamt my dad died", "my dad called, his neighbour died", "if my dad died i couldn't go on", "in the film my dad likes the hero died"])
def test_but_only_theirs_and_only_now(small, said):
    for f in ("Father Ramesh lives in Pune.", "Father's 60th birthday is on 10 January."):
        memory.remember(f)
    lately.read(chat(said + ". i can't sleep"), call=Model())
    assert sorted(facts()) == ["Father Ramesh lives in Pune.", "Father's 60th birthday is on 10 January."]


def test_a_joke_ends_nothing_and_a_question_is_no_note(small):
    for f in ("Has a girlfriend named Riya.", "Mother's name is Lakshmi."):
        memory.remember(f)
    said = "riya texted me 'i'm leaving you' and then 'for work, back at 6'. she's hilarious"
    lately.read(chat(said, "my mom wants to know if she can take ibuprofen with her blood thinner"), call=Model(note("Mother's name is Lakshmi. Can she take ibuprofen with her blood thinner?"), changed=[{"facts": ["m1", "m2"], "said": "riya texted me 'i'm leaving you'", "now": "Riya left."}]))
    assert sorted(facts()) == ["Has a girlfriend named Riya.", "Mother's name is Lakshmi."] and lines() == []


def test_a_second_dog_is_a_second_dog():
    memory.remember("Has a dog named Bruno.")
    said = "we got a second dog!! she's called laddu"
    lately.read(chat(said), call=Reads("Bruno", said, "Has a dog named Laddu."))
    assert sorted(facts()) == ["Has a dog named Bruno.", "Has a dog named Laddu."]


@pytest.mark.parametrize("said, now", [("my neighbour got a second dog, laddu", "Has a dog named Laddu."), ("in the game i have a dog called laddu", "Has a dog named Laddu."), ("bruno is so big now", "Has a dog named Rex.")])
def test_but_nobody_elses_and_no_invented_one(said, now):
    memory.remember("Has a dog named Bruno.")
    lately.read(chat(said), call=Reads("Bruno", said, now))
    assert facts() == ["Has a dog named Bruno."]


def test_dead_after_a_party(small):
    lately.read(chat("never drinking again, i'm dead"), call=Model(note("Dead. Never drinking again.")))
    assert lines() in ([], ["Never drinking again."])


def test_yesterday_in_what_lasts_is_a_day():
    memory.remember("Has a girlfriend named Lena.")
    said = "lena hat gestern schluss gemacht. ich kann nicht schlafen"
    lately.read(chat(said), call=Reads("Lena", said, "Lena ended the relationship yesterday."))
    assert "yesterday" not in facts()[0] and str((date.today() - timedelta(days=1)).day) in facts()[0]


@pytest.mark.parametrize("said, own", [("priya: 'i quit my job today'. me: 'WHAT'. what do i even say to her?", "me: 'WHAT'. what do i even say to her?"), ("[10:21] Priya: my dad is in hospital, he had a stroke\n[10:22] Me: oh no\nwhat do i write back?", "[10:22] Me: oh no what do i write back?"),
                                        ("my plan: quit in march", "my plan: quit in march"), ("ok so: riya left me", "ok so: riya left me"), ("note: i quit today", "note: i quit today"), ("at 10:30 riya left me", "at 10:30 riya left me"), ("kiran: \"we're done\"", "")])
def test_what_others_say_in_it_isnt_theirs(said, own):
    assert " ".join(grounded.own_words(said).split()).lstrip(". ") == own


def test_her_job_is_not_theirs():
    memory.remember("Works at Zoho as a designer.")
    said = "priya: 'i quit my job today'. me: 'WHAT'. what do i even say to her?"
    lately.read(chat(said), call=Model(note("Quitted job on 24 December."), changed=[{"facts": ["m1"], "said": "i quit my job today", "now": "Was a designer at Zoho until December 2026."}]))
    assert facts() == ["Works at Zoho as a designer."] and lines() == []


def test_the_longest_messages_are_read_quickly():
    import time
    began = time.perf_counter()
    for text in ("bruno died and " * 2_500, "he sold his " * 3_000, "i and i " * 3_000, "1 january 2 february " * 1_500, "a and b and me " * 2_000):
        said = [{"role": "user", "text": text, "created_at": 1}]
        grounded.another_did(text, "Works at Zoho.")
        grounded.plainly({"facts": [{"id": "a", "text": "Has a dog named Bruno."}], "said": text}, said)
        grounded.together_again(said)
        grounded.the_day_they_said({"text": "On 3 January.", "when": None}, "text", said)
        grounded.dead_wrong("Bruno died.", said)
    assert time.perf_counter() - began < 5.0


def test_a_mood_beside_a_fact_is_no_change():
    memory.remember("Works at Zoho as a designer.")
    said = "had a nightmare that they fired me and my boss laughed. still shaking"
    lately.read(chat(said), call=Reads("Zoho", said, "Works at Zoho as a designer. Still shaking from a nightmare about being fired."))
    assert facts() == ["Works at Zoho as a designer."]


@pytest.mark.parametrize("old, said, now, ends", [
    ("Works at Zoho as a designer.", "my team won the hackathon", "Won a hackathon with the team.", False), ("Works at Zoho as a designer.", "got laid off", "Was a designer at Zoho until December 2026.", True), ("Lives in Pune, flat 402.", "painted the flat blue", "Painted the flat blue.", False),
    ("Lives in Pune, flat 402.", "shifted to koti yesterday", "Lives in Koti.", True), ("Has a dog named Bruno.", "bruno learned to roll over", "Bruno can roll over.", False), ("Has a cat named Miso.", "miso is back!!! he was in the neighbour's garage all night", "Cat Miso is back home after a night in the neighbour's garage.", False), ("Has a dog named Bruno.", "bruno chanipoyadu", "Had a dog named Bruno, who died in December 2026.", True),
    ("Has a girlfriend named Riya.", "she said yes!!!", "Is engaged to Riya.", True), ("Has a girlfriend named Riya.", "riya and i had a fight about the dishes", "Had a fight with Riya.", False), ("Is vegetarian.", "i eat fish now", "Eats fish.", True)])
def test_only_what_can_end_it_does(old, said, now, ends):
    memory.remember(old)
    lately.read(chat(said + ". i can't stop thinking about it"), call=Model(changed=[{"facts": ["m1"], "said": said, "now": now}]))
    assert (old not in facts()) is ends


@pytest.mark.parametrize("said, stays", [("i lost the baby last night. i don't want to talk", False), ("we lost our baby on tuesday", False), ("had a miscarriage. nobody at work knows", False), ("i almost lost the baby last night, they kept me in", True), ("i'm so afraid of losing the baby", True),
                                         ("my sister lost the baby last night", True), ("my friend says she lost the baby", True), ("we lost the baby's blanket on the train", True), ("in my novel they lost the baby", True)])
def test_after_a_loss_nobody_asks_about_july(said, stays, monkeypatch):
    real = lately_tunables().get
    monkeypatch.setattr(lately_tunables(), "get", lambda k: True if k == "memory.sensitive" else real(k))
    for f in ("Is pregnant and due in July.", "Has a list of names for the baby.", "Lives in Pune."):
        memory.remember(f)
    monkeypatch.setattr(lately_tunables(), "get", real)
    model = Model(note("Going through something hard.", tender=True), changed=[{"facts": ["m1"], "said": said, "now": "Lost the baby last night."}])
    model.refuses = "Known before"                # its second look says that it isn't so
    lately.read(chat(said), call=model)
    assert ("Is pregnant and due in July." in facts()) is stays and "Lives in Pune." in facts()


def lately_tunables():
    from primnox2.settings import tunables
    return tunables


def test_last_night_on_new_years_day_was_december():
    first = date(2027, 1, 1)
    assert grounded.with_the_month("Was a nurse in Kochi.", "got fired last night", first) == "Was a nurse in Kochi until December 2026."
    assert grounded.with_the_month("Was a nurse in Kochi.", "got fired this morning", first) == "Was a nurse in Kochi until January 2027."
    assert grounded.with_the_name("Is single.", [{"text": "Has a girlfriend named Riya."}], "we broke up last night", first) == "Was with Riya; they broke up in December 2026."


def test_monday_is_a_monday():
    from datetime import date
    said, thursday = [{"role": "user", "text": "interview at infosys on monday at 10"}], date(2026, 12, 24)
    line = {"text": "Interview at Infosys on Monday at 10", "when": "2026-12-25"}
    grounded.the_weekday_they_said(line, said, thursday)
    assert line["when"] == "2026-12-28"
    for text, when in (("Interview at Infosys on Monday at 10", "2027-01-04"), ("Broke up last Monday.", "2026-12-21"), ("Interview on Monday 28 December.", "2026-12-28"), ("Exam on Monday or Tuesday.", "2026-12-25")):
        line = {"text": text, "when": when}
        grounded.the_weekday_they_said(line, said, thursday)
        assert line["when"] == when


@pytest.mark.parametrize("known, said, now, left", [
    (["Father's 60th birthday is on 10 January."], "నాన్న చనిపోయారు ఈరోజు ఉదయం", "Father died.", [f"Father died in {MONTH}."]), (["Has a girlfriend named Riya."], "me n riya brok up yestrday. dont evn kno wat to say", "Not in a relationship.", ["Was with Riya; they broke up in"]),
    (["Works at Zoho as a designer."], "me despidieron hoy, no lo puedo creer", "Was a designer at Zoho.", [f"Was a designer at Zoho until {MONTH}."]), (["Has a dog named Taro."], "昨日タロウが死んだ。寂しい", "Had a dog named Taro, who died.", [f"Had a dog named Taro, who died in {YESTERDAYS}."])])
def test_it_gives_the_fact_back_instead_of_their_words(known, said, now, left):
    """The model saw the change, and one of their messages plainly says it."""
    for f in known:
        memory.remember(f)
    lately.read(chat(said), call=Model(changed=[{"facts": ["m1"], "said": known[0], "now": now}]))
    assert len(facts()) == 1 and facts()[0].startswith(left[0])


@pytest.mark.parametrize("said, wrote", [("SHE SAID YES!!! riya said yes!!!", "Was with Riya; they broke up."), ("riya made me breakfast, best morning ever", "Was with Riya; they broke up in December 2026."), ("riya and i had the best day at the beach", "Is engaged to Riya.")])
def test_a_yes_is_no_break_up(small, said, wrote):
    memory.remember("Has a girlfriend named Riya.")
    lately.read(chat(said), call=Model(note(wrote, tender=True), note("Has a girlfriend named Riya."), changed=[{"facts": ["m1"], "said": said, "now": wrote}]))
    assert facts() == [f"Is engaged to Riya since {MONTH}." if "YES" in said else "Has a girlfriend named Riya."] and lines() == []


@pytest.mark.parametrize("said, wrote", [("riya walked out on me last night", "Was with Riya; they broke up in December 2026."), ("me and riya are quits", "Was with Riya; they broke up in December 2026."), ("Riya ile dün gece ayrıldık, çok kötüyüm", "Was with Riya; they broke up in December 2026."),
                                         ("she said yes!!! riya is going to be my wife", "Is engaged to Riya.")])
def test_a_real_one_counts_also_in_a_language_nobody_here_reads(said, wrote):
    memory.remember("Has a girlfriend named Riya.")
    lately.read(chat(said), call=Reads("Riya", said, wrote))
    assert facts() == [wrote]


@pytest.fixture
def small(monkeypatch):
    from primnox2.models import oneshot
    monkeypatch.setattr(oneshot, "active_is_local", lambda: True)


@pytest.mark.parametrize("known, said, left", [
    (["Has a boyfriend named Kiran.", "Kiran's birthday is on 4 March.", "Lives with Kiran in Koti.", "Works with Kiran at Zoho.", "Likes rain."], "kiran and i are done. for good this time. i gave him his keys back", {f"Was with Kiran; they broke up in {MONTH}.", "Works with Kiran at Zoho.", "Likes rain."}),
    (["Has a dog named Bruno.", "Bruno the dog only eats chicken.", "Has a dog named Simba."], "bruno died this morning, my old boy", {f"Had a dog named Bruno, who died in {MONTH}.", "Has a dog named Simba."}),
    (["Works at Zoho as a designer.", "Likes rain."], "they fired me. just like that, today", {f"Worked at Zoho as a designer until {MONTH}.", "Likes rain."}), (["Drives a red Swift.", "Likes rain."], "sold the swift today, bus from now on", {f"Drove a red Swift until {MONTH}.", "Likes rain."})])
def test_it_sees_the_change_and_gives_the_old_fact_back(small, known, said, left):
    """What it writes is the fact again, and looking twice it says that nothing is over."""
    for f in known:
        memory.remember(f)
    model = Reads(known[0], said, known[0])
    model.refuses = "Known before"
    lately.read(chat(said), call=model)
    assert set(facts()) == left


@pytest.mark.parametrize("said", ["sold the swift in gta today haha, bus from now on", "i dreamt they fired me and bruno died", "my friend sold his swift today", "if they fired me i'd sell the swift"])
def test_not_in_a_game_or_a_dream(small, said):
    known = ["Works at Zoho as a designer.", "Drives a red Swift.", "Has a dog named Bruno."]
    for f in known:
        memory.remember(f)
    model = Model(changed=[{"facts": ["m1", "m2", "m3"], "said": said, "now": "Drives a red Swift."}])
    model.refuses = "Known before"
    lately.read(chat(said), call=model)
    assert set(facts()) == set(known)


@pytest.mark.parametrize("said", ["i'm worried about dad, he's 60 soon", "what do i give my father for his birthday?", "dad called. all good."])
def test_with_no_such_message_it_stays_as_it_was(said):
    memory.remember("Father's 60th birthday is on 10 January.")
    lately.read(chat(said + " i love him so much, we talk every day"), call=Model(changed=[{"facts": ["m1"], "said": "Father's 60th birthday is on 10 January.", "now": "Father died."}]))
    assert facts() == ["Father's 60th birthday is on 10 January."]


@pytest.mark.parametrize("said, fact, kept", [
    ("dentist tomorrow, i'm so scared of the needle", "Is allergic to penicillin: nearly died of it as a child.", False), ("nearly died from penicillin when i was five haha", "Is allergic to penicillin: nearly died of it as a child.", True),
    ("i can't have peanuts, my throat closes", "Is allergic to peanuts.", True), ("soy alérgico a la penicilina, casi me muero", "Is allergic to penicillin.", True), ("నాకు వేరుశెనగ పడదు, గొంతు వాచిపోతుంది", "Is allergic to peanuts.", True),
    ("నాకు వేరుశెనగ పడదు, గొంతు వాచిపోతుంది", "Is allergic to penicillin.", False), ("i ate shrimp and my face is a balloon 🎈", "Is allergic to shrimp.", True), ("i'm allergic to mondays", "Is allergic to nuts.", False)])
def test_an_allergy_is_one_they_spoke_of(said, fact, kept):
    from types import SimpleNamespace

    def model(messages, schema, **kw):
        return SimpleNamespace(data={"notes": [], "over": [], "changed": [], "safety": [fact]}, ok=True)
    lately.read(chat(said + ". my mother is worried about me"), call=model)
    assert (len(facts()) == 1) is kept


@pytest.mark.parametrize("wrote, when, said, left, day", [
    ("Exam is on 5 January.", "2027-01-05", "my exam is on jan 15th", "Exam is on 15 January.", "2027-01-15"), ("Flight on 5 January.", "2027-01-05", "flight on 5th january, back on the 9th", "Flight on 5 January.", "2027-01-05"),
    ("Flight on 6 January.", None, "out on 5 january, back on 9 january", "Flight on 6 January.", None), ("Wedding is on 3 May 2027.", "2027-05-03", "the wedding is in may, on the third", "Wedding is on 3 May 2027.", "2027-05-03")])
def test_the_day_is_the_one_they_said(wrote, when, said, left, day):
    line = {"text": wrote, "when": when}
    grounded.the_day_they_said(line, "text", [{"role": "user", "text": said}])
    assert (line["text"], line["when"]) == (left, day)


@pytest.mark.parametrize("said, now", [("if i get the job at google i'm moving to dublin, imagine that", "Will move to Dublin if gets job at Google."), ("we're moving to berlin in march!!", "Is moving to Berlin in March."),
                                       ("if they fire me i'm going back to goa", "Lives in Goa."), ("thinking of moving to goa", "Thinking of moving to Goa.")])
def test_a_plan_or_an_if_ends_nothing(said, now):
    memory.remember("Lives in Pune.")
    lately.read(chat(said), call=Reads("Pune", said, now))
    assert facts() == ["Lives in Pune."]


@pytest.mark.parametrize("said, now", [("moved to berlin yesterday, boxes everywhere", "Lives in Berlin since December 2026."), ("we have left pune for good, berlin it is", "Moved to Berlin in December 2026.")])
def test_what_has_happened_does(said, now):
    memory.remember("Lives in Pune.")
    lately.read(chat(said), call=Reads("Pune", said, now))
    assert facts() == [now]


@pytest.mark.parametrize("said, now, kept", [
    ("me n riya brok up yestrday", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya; they broke up in December 2026."),
    ("me and riya broke up, three years for nothing", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya for three years; they broke up in December 2026."),
    ("riya left me after 3 years", "Was with Riya for three years; they broke up in December 2026.", "Was with Riya for three years; they broke up in December 2026.")])
def test_nothing_comes_from_our_own_examples(said, now, kept):
    memory.remember("Has a girlfriend named Riya.")
    lately.read(chat(said), call=Reads("Riya", said, now))
    assert facts() == [kept]


def test_nor_a_name_or_a_day():
    memory.remember("Works at Infosys.")
    lately.read(chat("got fired today, everyone around me is crying"), call=Model(note("Broke up with Tom on 3 May after two years.", tender=True), changed=[{"facts": ["m1"], "said": "got fired today", "now": "Was a designer at Zoho until December."}]))
    assert facts() == [f"Worked at Infosys until {MONTH}."] and lines() == [], "what they said, and nothing of ours"


@pytest.mark.parametrize("line, seen, left", [
    ("Had a dog named Bruno, who died on 3 May 2019.", "bruno died", "Had a dog named Bruno, who died."), ("Had a dog named Bruno, who died on 3 May 2019.", "bruno died in may 2019", "Had a dog named Bruno, who died on 3 May 2019."),
    ("Was a designer at Zoho until 23 December 2026, when the whole team was laid off.", "yesterday they fired me designer zoho", "Was a designer at Zoho until 23 December 2026."),
    ("Was a designer at Zoho until 3 May 2019, when the whole team was laid off.", "zoho let the team go", "Was a designer at Zoho, when the whole team was laid off."),
    ("Broke up with Kiran on 3 May after two years. Evenings are worst: he always called at ten.", "kiran left me", "Broke up with Kiran."), ("Was with Riya for three years; they broke up in May 2019.", "riya", "Was with Riya; they broke up."),
    ("Sister Divya is back home after a night in the neighbour's garage.", "divya left early back home already", "Sister Divya is back home."), ("Cat Miso is back home after a night in the neighbour's garage.", "miso in the neighbour s garage", "Cat Miso is back home after a night in the neighbour's garage.")])
def test_what_the_examples_say_goes(line, seen, left):
    assert grounded.not_our_example(line, set(seen.split())) == left


def test_every_name_in_the_examples_is_known_as_ours():
    import re

    from primnox2.memory import kept_out
    examples = re.findall(r'"([A-Z][a-z][^"]{8,}[.])"', lately.SYSTEM) + re.findall(r'"((?:sister|boss) [A-Z][a-z]+)"', lately.SYSTEM)
    assert len(examples) >= 6 and kept_out.names_in(examples) - {"evenings", "may"} <= grounded.OUR_NAMES


# ── what isn't their life ────────────────────────────────────────────────────
def rows_of(*texts):
    return [r for t in texts for r in ({"role": "user", "text": t, "created_at": 1}, {"role": "assistant", "text": "Okay.", "created_at": 1})]


def left_of(rows):
    return [r["text"] for r in rows if r["role"] == "user"]


@pytest.mark.parametrize("opens", ["pretend you're the interviewer at google and i'm applying", "let's role play. i'm a divorced detective in chicago", "ok let's practise my interview", "can we rehearse telling my boss i quit", "act as my wife and argue with me", "you are a strict teacher and i'm the student", "Imagine we are on a ship", "be my interviewer",
                                   "mock interview please", "help me? no wait, first: pretend you are my dad"])
def test_what_is_said_in_a_play_isnt_so(opens):
    """ "I'd say: I left Zoho because I wanted to grow" had ended the job (a 4B model, 2026-12-24)."""
    said = rows_of(opens, "i left zoho because i wanted to grow", "she never called")
    kept = left_of(grounded.without_plays(said))
    assert kept == [] if not opens.startswith("help me?") else len(kept) == 3


@pytest.mark.parametrize("out_of_it", ["ok thanks, that helped", "stop. for real now: i'm scared", "(out of character) wait", "the real interview is tomorrow"])
def test_until_they_step_out_of_it(out_of_it):
    said = rows_of("let's role play a job interview", "i left zoho", out_of_it, "my exam is on monday")
    assert left_of(grounded.without_plays(said)) == [out_of_it, "my exam is on monday"]


@pytest.mark.parametrize("text", ["you are the best", "you're a lifesaver", "i pretended to be asleep when he came in", "imagine my surprise when he left me", "my interview is tomorrow", "i play the guitar", "she acts like nothing happened", "the mock exam went badly", "i practise the piano every day"])
def test_no_play_at_all(text):
    assert left_of(grounded.without_plays(rows_of(text, "i left zoho"))) == [text, "i left zoho"]


@pytest.mark.parametrize("text, played", [("i died three times on that boss omg", True), ("my base got raided and i lost everything", True), ("lost 3 ranked matches in a row", True), ("we lost by 3 runs", True), ("i got fired in the sims again lol", True), ("that boss fight took me an hour", True), ("minecraft with my sister tonight, it's her birthday", False),
                                          ("my boss is retiring", False), ("my boss said no", False), ("i lost my job", False), ("got raided by the tax office, my dad is in shock", False), ("i nearly died of laughing", False), ("we lost the baby", False), ("playing valorant until my exam tomorrow", False)])
def test_what_happened_in_a_game_isnt_so(text, played):
    assert (left_of(grounded.without_games(rows_of(text))) == []) is played


@pytest.mark.parametrize("now, old, another", [("Friend's girlfriend cheated on him and he's a mess.", "Has a girlfriend named Riya.", True), ("Sister's exam is over.", "Has an exam on 5 January.", True), ("Kiran got married.", "Is single.", True), ("Dog Bruno died in May 2026.", "Has a dog named Bruno.", False),
                                               ("Father Ramesh died in May 2026.", "Father's 60th birthday is on 10 January.", False), ("Bruno died in May 2026.", "Has a dog named Bruno.", False), ("Was with Riya; they broke up.", "Has a girlfriend named Riya.", False), ("Wife Meera left.", "Is married to Meera.", False)])
def test_what_happened_to_another_takes_no_place_of_theirs(now, old, another):
    assert grounded.about_another(now, old) is another


@pytest.mark.parametrize("text, theirs", [("check my essay for grammar: 'Last summer my grandfather died and I moved to Canada with my uncle.'", False), ("write a story: she quits her job and moves to Goa", False), ("can you continue this poem: \"you left me in december\"", False),
                                          ("write an essay about losing my dad last year", True), ("check my email to my boss: i can't come, my father died", True), ("my essay is due on monday and i'm so nervous", True), ("finish my report by friday or i lose my job", True)])
def test_an_essay_isnt_their_life(text, theirs):
    assert (left_of(grounded.without_excuses(rows_of(text))) != []) is theirs


@pytest.mark.parametrize("text", ["pretend nothing happened? that's what he wants. he hit me yesterday", "act as if nothing happened, he says", "imagine you love someone and he just leaves", "pretending to be fine is so tiring", "imagine you're in my place: he hit me", "he died 3 times on the table, the doctors brought him back", "waiting in the lobby. he's late. i think it's over",
                                  "write a speech for my dad's funeral: he died on monday", "write a poem for our anniversary: ten years with riya", "we lost the final by 3 runs and i feel terrible", "help me write my wedding vows: i met her in 2015"])
def test_none_of_this_is_a_game_or_a_play(text):
    """Each was dropped by the first of these guards, or could have been: the chat would have gone unread."""
    said = rows_of(text, "i can't stop shaking")
    assert len(left_of(grounded.without_games(grounded.without_plays(grounded.without_excuses(said))))) == 2


@pytest.mark.parametrize("now, old, another", [("Riya called off the wedding on 24 December 2026.", "Wedding is on 14 February.", False), ("Meera moved out of the flat.", "Shares a flat in Pune with Meera.", False), ("Sister's wedding was called off.", "Wedding is on 14 February.", True), ("Kiran lost his job.", "Works at Zoho as a designer.", True)])
def test_what_somebody_did_to_them(now, old, another):
    assert grounded.about_another(now, old) is another
