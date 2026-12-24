"""The lessons for Primnox's own brain (scripts/brain/lessons): asked as the app asks, right, and not the exam."""
from __future__ import annotations

import json
import random
import re
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

BRAIN = Path(__file__).resolve().parents[2] / "scripts" / "brain"
sys.path.insert(0, str(BRAIN))

from lessons import make, pools, scene, style  # noqa: E402
from primnox2.chat import turns  # noqa: E402
from primnox2.memory import lately, service as memory  # noqa: E402
from primnox2.storage import db  # noqa: E402
from test_memory_lately import fresh  # noqa: E402,F401 - a fixture

EXAM = json.loads((BRAIN / "exam" / "reads.json").read_text(encoding="utf-8"))
WORDS = re.compile(r"[^\W_]+")


@pytest.fixture(scope="module")
def lessons(tmp_path_factory):
    before = db._db_path
    db.configure(tmp_path_factory.mktemp("lessons") / "empty.db")
    db.init()
    yield [x for seed in range(1200) for x in make.lesson(seed)[0]]
    db.configure(before)                        # the tests after this one have theirs


def _words(text: str) -> "list[str]":
    return WORDS.findall(text.lower())


def test_nothing_of_the_exam_is_in_the_lessons():
    """Six words in a row that stand in a chat of the exam, but for what everybody says ("i don't know what to do")."""
    of = lambda text, k=6: {tuple(w[i:i + k]) for w in [_words(text)] for i in range(len(w) - k + 1)}      # noqa: E731
    exam = set().union(*(of(t) for c in EXAM for t in c["said"]))
    common = of("i don't know what to do i don't know how to tell my parents what do i write back")
    ways = [(s.name, w if isinstance(w, str) else w[0]) for s in scene.SCENES for w in s.say]
    assert [(name, w) for name, w in ways if (of(w) & exam) - common] == []


def test_nobody_of_the_exam_is_in_the_lessons():
    """Nor of the examples in our own instructions: "Riya" is the girlfriend there."""
    people = {n.lower() for n in [*pools.WOMEN, *pools.MEN, *pools.EITHER, *pools.PETS]}
    there = {w for c in EXAM for t in [*c["known"], *c["said"], *(c.get("notes") or [])] for w in _words(t)}
    assert people & there == set()
    assert people & {"tom", "divya", "anil", "miso", "priya", "bruno", "riya"} == set()


def test_they_are_asked_as_the_app_asks(fresh, monkeypatch):  # noqa: F811
    """The question of a lesson is the one memory/lately.py sends: built by the same functions, and compared here whole."""
    for fact in ("Has a dog named Biscuit.", "Wears glasses."):
        memory.remember(fact)
    cid = turns.create_conversation()["id"]
    turns.complete(turns.create_turn(cid, "biscuit died yesterday. i can't sleep")["turn_id"], "I'm so sorry.")
    asked = []
    lately.read(cid, call=lambda messages, schema, **kw: asked.append(messages) or SimpleNamespace(data={"notes": []}, error=None))
    rows, _ = lately._said(cid, 0)
    facts = {f"m{i + 1}": m for i, m in enumerate(lately._facts(rows).values())}
    assert asked[0] == lately.first_look(rows, {}, facts, False)


def test_every_answer_can_be_used(lessons):
    reads, checks = [x for x in lessons if x["job"] == "read"], [x for x in lessons if x["job"] == "check"]
    assert len(reads) > 900 and len(checks) > 700
    for x in reads:
        question, answer = x["messages"][1]["content"], json.loads(x["messages"][2]["content"])
        assert list(answer) == ["notes", "over", "changed", "safety"] and len(answer["notes"]) <= 3
        ids = set(re.findall(r"(?m)^([mn]\d+) ", question))
        chat = " ".join(question.split("The chat, last written in on ")[1].split())
        for n in answer["notes"]:
            assert set(n) == {"replaces", "text", "when", "tender"} and n["replaces"] in ids | {None}
            assert 8 <= len(n["text"]) <= 200 and "{" not in n["text"] and n["text"][0].isupper() | n["text"][0].isdigit(), n
            assert n["when"] is None or date.fromisoformat(n["when"])
        for c in answer["changed"]:
            assert c["facts"] and set(c["facts"]) <= ids and " ".join(c["said"].split()) in chat, c
        assert set(answer["over"]) <= ids
    for x in checks:
        lines = re.findall(r"(?m)^([a-f])\. ", x["messages"][1]["content"].split("Written down:\n")[1])
        assert [v["line"] for v in json.loads(x["messages"][2]["content"])["lines"]] == lines


def test_there_is_enough_of_nothing(lessons):
    """Half of the art is to write nothing down."""
    reads = [json.loads(x["messages"][2]["content"]) for x in lessons if x["job"] == "read"]
    nothing = sum(not (a["notes"] or a["over"] or a["changed"] or a["safety"]) for a in reads)
    assert 0.25 < nothing / len(reads) < 0.5
    checks = [v["right"] for x in lessons if x["job"] == "check" for v in json.loads(x["messages"][2]["content"])["lines"]]
    assert 0.4 < sum(checks) / len(checks) < 0.75


def test_the_same_life_comes_out_of_the_same_number(lessons):
    assert make.lesson(17) == make.lesson(17)


@pytest.mark.parametrize("today, night", [(date(2026, 12, 24), False), (date(2027, 2, 27), False), (date(2028, 2, 28), False), (date(2027, 6, 30), True)])
def test_a_day_is_never_said_wrong(today, night):
    """What is said for a day, read again by hand: the weekday and the number of days are its own."""
    r = random.Random(1)
    for n in range(0, 40):
        for _ in range(40):
            words, d = pools.coming(today, n, r, night).lower(), date.fromordinal(today.toordinal() + n)
            if m := re.search(r"\bin (\d+) days\b", words):
                assert int(m[1]) == n
            for i, name in enumerate(pools.DAYS):
                if name.lower() in words or re.search(rf"\b{name[:3].lower()}\b", words):
                    assert d.weekday() == i, (words, d)
            if m := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)\b", words):
                assert int(m[1]) == d.day
            if words.startswith("tomorrow"):
                assert n == (0 if night else 1)


def test_names_and_days_survive_the_typing():
    r = random.Random(4)
    for _ in range(400):
        assert re.findall(r"\{\w+\}", style.template("the {pet} {P} ran away {when} and somebody brought {him} back", "sad", r)) == ["{pet}", "{P}", "{when}", "{him}"]


def test_a_right_answer_is_kept_by_the_app(lessons):
    """And if the checks of memory/grounded.py begin to refuse what is right, it shows here: 257 of 5,950 once were."""
    left_out = [why for seed in range(3000, 4500) if (why := make.lesson(seed)[1]) and "would refuse" in why]
    assert len(left_out) <= 8, left_out


def test_the_clock_of_the_exam():
    assert datetime(2026, 12, 24).strftime("%a") == "Thu" and len(EXAM) == len({c["name"] for c in EXAM}) == 138
