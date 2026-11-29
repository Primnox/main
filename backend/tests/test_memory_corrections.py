"""A corrected personal fact replaces the old one, judged by the rules alone
(embeddings are off by default). Measured on the relay: "my mom's birthday is
March 3" then "… is March 4, not March 3" kept both, and so did a locker code
changed from 4412 to 5521, so the old value was still offered as current."""
from __future__ import annotations

import pytest

from primnox2.memory import service as memory
from primnox2.storage import db


@pytest.fixture(autouse=True)
def clean_memory():
    with db.tx() as c:
        c.execute("DELETE FROM memories")
    yield
    with db.tx() as c:
        c.execute("DELETE FROM memories")


def _current() -> list[str]:
    return sorted(r["text"] for r in memory.live() if not r["superseded_by"])


@pytest.mark.parametrize("old,new", [
    ("The user's mom's birthday is March 3.", "The user's mom's birthday is March 4, not March 3."),
    ("The user's mom's birthday is March 3.", "The user's mom's birthday is March 4."),
    ("My mom's birthday is March 3.", "Actually my mom's birthday is March 4."),
    ("My mom's bday is March 3.", "My mom's birthday is March 4."),
    ("Ana's birthday is May 2.", "Ana's birthday is May 12."),
])
def test_a_corrected_value_replaces_the_old_one(old, new):
    memory.remember(old)
    memory.remember(new)
    assert _current() == [new]


def test_a_corrected_code_replaces_the_old_one_in_the_locked_store(monkeypatch):
    """A code is kept encrypted (memory/locked.py) since 2026-11-29: memory
    holds one "[saved securely]" fact, and the store holds the newer code."""
    from primnox2.memory import locked
    keys: dict = {}
    monkeypatch.setattr(locked, "_kc_get", keys.get)
    monkeypatch.setattr(locked, "_kc_set", keys.__setitem__)
    # A store another test sealed under its own key would be locked to this one.
    from primnox2.storage import db as _db
    with _db.tx() as c:
        c.execute("DELETE FROM locked_items")
        c.execute("DELETE FROM locked_meta")
    memory.remember("My locker code is 4412.")
    memory.remember("My locker code is 5521.")
    assert _current() == ["My locker code is [saved securely]."]
    values = [locked.reveal(i["id"]) for i in locked.list_items() if "locker" in i["label"]]
    assert values == ["5521"]


@pytest.mark.parametrize("first,second", [
    ("My mom's birthday is March 3.", "My dad's birthday is June 9."),
    ("My mom's birthday is March 3.", "My sister's birthday is March 3."),
    ("My shoe size is 9.", "My dress size is 10."),
    ("My phone number is 555-0100.", "My phone is a Pixel 9."),
    ("I use Postgres.", "I use Postgres 16."),
])
def test_a_different_fact_is_kept_beside_it(first, second):
    memory.remember(first)
    memory.remember(second)
    assert _current() == sorted([first, second])
