"""An age is worked out on the PC (memory/ages.py)."""
from __future__ import annotations

from datetime import date

import pytest

from primnox2.memory import ages, service as memory

TODAY = date(2026, 12, 23)


@pytest.mark.parametrize("fact,said", [
    ("Was born on 14 March 1998.", " (28 years old now)"), ("Birthday is 24 December 1996.", " (29 years old now)"), ("Birthday is December 23, 1996.", " (30 years old now)"), ("Date of birth: 1998-03-14", " (28 years old now)"),
    ("Was born in march 1998.", " (28 years old now)"), ("Was born in December 1998.", " (27 or 28 years old now)"), ("Was born in 1998.", " (27 or 28 years old now)"), ("DOB 14/03/1998", " (28 years old now)"),
    ("Has a dog named Bruno, whose birthday is 23 December (born 2022).", " (3 or 4 years old now)")])
def test_how_old_they_are_now(fact, said):
    assert ages.now(fact, TODAY) == said


@pytest.mark.parametrize("fact", ["Birthday is 9 August.", "Lives in Pune since 1998.", "Was born in Pune.", "Their sister's wedding is on 14 February 2027.", "Was born on 31 February 1998.", "Was born in 2030.", "Born in 1700, like nobody.", ""])
def test_and_nothing_where_there_is_none(fact):
    assert ages.now(fact, TODAY) == ""


def test_it_stands_beside_the_date_in_the_prompt_and_not_in_the_store():
    memory.remember("Zebra Otto was born on 14 March 1998.")
    try:
        assert "1998. (" in memory.render_for_prompt(said="how old is zebra otto") and "years old now)" in memory.render_for_prompt(said="how old is zebra otto")
        assert all("years old" not in m["text"] for m in memory.live() if "Zebra Otto" in m["text"])
    finally:
        [memory.forget(m["id"]) for m in memory.live() if "Zebra Otto" in m["text"]]
