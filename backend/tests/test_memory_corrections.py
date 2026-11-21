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
    ("My locker code is 4412.", "My locker code is 5521."),
    ("Ana's birthday is May 2.", "Ana's birthday is May 12."),
])
def test_a_corrected_value_replaces_the_old_one(old, new):
    memory.remember(old)
    memory.remember(new)
    assert _current() == [new]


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
