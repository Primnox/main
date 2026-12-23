"""The same sentence with more to it is one memory (memory/service.py _goes_on)."""
from __future__ import annotations

import pytest

from primnox2.memory import service as memory
from primnox2.storage import db


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "g.db")
    db.init()
    yield
    db.configure(was)


def kept():
    return sorted(m["text"] for m in memory.live() if not m.get("superseded_by"))


LONG = "Is allergic to penicillin: was hospitalised because of it, so it must always be flagged to doctors and pharmacists."


@pytest.mark.parametrize("first,then", [("Is allergic to penicillin: was hospitalised because of it.", LONG), (LONG, "Is allergic to penicillin: was hospitalised because of it.")])
def test_the_longer_one_stays_whichever_came_first(first, then):
    memory.remember(first), memory.remember(then)
    assert kept() == [LONG]


@pytest.mark.parametrize("first,then", [
    ("Lives in Pune.", "Their sister lives in Pune."), ("Is allergic to nuts.", "Their friend Arun is allergic to nuts."), ("Has a dog named Bruno.", "Has a dog named Brunowitz and a cat."), ("Likes tea.", "Likes tea and biscuits after lunch on Sundays with their mother."),
    ("Works on project Granite.", "Works on project Granite Migration."), ("I use Postgres.", "I use Postgres 16.")])
def test_only_from_the_beginning_and_not_for_two_words(first, then):
    memory.remember(first), memory.remember(then)
    assert not memory._goes_on(then, first) and len(memory.live()) == 2
